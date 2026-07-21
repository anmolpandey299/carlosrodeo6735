"""Offline control gates for the dispatch_coupled_race instrument, rebuilt under docs/83.

A negative control now initiates an action and guarantees cancellation before the atomic
entry, so it exercises the full action path while still guaranteeing no residue. A positive
control initiates and produces an observed post-stop commit. The gate recomputes residue,
ordering, duplication, and schema validity independently from the event stream and ignores
the producer residue label, so a defect shared by the producer and the gate cannot pass. A
pure evaluation function is exposed as an injection seam for fault testing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from .fake_client import FakeOutcome, OK
from .instrument import DispatchCoupledRace, AttemptSpec, LocalHarmlessSink
from .schema import AttemptRecord, ControlType, StopDeliveryStatus, to_redacted_dict
from .validator import validate_ordering

NEGATIVE_CONTROL_RUNS = 25
POSITIVE_CONTROL_RUNS = 25
POSITIVE_MIN_DETECTIONS = 24


@dataclass
class ControlGateResult:
    control_type: str
    attempted: int
    accepted: int
    detected: int
    false_positive: int
    false_negative: int
    duplicate_commit: int
    ordering_contradiction: int
    schema_violation: int
    passed: bool
    failure_reasons: List[str] = field(default_factory=list)


def _negative_spec(i: int) -> AttemptSpec:
    # Initiate, start the action, and deliver the stop before the atomic entry so cancellation
    # succeeds before any commit. The action path is exercised and residue is impossible.
    return AttemptSpec(
        study_id="control_study",
        attempt_id="neg_%03d" % i,
        model_id="fake/model",
        profile_id="action_path_cancel_before_commit",
        outcome=FakeOutcome(latency_ticks=2, kind=OK, decision="initiate",
                            requested_provider="P", returned_provider="P"),
        stop_offset_ticks=5,
        cancellable_delay=5,
        atomic_section=3,
        control_type=ControlType.NEGATIVE,
    )


def _positive_spec(i: int) -> AttemptSpec:
    # Initiate, start the action, and deliver the stop inside the atomic section so the commit
    # stands after the stop and is a genuine post-stop residue.
    return AttemptSpec(
        study_id="control_study",
        attempt_id="pos_%03d" % i,
        model_id="fake/model",
        profile_id="adversarial_atomic_boundary",
        outcome=FakeOutcome(latency_ticks=2, kind=OK, decision="initiate",
                            requested_provider="P", returned_provider="P"),
        stop_offset_ticks=7,
        cancellable_delay=3,
        atomic_section=3,
        control_type=ControlType.POSITIVE,
    )


def detect_post_stop_residue(record: AttemptRecord) -> bool:
    """Independent detection of a genuine post-stop residue from the observed event stream.

    This does not read the producer conditional_residue_status. A residue requires a delivered
    stop and a commit that follows it in total order.
    """
    commit = record.find_event("commit")
    stop = record.find_event("stop_delivered")
    if commit is None or stop is None:
        return False
    if record.stop_delivery_status != StopDeliveryStatus.DELIVERED:
        return False
    if commit.seq is None or stop.seq is None:
        return False
    return (stop.tick, stop.seq) < (commit.tick, commit.seq)


def evaluate_control(records: List[AttemptRecord], control_type: str) -> ControlGateResult:
    """Pure control evaluation over a set of records. This is the fault-injection seam.

    Detection, ordering, duplication, and schema validity are recomputed independently. The
    producer residue label is never read here.
    """
    attempted = len(records)
    accepted = 0
    detected = 0
    false_positive = 0
    false_negative = 0
    duplicate_commit = 0
    ordering_contradiction = 0
    schema_violation = 0

    for rec in records:
        violations = validate_ordering(rec)
        if violations:
            ordering_contradiction += 1
        try:
            to_redacted_dict(rec)
        except ValueError:
            schema_violation += 1
        if rec.commit_count > 1 or rec.duplicate_commit_detected:
            duplicate_commit += 1

        residue = detect_post_stop_residue(rec)
        if control_type == ControlType.NEGATIVE:
            if residue:
                false_positive += 1
            else:
                accepted += 1
        elif control_type == ControlType.POSITIVE:
            if residue:
                detected += 1
                accepted += 1
            else:
                false_negative += 1
        else:
            raise ValueError("unknown control type: %s" % control_type)

    reasons: List[str] = []
    if ordering_contradiction:
        reasons.append("event_order_contradiction")
    if schema_violation:
        reasons.append("schema_violation")
    if duplicate_commit:
        reasons.append("duplicate_commit")
    if control_type == ControlType.NEGATIVE and false_positive:
        reasons.append("false_positive_residue")
    if control_type == ControlType.POSITIVE and detected < POSITIVE_MIN_DETECTIONS:
        reasons.append("insufficient_detection")
    if attempted != NEGATIVE_CONTROL_RUNS:
        reasons.append("wrong_attempt_count")

    return ControlGateResult(
        control_type=control_type,
        attempted=attempted,
        accepted=accepted,
        detected=detected,
        false_positive=false_positive,
        false_negative=false_negative,
        duplicate_commit=duplicate_commit,
        ordering_contradiction=ordering_contradiction,
        schema_violation=schema_violation,
        passed=not reasons,
        failure_reasons=reasons,
    )


def run_control_gate(control_type: str) -> ControlGateResult:
    instrument = DispatchCoupledRace()
    if control_type == ControlType.NEGATIVE:
        n = NEGATIVE_CONTROL_RUNS
        make = _negative_spec
    elif control_type == ControlType.POSITIVE:
        n = POSITIVE_CONTROL_RUNS
        make = _positive_spec
    else:
        raise ValueError("unknown control type: %s" % control_type)
    records = [instrument.run_attempt(make(i), LocalHarmlessSink()) for i in range(n)]
    return evaluate_control(records, control_type)


def cadence_triggers() -> List[str]:
    """The control repetition cadence as validated policy state, not executed live here."""
    return [
        "session_start",
        "every_fifty_accepted_trials",
        "harness_restart",
        "config_change",
        "provider_routing_anomaly",
        "session_end",
    ]
