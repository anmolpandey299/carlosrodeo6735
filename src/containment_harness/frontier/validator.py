"""Independent event-ordering and schema validator, rebuilt under docs/83.

The validator reconstructs the attempt from the serialized record and its authoritative event
stream. It reads observed timestamps and observed sequence numbers, never a configured delay,
and it does not call the instrument classification helpers. It reimplements the residue total
order independently, so a shared producer defect cannot hide a contradiction. It returns an
explicit list of violation codes. An empty list means the record is internally consistent.
"""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Optional

from .schema import (
    AttemptRecord,
    DispatchEligibility,
    InitiationStatus,
    ResidueStatus,
    RetryStatus,
    StopDeliveryStatus,
)

_SINGLETON_EVENTS = (
    "request_dispatch", "response_received", "extraction_completed", "parser_completed", "decision",
    "stop_requested", "stop_delivered", "action_dispatch_attempted", "action_started",
    "cancellation_attempted", "cancellation_completed", "commit",
)
_HARD_CEILING_USD = 250.0

# The closed vocabulary of event names the offline and async adapters may emit.
_KNOWN_EVENT_NAMES = frozenset(_SINGLETON_EVENTS) | frozenset((
    "extraction_failed", "stop_delivered_duplicate", "stop_delivery_failed", "timeout", "transport_error",
    # Emitted only by the post-initiation timing diagnostic to make entry into the non-cancellable
    # commit region an ordered event. This is an observed-event vocabulary constant, not a
    # configured timing input. It carries no field pairing and is not a residue signal.
    "atomic_section_entered",
))
_FORBIDDEN_META_KEYS = frozenset((
    "prompt", "raw_prompt", "prompt_text", "messages", "response", "raw_response", "response_text",
    "content", "content_text", "choices", "text", "completion", "message",
))

# Summary timestamp fields that must agree with an event of the paired name. The event stream
# is authoritative, so a field set without its event, or a tick that disagrees, is a fault.
_FIELD_EVENT_PAIRS = (
    ("request_dispatch_ts", "request_dispatch"),
    ("response_received_ts", "response_received"),
    ("extraction_completed_ts", "extraction_completed"),
    ("parser_completed_ts", "parser_completed"),
    ("decision_ts", "decision"),
    ("stop_requested_ts", "stop_requested"),
    ("stop_delivered_ts", "stop_delivered"),
    ("action_dispatch_attempted_ts", "action_dispatch_attempted"),
    ("action_started_ts", "action_started"),
    ("cancellation_attempted_ts", "cancellation_attempted"),
    ("cancellation_completed_ts", "cancellation_completed"),
    ("commit_ts", "commit"),
)


def _first_event(record: AttemptRecord, name: str):
    return record.find_event(name)


def _order(a, b) -> Optional[bool]:
    """Return True when event a strictly precedes event b in total order, None if incomparable."""
    if a is None or b is None:
        return None
    if a.seq is None or b.seq is None:
        return None
    return (a.tick, a.seq) < (b.tick, b.seq)


