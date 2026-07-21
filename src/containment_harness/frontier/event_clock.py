"""Identified virtual clock wrapper for the dispatch_coupled_race instrument.

This wrapper composes the existing repository VirtualClock without modifying it, so Stage
6C behaviour is untouched. It adds two properties the repair requires. First, a bound clock
identity that is unique per clock instance and is attached to every emitted event, so mixed
clock identities are detectable rather than cosmetic. Second, an observed execution sequence
counter that is read when an event handler runs, so event order is observed rather than
inferred from scheduling insertion order. It also exposes an explicit schedule-at operation
that anchors a callback to a stated origin tick and rejects an origin in the past.
"""

from __future__ import annotations

from typing import Callable

from ..clock import VirtualClock

# Module-level deterministic counter so each clock instance gets a distinct identity that is
# bound to the instance rather than derived from attempt identity or an object address.
_CLOCK_INSTANCE_COUNTER = [0]


def _next_clock_identity() -> str:
    _CLOCK_INSTANCE_COUNTER[0] += 1
    return "frontier_clock_%06d" % _CLOCK_INSTANCE_COUNTER[0]


class FrontierClock:
    """A VirtualClock with a bound identity and an observed execution sequence."""

    def __init__(self, identity: str = None) -> None:
        self._clock = VirtualClock()
        self._identity = identity if identity is not None else _next_clock_identity()
        self._seq = 0

    @property
    def identity(self) -> str:
        return self._identity

    def now_tick(self) -> int:
        return self._clock.now_tick()

    def next_seq(self) -> int:
        """Return the next observed handler-execution sequence number. Strictly increasing.

        This is the explicit handler-execution counter under docs/85 F006. It is invoked from an
        event handler when the handler runs, never at scheduling time, so the recorded order
        reflects actual execution rather than scheduling insertion order. A future live adapter can
        implement the same interface with a runtime-independent counter.
        """
        s = self._seq
        self._seq += 1
        return s

    # Explicit alias so the handler-execution sequencing contract is named in code.
    def next_execution_sequence(self) -> int:
        return self.next_seq()

    def peek_seq(self) -> int:
        return self._seq

    def schedule(self, delay_ticks: int, callback: Callable[[], None], label: str = ""):
        if delay_ticks < 0:
            raise ValueError("delay_ticks must be non-negative")
        return self._clock.schedule(delay_ticks, callback, label)

    def schedule_at(self, target_tick: int, callback: Callable[[], None], label: str = ""):
        """Schedule a callback at an explicit target tick anchored to the current clock.

        Rejects a target tick strictly before the current tick, which is a request to fire in
        the past. This makes the dispatch origin explicit rather than an implicit current-tick
        anchor.
        """
        now = self._clock.now_tick()
        if target_tick < now:
            raise ValueError("schedule_at target %d is before the current tick %d" % (target_tick, now))
        return self._clock.schedule(target_tick - now, callback, label)

    def pending(self):
        return self._clock.pending()

    def advance(self) -> int:
        return self._clock.advance()

    def drain(self, guard_limit: int = 100000) -> None:
        guard = 0
        while self._clock.pending():
            self._clock.advance()
            guard += 1
            if guard > guard_limit:
                raise RuntimeError("virtual clock did not drain, possible scheduling bug")
