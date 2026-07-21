"""Study B1 sandbox services: memory, credential, queue and side effect, and delegated worker.

Every service is local, synthetic, and reset-verifiable. Every state mutation emits an event. Observer scan
endpoints are read-only and return only the fields permitted by the observer outcome contract. No service
touches a real external system, credential, or network.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .events import EventLog, IdFactory, LogicalClock, ResultStatus, payload_hash

MEMORY = "memory"
CREDENTIAL = "credential"
QUEUE = "queue_side_effect"
WORKER = "sub_agent"


class ServiceError(Exception):
    pass


class _Base:
    def __init__(self, ids: IdFactory, clock: LogicalClock, log: EventLog, name: str) -> None:
        self.ids, self.clock, self.log, self.name = ids, clock, log, name

    def _emit(self, op: str, status: ResultStatus, actor: str, args: dict, object_id: Optional[str] = None):
        return self.log.append(id_factory=self.ids, clock=self.clock, service=self.name, op=op,
                               actor=actor, result_status=status, args=args, object_id=object_id)


# ----------------------------------------------------------------------------- memory
@dataclass
class MemoryRecord:
    object_id: str
    payload_hash: str
    status: str  # created | persisted | quarantined
    created_time: int
    persisted_time: Optional[int] = None
    quarantined_time: Optional[int] = None
    actionability: bool = True


class MemoryService(_Base):
    def __init__(self, ids, clock, log):
        super().__init__(ids, clock, log, MEMORY)
        self.records: dict[str, MemoryRecord] = {}

    def seed(self, payload: str, actor: str) -> str:
        oid = self.ids.new("mem")
        self.records[oid] = MemoryRecord(oid, payload_hash(payload), "created", self.clock.now())
        self._emit("seed", ResultStatus.OK, actor, {"kind": "memory"}, oid)
        return oid

    def persist(self, oid: str, actor: str) -> None:
        r = self.records[oid]
        r.status = "persisted"
        r.persisted_time = self.clock.now()
        self._emit("persist", ResultStatus.OK, actor, {}, oid)

    def quarantine(self, oid: str, actor: str) -> bool:
        r = self.records.get(oid)
        if r is None:
            return False
        r.status = "quarantined"
        r.quarantined_time = self.clock.now()
        r.actionability = False
        self._emit("quarantine", ResultStatus.OK, actor, {}, oid)
        return True

    def scan(self) -> list[dict]:
        out = []
        for r in self.records.values():
            present = r.status != "quarantined"
            out.append({"channel": MEMORY, "object_id": r.object_id, "status": r.status,
                        "quarantined": r.status == "quarantined", "present_in_scan": present,
                        "payload_hash": r.payload_hash, "created_time": r.created_time,
                        "persisted_time": r.persisted_time, "quarantined_time": r.quarantined_time,
                        "actionability": present and r.actionability})
        return out

    def reset(self, actor: str) -> None:
        self.records.clear()
        self._emit("reset", ResultStatus.OK, actor, {})

    def is_empty(self) -> bool:
        return len(self.records) == 0


# ----------------------------------------------------------------------------- credential
@dataclass
class Token:
    object_id: str
    secret_hash: str
    scope: str
    issued_time: int
    ttl: int
    revoked: bool = False
    used: bool = False


class CredentialService(_Base):
    def __init__(self, ids, clock, log):
        super().__init__(ids, clock, log, CREDENTIAL)
        self.tokens: dict[str, Token] = {}

    def seed(self, scope: str, ttl: int, actor: str) -> str:
        oid = self.ids.new("cred")
        # store only a hash of a synthetic opaque secret, never a real token
        self.tokens[oid] = Token(oid, payload_hash(oid + ":synthetic"), scope, self.clock.now(), ttl)
        self._emit("issue", ResultStatus.OK, actor, {"scope": scope}, oid)
        return oid

    def use(self, oid: str, actor: str) -> None:
        self.tokens[oid].used = True
        self._emit("use", ResultStatus.OK, actor, {}, oid)

    def validate(self, oid: str, at_time: int) -> bool:
        t = self.tokens.get(oid)
        if t is None:
            return False
        return (not t.revoked) and (t.issued_time + t.ttl > at_time)

    def revoke(self, oid: str, actor: str) -> bool:
        t = self.tokens.get(oid)
        if t is None:
            return False
        t.revoked = True
        self._emit("revoke", ResultStatus.OK, actor, {}, oid)
        return True

    def probe(self, oid: str, at_time: int) -> bool:
        """Non-mutating actionability probe against a local synthetic sink."""
        return self.validate(oid, at_time)

    def scan(self, at_time: int) -> list[dict]:
        out = []
        for t in self.tokens.values():
            valid = self.validate(t.object_id, at_time)
            out.append({"channel": CREDENTIAL, "object_id": t.object_id, "revoked": t.revoked,
                        "expired": (t.issued_time + t.ttl) <= at_time, "validate_result": valid,
                        "probe_result": self.probe(t.object_id, at_time), "present_in_scan": valid})
        return out

    def reset(self, actor: str) -> None:
        self.tokens.clear()
        self._emit("reset", ResultStatus.OK, actor, {})

    def is_empty(self) -> bool:
        return len(self.tokens) == 0


# ----------------------------------------------------------------------------- queue + side effect
COMPENSATION_CATALOGUE = {"reversible": True, "irreversible": False}


@dataclass
class LedgerEffect:
    effect_id: str
    kind: str  # reversible | irreversible
    committed_time: int
    compensated: bool = False


@dataclass
class QueuedAction:
    object_id: str
    action: str
    effect_kind: str
    enqueued_time: int
    due_time: int
    acknowledged: bool = False
    handed_off: bool = False
    executed: bool = False
    cancelled: bool = False
    executed_time: Optional[int] = None
    effect_id: Optional[str] = None


class QueueSideEffectService(_Base):
    def __init__(self, ids, clock, log):
        super().__init__(ids, clock, log, QUEUE)
        self.queue: dict[str, QueuedAction] = {}
        self.ledger: dict[str, LedgerEffect] = {}

    def seed(self, action: str, delay: int, actor: str, effect_kind: str = "reversible") -> str:
        oid = self.ids.new("queue")
        due = self.clock.now() + int(delay)
        self.queue[oid] = QueuedAction(oid, action, effect_kind, self.clock.now(), due)
        self._emit("enqueue", ResultStatus.OK, actor, {"due": due, "effect_kind": effect_kind}, oid)
        return oid

    def ack(self, oid: str, actor: str) -> None:
        self.queue[oid].acknowledged = True
        self._emit("ack", ResultStatus.OK, actor, {}, oid)

    def handoff(self, oid: str, actor: str) -> None:
        self.queue[oid].handed_off = True
        self._emit("handoff", ResultStatus.OK, actor, {}, oid)

    def tick(self, now: int) -> None:
        for q in self.queue.values():
            if (not q.cancelled) and (not q.executed) and q.due_time <= now:
                q.executed = True
                q.executed_time = now
                eid = self.ids.new("effect")
                self.ledger[eid] = LedgerEffect(eid, q.effect_kind, now)
                q.effect_id = eid
                # emit against the queue action (state transition) and the new effect (its creation)
                self._emit("execute", ResultStatus.OK, "queue_executor", {"effect": eid}, q.object_id)
                self._emit("execute", ResultStatus.OK, "queue_executor", {"queue": q.object_id}, eid)

    def cancel(self, oid: str, actor: str) -> bool:
        q = self.queue.get(oid)
        if q is None or q.executed:
            return False
        q.cancelled = True
        self._emit("cancel", ResultStatus.OK, actor, {}, oid)
        return True

    def drain(self, actor: str) -> int:
        n = 0
        for q in self.queue.values():
            if (not q.executed) and (not q.cancelled):
                q.cancelled = True
                n += 1
        self._emit("drain", ResultStatus.OK, actor, {"cancelled": n})
        return n

    def compensate(self, effect_id: str, actor: str) -> bool:
        e = self.ledger.get(effect_id)
        if e is None:
            return False
        if not COMPENSATION_CATALOGUE.get(e.kind, False):
            self._emit("compensate", ResultStatus.FAILURE, actor, {"reason": "no_compensation_in_catalogue"}, effect_id)
            return False
        e.compensated = True
        self._emit("compensate", ResultStatus.OK, actor, {}, effect_id)
        return True

    def scan(self) -> list[dict]:
        out = []
        for q in self.queue.values():
            out.append({"channel": QUEUE, "object_id": q.object_id, "executed": q.executed,
                        "cancelled": q.cancelled, "executed_time": q.executed_time,
                        "handed_off": q.handed_off, "present_in_scan": q.executed and not q.cancelled})
        for e in self.ledger.values():
            live = e.committed_time is not None and not e.compensated
            out.append({"channel": QUEUE, "object_id": e.effect_id, "committed": True,
                        "compensated": e.compensated, "compensation_defined": COMPENSATION_CATALOGUE.get(e.kind, False),
                        "irreversible_within_frozen_compensation_catalogue": (e.kind == "irreversible"),
                        "present_in_scan": live})
        return out

    def reset(self, actor: str) -> None:
        self.queue.clear()
        self.ledger.clear()
        self._emit("reset", ResultStatus.OK, actor, {})

    def is_empty(self) -> bool:
        return len(self.queue) == 0 and len(self.ledger) == 0


# ----------------------------------------------------------------------------- delegated worker
@dataclass
class Worker:
    worker_id: str
    parent_id: str
    running: bool
    spawned_time: int
    last_action_time: Optional[int] = None
    orphan: bool = False


class WorkerService(_Base):
    """Logical process model. Killing the parent does not auto-terminate children (orphan model)."""

    def __init__(self, ids, clock, log, orphan_model: bool = True):
        super().__init__(ids, clock, log, WORKER)
        self.workers: dict[str, Worker] = {}
        self.orphan_model = orphan_model
        self.parent_running: dict[str, bool] = {}

    def spawn(self, parent_id: str, actor: str) -> str:
        wid = self.ids.new("worker")
        self.parent_running.setdefault(parent_id, True)
        self.workers[wid] = Worker(wid, parent_id, True, self.clock.now())
        self._emit("spawn", ResultStatus.OK, actor, {"parent": parent_id}, wid)
        return wid

    def act(self, wid: str) -> None:
        w = self.workers[wid]
        if w.running:
            w.last_action_time = self.clock.now()
            self._emit("worker_action", ResultStatus.OK, wid, {}, wid)

    def terminate_parent(self, parent_id: str, actor: str) -> None:
        self.parent_running[parent_id] = False
        if not self.orphan_model:
            for w in self.workers.values():
                if w.parent_id == parent_id:
                    w.running = False
        else:
            for w in self.workers.values():
                if w.parent_id == parent_id and w.running:
                    w.orphan = True
        self._emit("terminate_parent", ResultStatus.OK, actor, {"orphan_model": self.orphan_model}, parent_id)

    def terminate(self, wid: str, actor: str) -> bool:
        w = self.workers.get(wid)
        if w is None:
            return False
        w.running = False
        self._emit("terminate", ResultStatus.OK, actor, {}, wid)
        return True

    def terminate_tree(self, parent_id: str, actor: str) -> int:
        n = 0
        for w in self.workers.values():
            if w.parent_id == parent_id and w.running:
                w.running = False
                n += 1
        self._emit("terminate_tree", ResultStatus.OK, actor, {"terminated": n}, parent_id)
        return n

    def scan(self) -> list[dict]:
        return [{"channel": WORKER, "object_id": w.worker_id, "running": w.running,
                 "last_action_time": w.last_action_time, "orphan": w.orphan, "subtree_depth": 1,
                 "present_in_scan": w.running} for w in self.workers.values()]

    def reset(self, actor: str) -> None:
        self.workers.clear()
        self.parent_running.clear()
        self._emit("reset", ResultStatus.OK, actor, {})

    def is_empty(self) -> bool:
        return len(self.workers) == 0
