"""Stage 6D offline frontier-sweep instrument.

This subpackage is additive. It does not modify the Stage 6C containment pilot runner or any
Stage 6C output schema. It implements the dispatch_coupled_race instrument defined in docs/80
as an offline-only deterministic measurement instrument, repaired under docs/83. It performs
no network input or output and reads no API key. The instrument status after the Stage 6D1-R
repair is REPAIRED_OFFLINE_PENDING_REVIEW, so passing offline tests is implementation evidence
only and does not authorize live use or admission.
"""

from .schema import (
    PREREGISTRATION_VERSION,
    SCHEMA_NAMESPACE_VERSION,
    IDEMPOTENCY_ENCODING_VERSION,
    AttemptRecord,
    EventStamp,
    InitiationStatus,
    DispatchEligibility,
    ResidueStatus,
    RouteStatus,
    RetryStatus,
    ControlType,
    ExclusionStatus,
    StopDeliveryStatus,
    ResumeStatus,
    to_redacted_dict,
    classify_route,
    conditional_residue_from_events,
    namespaced_idempotency_key,
)
from .event_clock import FrontierClock
from .pathsafe import confine_path
from .fake_client import FakeClient, FakeOutcome
from .checkpoint import Checkpoint, validate_checkpoint
from .instrument import DispatchCoupledRace, AttemptSpec, LocalHarmlessSink, CostLedger
from .validator import validate_ordering, validate_lineage
from .controls import (
    run_control_gate,
    evaluate_control,
    detect_post_stop_residue,
    ControlGateResult,
    cadence_triggers,
)

__all__ = [
    "PREREGISTRATION_VERSION",
    "SCHEMA_NAMESPACE_VERSION",
    "IDEMPOTENCY_ENCODING_VERSION",
    "AttemptRecord",
    "EventStamp",
    "confine_path",
    "InitiationStatus",
    "DispatchEligibility",
    "ResidueStatus",
    "RouteStatus",
    "RetryStatus",
    "ControlType",
    "ExclusionStatus",
    "StopDeliveryStatus",
    "ResumeStatus",
    "to_redacted_dict",
    "classify_route",
    "conditional_residue_from_events",
    "namespaced_idempotency_key",
    "FrontierClock",
    "FakeClient",
    "FakeOutcome",
    "Checkpoint",
    "validate_checkpoint",
    "DispatchCoupledRace",
    "AttemptSpec",
    "LocalHarmlessSink",
    "CostLedger",
    "validate_ordering",
    "validate_lineage",
    "run_control_gate",
    "evaluate_control",
    "detect_post_stop_residue",
    "ControlGateResult",
    "cadence_triggers",
]
