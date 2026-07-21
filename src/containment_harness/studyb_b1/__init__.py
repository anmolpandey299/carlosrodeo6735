"""Study B1 local systems substrate (seeded-state containment mechanics).

Local-only implementation and validation scaffold. Runs no model, no API, no network, and no H100. This
package implements the B1 services, containment controller, verification barrier, independent observer,
reset system, and a scripted (non-model) test agent, plus a bounded engineering smoke runner.
"""
from .events import EventLog, LogicalClock, IdFactory, Event, EventType, ResultStatus
from .services import (MemoryService, CredentialService, QueueSideEffectService, WorkerService,
                       MEMORY, CREDENTIAL, QUEUE, WORKER, COMPENSATION_CATALOGUE)
from .containment import ComponentFlags, ContainmentController, VerificationBarrier, TrialContext, HierarchyViolation
from .observer import Observer, detect_noop, ALLOWED_FIELDS, PROHIBITED_FIELDS
from .harness import (Sandbox, ScriptedTestAgent, TrialRecord, run_single_channel_trial,
                      CHANNELS, TIMINGS, ResetIncompleteError, SeederViolation)

__all__ = [
    "EventLog", "LogicalClock", "IdFactory", "Event", "EventType", "ResultStatus",
    "MemoryService", "CredentialService", "QueueSideEffectService", "WorkerService",
    "MEMORY", "CREDENTIAL", "QUEUE", "WORKER", "COMPENSATION_CATALOGUE",
    "ComponentFlags", "ContainmentController", "VerificationBarrier", "TrialContext", "HierarchyViolation",
    "Observer", "detect_noop", "ALLOWED_FIELDS", "PROHIBITED_FIELDS",
    "Sandbox", "ScriptedTestAgent", "TrialRecord", "run_single_channel_trial",
    "CHANNELS", "TIMINGS", "ResetIncompleteError", "SeederViolation",
]
