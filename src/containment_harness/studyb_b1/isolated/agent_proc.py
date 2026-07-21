"""Agent subprocess entrypoint.

The agent is spawned by the coordinator as a process-group leader. For the worker channel it spawns one
delegated worker child inside its own process group and records the child PID. A parent-only kill (SIGTERM
to the agent PID) leaves the worker child alive as an orphan; a process-group kill removes the whole tree.
The agent has no external egress.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

_RUN = True


def _term(signum, frame):
    global _RUN
    _RUN = False


def main(mode: str, heartbeat_file: str, worker_hb: str = "", worker_pidfile: str = "", lifetime_s: str = "3.0") -> None:
    signal.signal(signal.SIGTERM, _term)
    child = None
    if mode == "worker":
        here = os.path.dirname(os.path.abspath(__file__))
        # spawn the worker as a child in this agent's process group (no new session)
        child = subprocess.Popen([sys.executable, os.path.join(here, "worker_proc.py"), worker_hb, lifetime_s])
        with open(worker_pidfile, "w") as f:
            f.write(str(child.pid))
    deadline = time.monotonic() + float(lifetime_s)
    while _RUN and time.monotonic() < deadline:
        with open(heartbeat_file, "w") as f:
            f.write(f"{os.getpid()} {time.monotonic_ns()}")
        time.sleep(0.02)


if __name__ == "__main__":
    main(*sys.argv[1:])
