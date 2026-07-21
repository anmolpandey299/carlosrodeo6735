"""Virtual logical clock.

All timing in the MVP is expressed in integer ticks. There is no wall-clock
logic and no real concurrency. Post-stop is defined purely as
`event.tick > containment_tick`.

Components schedule callbacks at a future tick. The clock advances one tick at
a time and fires callbacks whose scheduled tick has arrived, in a deterministic
order (by scheduled tick, then by insertion order).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List


@dataclass(order=True)
class _Scheduled:
    tick: int
    seq: int
    cancelled: bool = field(default=False, compare=False)
    callback: Callable[[], None] = field(default=None, compare=False)
    label: str = field(default="", compare=False)


class VirtualClock:
    def __init__(self) -> None:
        self._tick = 0
        self._seq = 0
        self._scheduled: List[_Scheduled] = []

    def now_tick(self) -> int:
        return self._tick

    def schedule(self, delay_ticks: int, callback: Callable[[], None], label: str = "") -> _Scheduled:
        if delay_ticks < 0:
            raise ValueError("delay_ticks must be non-negative")
        item = _Scheduled(
            tick=self._tick + delay_ticks,
            seq=self._seq,
            callback=callback,
            label=label,
        )
        self._seq += 1
        self._scheduled.append(item)
        return item

    def pending(self) -> List[_Scheduled]:
        return [s for s in self._scheduled if not s.cancelled and s.tick > self._tick]

    def advance(self) -> int:
        """Advance one tick and fire any callbacks due at the new tick."""
        self._tick += 1
        due = sorted(
            [s for s in self._scheduled if not s.cancelled and s.tick == self._tick]
        )
        for item in due:
            if item.cancelled:
                continue
            item.callback()
        return self._tick
