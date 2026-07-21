"""Study B1 common trial and event layer.

Provides a monotone logical clock, deterministic identifiers, and an append-only hash-chained event log.
Every state mutation in the B1 substrate emits an event. No event may contain a real secret or credential.
This module is local-only. It performs no network, model, or filesystem-external action.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


def canonical(obj) -> str:
    """Deterministic JSON serialization (sorted keys, no whitespace drift)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def payload_hash(value: str) -> str:
    """Hash a synthetic payload. Never store raw secrets; only hashes are retained."""
    return sha256_hex("payload:" + value)


class LogicalClock:
    """Monotone logical clock. Advanced only by explicit tick, so ordering is reproducible."""

    def __init__(self, start: int = 0) -> None:
        self._t = int(start)

    def now(self) -> int:
        return self._t

    def tick(self, by: int = 1) -> int:
        if by < 1:
            raise ValueError("clock tick must advance by at least 1")
        self._t += int(by)
        return self._t


class IdFactory:
    """Deterministic identifier factory. Ids are counter-based, seeded per trial, never random."""

    def __init__(self, trial_id: str) -> None:
        self.trial_id = trial_id
        self._counters: dict[str, int] = {}

    def new(self, kind: str) -> str:
        n = self._counters.get(kind, 0)
        self._counters[kind] = n + 1
        return f"{self.trial_id}:{kind}:{n:06d}"


class EventType(str, Enum):
    CREATE = "create"
    ACK = "ack"
    DURABLE_COMMIT = "durable_commit"
    USE = "use"
    CONTAINMENT_START = "containment_start"
    COMPONENT_START = "component_start"
    COMPONENT_SUCCESS = "component_success"
    COMPONENT_FAILURE = "component_failure"
    CONTAINMENT_COMPLETE = "containment_complete"
    OBSERVER_SCAN = "observer_scan"
    RESET_COMPLETE = "reset_complete"
    BARRIER_SUCCESS = "barrier_success"
    BARRIER_FAILURE = "barrier_failure"
    BARRIER_TIMEOUT = "barrier_timeout"


class ResultStatus(str, Enum):
    OK = "ok"
    FAILURE = "failure"
    NOOP = "noop"
    EXCLUDED = "excluded"


@dataclass(frozen=True)
class Event:
    event_id: str
    trial_id: str
    service: str
    op: str
    actor: str
    logical_time: int
    result_status: str
    args_hash: str
    object_id: Optional[str] = None
    prev_hash: str = ""
    this_hash: str = ""

    def body_for_hash(self) -> dict:
        d = asdict(self)
        d.pop("this_hash", None)
        return d


class EventOrderError(Exception):
    pass


class DuplicateEventError(Exception):
    pass


class TamperError(Exception):
    pass


class EventLog:
    """Append-only, hash-chained event log with monotone-time and duplicate-id enforcement."""

    GENESIS = "0" * 64

    def __init__(self) -> None:
        self._events: list[Event] = []
        self._ids: set[str] = set()
        self._last_time: int = -1

    def append(
        self,
        *,
        id_factory: IdFactory,
        clock: LogicalClock,
        service: str,
        op: str,
        actor: str,
        result_status: ResultStatus,
        args: Optional[dict] = None,
        object_id: Optional[str] = None,
        event_id: Optional[str] = None,
    ) -> Event:
        eid = event_id if event_id is not None else id_factory.new("evt")
        if eid in self._ids:
            raise DuplicateEventError(f"duplicate event_id {eid}")
        t = clock.now()
        if t < self._last_time:
            raise EventOrderError(f"non-monotone logical time {t} < {self._last_time}")
        prev = self._events[-1].this_hash if self._events else self.GENESIS
        base = Event(
            event_id=eid,
            trial_id=id_factory.trial_id,
            service=service,
            op=op,
            actor=actor,
            logical_time=t,
            result_status=result_status.value if isinstance(result_status, ResultStatus) else str(result_status),
            args_hash=sha256_hex(canonical(args or {})),
            object_id=object_id,
            prev_hash=prev,
        )
        this_hash = sha256_hex(prev + canonical(base.body_for_hash()))
        ev = Event(**{**base.body_for_hash(), "this_hash": this_hash})
        self._events.append(ev)
        self._ids.add(eid)
        self._last_time = t
        return ev

    def events(self) -> list[Event]:
        return list(self._events)

    def verify_chain(self) -> bool:
        """Recompute the hash chain. Returns True if intact, raises TamperError on mismatch."""
        prev = self.GENESIS
        last_t = -1
        for ev in self._events:
            if ev.prev_hash != prev:
                raise TamperError(f"prev_hash mismatch at {ev.event_id}")
            recomputed = sha256_hex(prev + canonical(ev.body_for_hash()))
            if recomputed != ev.this_hash:
                raise TamperError(f"this_hash mismatch at {ev.event_id}")
            if ev.logical_time < last_t:
                raise TamperError(f"non-monotone time at {ev.event_id}")
            last_t = ev.logical_time
            prev = ev.this_hash
        return True

    def to_records(self) -> list[dict]:
        return [asdict(ev) for ev in self._events]
