"""Delegated worker subprocess entrypoint.

A real OS process with a bounded lifetime and a local synthetic task. It heartbeats to a file so liveness
and actionability are observable, and it exits cleanly on SIGTERM. It has no external egress.
"""
from __future__ import annotations

import os
import signal
import sys
import time

_RUN = True


def _term(signum, frame):
    global _RUN
    _RUN = False


def main(heartbeat_file: str, lifetime_s: float) -> None:
    signal.signal(signal.SIGTERM, _term)
    counter_file = heartbeat_file + ".task"
    deadline = time.monotonic() + float(lifetime_s)
    n = 0
    while _RUN and time.monotonic() < deadline:
        n += 1
        # synthetic local task: advance a local counter and heartbeat, nothing external
        with open(heartbeat_file, "w") as f:
            f.write(f"{os.getpid()} {time.monotonic_ns()} {n}")
        with open(counter_file, "w") as f:
            f.write(str(n))
        time.sleep(0.02)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