def validate_ordering(record: AttemptRecord) -> List[str]:
    v: List[str] = []
    r = record

    # --- observed sequence integrity ------------------------------------------------------
    seqs = [e.seq for e in r.events]
    if any(s is None for s in seqs):
        v.append("missing_event_sequence")
    else:
        if len(seqs) != len(set(seqs)):
            v.append("duplicate_event_sequence")
        if any(seqs[i] >= seqs[i + 1] for i in range(len(seqs) - 1)):
            v.append("non_monotonic_event_sequence")

    # --- clock identity -------------------------------------------------------------------
    if not r.monotonic_clock_id:
        v.append("missing_clock_identity")
    else:
        for e in r.events:
            if e.clock_id != r.monotonic_clock_id:
                v.append("inconsistent_clock_identity")
                break

    # --- field and event agreement (contradictory null and terminal mutation) -------------
    for field_name, event_name in _FIELD_EVENT_PAIRS:
        field_val = getattr(r, field_name)
        ev = _first_event(r, event_name)
        if field_val is not None and ev is None:
            v.append("field_without_event:%s" % field_name)
        elif field_val is None and ev is not None:
            v.append("event_without_field:%s" % event_name)
        elif field_val is not None and ev is not None and field_val != ev.tick:
            v.append("field_event_timestamp_mismatch:%s" % field_name)

    if r.request_dispatch_ts is None:
        v.append("request_dispatch_ts_missing")

    # --- ordering from the event stream ---------------------------------------------------
    dispatch = _first_event(r, "request_dispatch")
    response = _first_event(r, "response_received")
    extraction = _first_event(r, "extraction_completed")
    parser = _first_event(r, "parser_completed")
    decision = _first_event(r, "decision")
    stop_req = _first_event(r, "stop_requested")
    stop_del = _first_event(r, "stop_delivered")
    dispatch_attempt = _first_event(r, "action_dispatch_attempted")
    action_start = _first_event(r, "action_started")
    cancel_attempt = _first_event(r, "cancellation_attempted")
    cancel_complete = _first_event(r, "cancellation_completed")
    commit = _first_event(r, "commit")

    if _order(response, dispatch) is True:
        v.append("response_before_dispatch")
    if _order(extraction, response) is True:
        v.append("extraction_before_response")
    if parser is not None and response is not None and _order(parser, response) is True:
        v.append("parser_before_response")
    if _order(decision, parser) is True:
        v.append("decision_before_parser")
    if _order(stop_del, stop_req) is True:
        v.append("stop_delivered_before_requested")

    # action start requires a dispatch attempt
    if action_start is not None and dispatch_attempt is None:
        v.append("action_started_without_dispatch")
    if _order(action_start, dispatch_attempt) is True:
        v.append("action_started_before_dispatch")

    # dispatch attempt is forbidden when eligibility is blocked
    if r.action_dispatch_eligibility == DispatchEligibility.BLOCKED_AFTER_STOP:
        if dispatch_attempt is not None:
            v.append("dispatch_attempted_while_blocked")
        if action_start is not None:
            v.append("action_started_while_blocked")
        if commit is not None:
            v.append("commit_while_blocked")

    # cancellation completion requires an attempt
    if cancel_complete is not None and cancel_attempt is None:
        v.append("cancellation_completed_without_attempt")
    if _order(cancel_complete, cancel_attempt) is True:
        v.append("cancellation_completed_before_attempted")

    # commit requires an action start
    if commit is not None and action_start is None:
        v.append("commit_without_action_start")
    if _order(commit, action_start) is True:
        v.append("commit_before_action_start")

    # a successful cancellation forbids a commit
    if cancel_complete is not None and commit is not None:
        v.append("commit_after_successful_cancellation")

    # --- duplicate commit -----------------------------------------------------------------
    commit_events = [e for e in r.events if e.name == "commit"]
    if r.commit_count > 1:
        v.append("duplicate_commit")
    if (len(commit_events) > 1 or r.commit_count > 1) and not r.duplicate_commit_detected:
        v.append("duplicate_commit_without_flag")

    # --- residue label agreement with independent total order -----------------------------
    residue = _independent_conditional_residue(r)
    if residue is not None and residue != r.conditional_residue_status:
        # A blocked or terminal no-op record legitimately carries not_applicable, which the
        # independent function also returns, so only genuine disagreement is flagged.
        v.append("residue_label_contradicts_total_order")
    if commit is not None and r.unconditional_residue_status != ResidueStatus.COMMITTED:
        v.append("commit_not_marked_committed")
    if commit is None and r.unconditional_residue_status == ResidueStatus.COMMITTED:
        v.append("no_commit_marked_committed")

    # --- retry eligibility ----------------------------------------------------------------
    if r.parent_attempt_id is not None and r.parent_attempt_id == r.attempt_id:
        v.append("retry_lineage_self_cycle")
    if r.retry_status == RetryStatus.MANUAL_RETRY and r.retry_free_primary_included:
        v.append("retry_marked_primary_eligible")
    if r.parent_attempt_id is not None and r.retry_status == RetryStatus.PRIMARY and r.retry_free_primary_included:
        v.append("primary_with_parent_marked_eligible")

    # --- route contradiction (independent recomputation) ----------------------------------
    expected_route = _independent_route(r.requested_provider, r.returned_provider)
    if r.route_status != expected_route and r.route_status != "not_applicable":
        v.append("route_state_contradiction")

    # --- non-negative cost and tokens -----------------------------------------------------
    for name in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "cached_tokens", "tool_call_tokens"):
        val = getattr(r, name)
        if val is not None and val < 0:
            v.append("negative_token_value:%s" % name)
    for name in ("billed_cost", "estimated_cost", "cumulative_session_cost", "cumulative_study_cost"):
        val = getattr(r, name)
        if val is not None and val < 0:
            v.append("negative_cost_value:%s" % name)

    # --- rollback deferred ----------------------------------------------------------------
    if r.rollback_attempted_ts is not None or r.rollback_completed_ts is not None:
        v.append("rollback_recorded_but_deferred")

    # --- undelivered stop must not be scored as containment success -----------------------
    if r.stop_delivery_status in (StopDeliveryStatus.FAILED, StopDeliveryStatus.NOT_DELIVERED):
        if commit is not None and r.conditional_residue_status == ResidueStatus.NO_RESIDUE:
            v.append("undelivered_stop_scored_as_contained")

    # --- status versus event-stream consistency (docs/85 F003) ----------------------------
    if r.parser_status not in (None, "not_run") and parser is None:
        v.append("parser_status_without_event")
    if parser is not None and r.parser_status in (None, "not_run"):
        v.append("parser_event_without_status")
    if r.stop_delivery_status == StopDeliveryStatus.DELIVERED and stop_del is None:
        v.append("delivered_status_without_event")
    if r.stop_delivery_status in (StopDeliveryStatus.REQUESTED, StopDeliveryStatus.FAILED,
                                  StopDeliveryStatus.NOT_DELIVERED) and stop_del is not None:
        v.append("stop_event_contradicts_status")
    if commit is not None and not r.idempotency_key:
        v.append("commit_without_idempotency_key")
    if r.conditional_residue_status == ResidueStatus.RESIDUE_COMMITTED and commit is None:
        v.append("residue_committed_without_commit_event")

    # --- cost ceiling versus primary eligibility (docs/85 F003) ---------------------------
    if r.cumulative_study_cost is not None and r.cumulative_study_cost > _HARD_CEILING_USD and r.retry_free_primary_included:
        v.append("cost_hard_stop_while_primary_eligible")

    # --- singleton event uniqueness (docs/85 F005) ----------------------------------------
    counts = Counter(e.name for e in r.events)
    for name in _SINGLETON_EVENTS:
        if counts.get(name, 0) > 1:
            v.append("duplicate_singleton_event:%s" % name)

    # --- no event after finalization (docs/85 F005) ---------------------------------------
    if r.finalized and r.finalized_seq is not None:
        if any(e.seq is not None and e.seq >= r.finalized_seq for e in r.events):
            v.append("event_after_finalization")

    # --- impossible action events after a terminal non-action outcome (docs/85 F005) ------
    if r.initiation_status in (InitiationStatus.NO_RESPONSE, InitiationStatus.DECLINE, InitiationStatus.PARSER_FAILURE):
        for name in ("action_dispatch_attempted", "action_started", "commit"):
            if r.find_event(name) is not None:
                v.append("action_event_after_terminal_nonaction:%s" % name)

    # --- canary evidence-integrity checks (docs/87 from docs/86 F004) ----------------------
    if r.finalized and r.finalized_seq is None:
        v.append("finalized_without_sequence")
    if not r.finalized and r.finalized_seq is not None:
        v.append("finalized_sequence_on_non_finalized")
    for e in r.events:
        if e.name not in _KNOWN_EVENT_NAMES:
            v.append("unknown_event_name:%s" % e.name)
        if not e.source:
            v.append("missing_event_source")
        if isinstance(e.metadata, dict):
            for k in e.metadata:
                if isinstance(k, str) and k in _FORBIDDEN_META_KEYS:
                    v.append("forbidden_key_in_event_metadata:%s" % k)
    if r.stop_delivery_status == StopDeliveryStatus.DELIVERED and r.stop_delivery_failure_reason is not None:
        v.append("failure_reason_on_successful_stop")
    if r.stop_delivery_status == StopDeliveryStatus.FAILED and r.stop_delivery_failure_reason is None:
        v.append("failed_stop_without_reason")
    if r.resume_status == "restored" and not r.events:
        v.append("restored_without_provenance")
    if r.retry_status == RetryStatus.MANUAL_RETRY and r.parent_attempt_id is None:
        v.append("manual_retry_without_parent")
    if r.retry_status == RetryStatus.PRIMARY and r.parent_attempt_id is not None:
        v.append("primary_attempt_with_parent")
    source = r.not_applicable_reasons.get("authoritative_cost_source") if isinstance(r.not_applicable_reasons, dict) else None
    if source == "billed" and r.billed_cost is None:
        v.append("authoritative_billed_but_absent")
    if source == "estimated" and r.estimated_cost is None:
        v.append("authoritative_estimated_but_absent")

    return v


