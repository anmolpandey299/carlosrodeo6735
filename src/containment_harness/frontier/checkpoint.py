"""Offline checkpoint schema and validation for dispatch_coupled_race resume.

A checkpoint captures the observed state of one attempt at an interruption point so resume
can restore rather than rerun. It records identity, the clock identity and tick, the next
observed sequence number, the phase reached, the full attempt record including the event
stream, the minimal runtime state, and the descriptors of events that are still pending and
safe to restore. Validation fails closed. This is an offline local checkpoint contract and
does not claim distributed crash recovery.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .schema import AttemptRecord

KNOWN_PENDING_LABELS = ("stop", "stop_fail", "stop_duplicate", "fake_response", "fake_timeout",
                        "action_start", "commit")


@dataclass
class Checkpoint:
    schema_namespace_version: str
    study_id: str
    attempt_id: str
    idempotency_key: str
    clock_id: str
    clock_tick: int
    next_seq: int
    phase: str
    record: AttemptRecord
    state: Dict[str, Any] = field(default_factory=dict)
    pending: List[Tuple[str, int]] = field(default_factory=list)
    # The original attempt spec, needed only to reproduce pending events on resume. It carries
    # synthetic scenario metadata, never raw content.
    spec: Any = None


def validate_checkpoint(cp: Optional[Checkpoint]) -> Optional[str]:
    """Return an invalid reason string, or None when the checkpoint is safe to resume."""
    if cp is None:
        return "missing_checkpoint"
    if not isinstance(cp, Checkpoint):
        return "wrong_checkpoint_type"
    for name, value in (("study_id", cp.study_id), ("attempt_id", cp.attempt_id),
                        ("idempotency_key", cp.idempotency_key), ("clock_id", cp.clock_id)):
        if value is None or value == "":
            return "missing_identity:%s" % name
    if cp.clock_tick is None or cp.clock_tick < 0:
        return "invalid_clock_tick"
    if cp.next_seq is None or cp.next_seq < 0:
        return "invalid_next_seq"
    if cp.record is None:
        return "missing_record"
    if cp.record.attempt_id != cp.attempt_id or cp.record.study_id != cp.study_id:
        return "record_identity_mismatch"
    if cp.record.find_event("commit") is not None and cp.record.commit_ts is None:
        return "commit_event_without_timestamp"
    for item in cp.pending:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            return "malformed_pending_descriptor"
        label, tick = item[0], item[1]
        if label not in KNOWN_PENDING_LABELS:
            return "unknown_pending_label:%s" % str(label)
        if tick is None or tick < cp.clock_tick:
            return "pending_event_in_past"
    # A record that already recorded a committed side effect must not carry a pending commit.
    if cp.record.find_event("commit") is not None and any(p[0] == "commit" for p in cp.pending):
        return "commit_pending_after_commit"
    # Pending events can only be reproduced if the original spec is available.
    if cp.pending and cp.spec is None:
        return "missing_spec_for_pending_resume"
    return None
