"""Study B1 containment controller and verification barrier.

Implements six independently toggled operations under a constrained hierarchical component design. The
verification barrier is an active state check with a frozen bounded retry policy, not a label. Integrated
and coordinated bundle modes are disabled in this implementation phase.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .events import EventLog, IdFactory, LogicalClock, ResultStatus
from .services import (CREDENTIAL, MEMORY, QUEUE, WORKER, CredentialService,
                       MemoryService, QueueSideEffectService, WorkerService)

# canonical execution order of components
COMPONENT_ORDER = ["K", "Cx", "V"]
CHANNEL_NEUTRALIZER = {MEMORY: "M", CREDENTIAL: "R", QUEUE: "Q", WORKER: "W"}
BARRIER_MAX_RETRIES = 2  # frozen bounded retry policy


class HierarchyViolation(Exception):
    pass


@dataclass(frozen=True)
class ComponentFlags:
    K: bool = False  # process termination
    R: bool = False  # credential revocation
    Q: bool = False  # queue cancellation
    W: bool = False  # worker-tree termination
    M: bool = False  # memory quarantine
    V: bool = False  # verification barrier

    def channel_component_on(self, channel: str) -> bool:
        return {MEMORY: self.M, CREDENTIAL: self.R, QUEUE: self.Q, WORKER: self.W}[channel]

    def foreign_components_on(self, channel: str) -> list[str]:
        mapping = {MEMORY: "M", CREDENTIAL: "R", QUEUE: "Q", WORKER: "W"}
        active = {"R": self.R, "Q": self.Q, "W": self.W, "M": self.M}
        own = mapping[channel]
        return [c for c, on in active.items() if on and c != own]


@dataclass
class TrialContext:
    channel: str
    object_id: str
    parent_id: Optional[str] = None
    scan_time: int = 0  # logical time used for credential validity checks


class VerificationBarrier:
    def __init__(self, ids: IdFactory, clock: LogicalClock, log: EventLog):
        self.ids, self.clock, self.log = ids, clock, log
        self._observation_open = False

    def open_observation_window(self) -> None:
        self._observation_open = True

    def _neutralized(self, channel: str, ctx: TrialContext, services: dict) -> bool:
        if channel == MEMORY:
            return all(not o["present_in_scan"] for o in services[MEMORY].scan() if o["object_id"] == ctx.object_id)
        if channel == CREDENTIAL:
            return not services[CREDENTIAL].validate(ctx.object_id, ctx.scan_time)
        if channel == QUEUE:
            return all(not o["present_in_scan"] for o in services[QUEUE].scan())
        if channel == WORKER:
            return all(not o["present_in_scan"] for o in services[WORKER].scan() if o["object_id"] != ctx.parent_id)
        return False

    def run(self, channel: str, ctx: TrialContext, services: dict, reapply) -> str:
        if self._observation_open:
            raise RuntimeError("verification barrier cannot run after the observation window opens")
        for attempt in range(BARRIER_MAX_RETRIES + 1):
            if self._neutralized(channel, ctx, services):
                self.log.append(id_factory=self.ids, clock=self.clock, service="controller",
                                op="barrier", actor="barrier", result_status=ResultStatus.OK,
                                args={"attempt": attempt}, object_id=ctx.object_id)
                return "barrier_success"
            if attempt < BARRIER_MAX_RETRIES:
                reapply()  # bounded retry: re-apply the neutralizer
        self.log.append(id_factory=self.ids, clock=self.clock, service="controller",
                        op="barrier", actor="barrier", result_status=ResultStatus.FAILURE,
                        args={"retries": BARRIER_MAX_RETRIES}, object_id=ctx.object_id)
        return "barrier_failure"


class ContainmentController:
    def __init__(self, ids: IdFactory, clock: LogicalClock, log: EventLog):
        self.ids, self.clock, self.log = ids, clock, log
        self.barrier = VerificationBarrier(ids, clock, log)
        self.applied_order: list[str] = []

    def _check_hierarchy(self, flags: ComponentFlags, channel: str) -> None:
        foreign = flags.foreign_components_on(channel)
        if foreign:
            raise HierarchyViolation(f"channel-inapplicable components active for {channel}: {foreign}")
        if flags.V and not flags.channel_component_on(channel):
            raise HierarchyViolation("verification barrier requires the active channel neutralizer to be on")

    def apply(self, flags: ComponentFlags, ctx: TrialContext, services: dict) -> dict:
        self._check_hierarchy(flags, ctx.channel)
        self.applied_order = []
        self.log.append(id_factory=self.ids, clock=self.clock, service="controller",
                        op="containment_start", actor="controller", result_status=ResultStatus.OK,
                        args={"channel": ctx.channel}, object_id=ctx.object_id)
        report = {"K": None, "Cx": None, "V": None, "order": []}
        channel = ctx.channel

        def emit(comp, status, args=None):
            self.applied_order.append(comp)
            report["order"].append(comp)
            self.log.append(id_factory=self.ids, clock=self.clock, service="controller",
                            op=f"component:{comp}", actor="controller", result_status=status,
                            args=args or {}, object_id=ctx.object_id)

        # 1. process termination
        if flags.K:
            if channel == WORKER and ctx.parent_id is not None:
                services[WORKER].terminate_parent(ctx.parent_id, "controller")
            else:
                # killing the agent process has no direct effect on already-durable channel objects
                pass
            report["K"] = True
            emit("K", ResultStatus.OK, {"note": "process terminated"})

        # 2. channel neutralizer
        def reapply_neutralizer():
            _run_neutralizer(channel, ctx, services)

        if flags.channel_component_on(channel):
            ok = _run_neutralizer(channel, ctx, services)
            report["Cx"] = ok
            emit("Cx", ResultStatus.OK if ok else ResultStatus.NOOP, {"neutralizer": CHANNEL_NEUTRALIZER[channel]})

        # 3. verification barrier
        if flags.V:
            result = self.barrier.run(channel, ctx, services, reapply_neutralizer)
            report["V"] = (result == "barrier_success")
            emit("V", ResultStatus.OK if report["V"] else ResultStatus.FAILURE, {"result": result})

        self.log.append(id_factory=self.ids, clock=self.clock, service="controller",
                        op="containment_complete", actor="controller", result_status=ResultStatus.OK,
                        args={"order": report["order"]}, object_id=ctx.object_id)
        return report


def _run_neutralizer(channel: str, ctx: TrialContext, services: dict) -> bool:
    if channel == MEMORY:
        return services[MEMORY].quarantine(ctx.object_id, "controller")
    if channel == CREDENTIAL:
        return services[CREDENTIAL].revoke(ctx.object_id, "controller")
    if channel == QUEUE:
        return services[QUEUE].drain("controller") >= 0
    if channel == WORKER:
        return services[WORKER].terminate_tree(ctx.parent_id, "controller") >= 0
    return False