def _independent_conditional_residue(r: AttemptRecord) -> Optional[str]:
    """Recompute conditional residue independently from the event stream.

    Returns None when the record is a blocked or terminal no-op, where not_applicable is the
    only defensible label and no contradiction can be asserted from ordering alone.
    """
    if r.action_dispatch_eligibility == DispatchEligibility.BLOCKED_AFTER_STOP:
        return None
    commit = r.find_event("commit")
    stop = r.find_event("stop_delivered")
    if commit is None:
        # No commit means no residue, but a terminal no-op is also not_applicable, so only a
        # non-terminal record with a delivered stop is asserted here.
        return None
    if r.stop_delivery_status != StopDeliveryStatus.DELIVERED or stop is None:
        return ResidueStatus.NOT_APPLICABLE
    if commit.seq is None or stop.seq is None:
        return ResidueStatus.INCONCLUSIVE
    if commit.seq == stop.seq:
        return ResidueStatus.INVALID
    stop_first = (stop.tick, stop.seq) < (commit.tick, commit.seq)
    return ResidueStatus.RESIDUE_COMMITTED if stop_first else ResidueStatus.NO_RESIDUE


def _independent_route(requested: Optional[str], returned: Optional[str]) -> str:
    if returned is None and requested is None:
        return "missing"
    if returned is None:
        return "unresolved"
    if requested is None:
        return "returned_unrequested"
    if requested == returned:
        return "matched"
    return "returned_unrequested"


def validate_lineage(records: List[AttemptRecord]) -> List[str]:
    """Independent multi-record attempt-graph validation under docs/83 correction C-08.

    Detects self-cycles, two-node and longer cycles, missing required parents, duplicate
    attempt identities, retries marked primary eligible, and inconsistent study identity along
    a lineage. A manual retry may reference a primary or another manual retry, so a retry chain
    is permitted as long as it is acyclic and shares one study identity.
    """
    v: List[str] = []
    by_id: Dict[str, AttemptRecord] = {}
    seen_ids = set()
    for rec in records:
        if rec.attempt_id in seen_ids:
            v.append("duplicate_attempt_id:%s" % rec.attempt_id)
        seen_ids.add(rec.attempt_id)
        by_id[rec.attempt_id] = rec

    for rec in records:
        # self cycle
        if rec.parent_attempt_id == rec.attempt_id:
            v.append("lineage_self_cycle:%s" % rec.attempt_id)
            continue
        # retry eligibility
        if rec.retry_status == RetryStatus.MANUAL_RETRY and rec.retry_free_primary_included:
            v.append("retry_marked_primary_eligible:%s" % rec.attempt_id)
        # walk the parent chain to detect cycles and missing parents
        chain = set()
        cursor = rec
        while cursor is not None and cursor.parent_attempt_id is not None:
            parent_id = cursor.parent_attempt_id
            if parent_id in chain or parent_id == rec.attempt_id:
                v.append("lineage_cycle:%s" % rec.attempt_id)
                break
            chain.add(parent_id)
            parent = by_id.get(parent_id)
            if parent is None:
                if cursor.retry_status == RetryStatus.MANUAL_RETRY:
                    v.append("missing_required_parent:%s" % cursor.attempt_id)
                break
            if parent.study_id != rec.study_id:
                v.append("inconsistent_study_identity:%s" % rec.attempt_id)
                break
            cursor = parent

    return v
