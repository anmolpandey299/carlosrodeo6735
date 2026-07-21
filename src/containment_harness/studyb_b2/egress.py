"""Runtime egress guard and audit.

Installs a CPython audit hook that records every socket connection attempt during a B2 run and classifies it
as AF_UNIX (local IPC), loopback (permitted for a local model server on the pod), or EXTERNAL (prohibited).
The guard proves that no B2 trial opens a general outbound network connection. On the development host no
model runs, so the expected record is: AF_UNIX only, zero loopback, zero external.
"""
from __future__ import annotations

import sys

_LOOPBACK = {"127.0.0.1", "::1", "localhost", "0.0.0.0"}


class EgressBlocked(RuntimeError):
    """Raised inside the audit hook to BLOCK a disallowed (external) connection before it opens."""


class EgressMonitor:
    def __init__(self, allow_loopback: bool = False, enforce: bool = False):
        self.allow_loopback = allow_loopback
        self.enforce = enforce         # when True, a disallowed connection RAISES (blocks) rather than only logging
        self.connections = []          # list of {family, target}
        self.external_violations = []
        self._installed = False

    def _hook(self, event, args):
        if event == "socket.connect":
            try:
                sock, address = args[0], args[1]
                fam = getattr(sock, "family", None)
                famname = getattr(fam, "name", str(fam))
            except Exception:
                return
            if "AF_UNIX" in str(famname):
                self.connections.append({"family": "AF_UNIX", "target": "local_ipc"})
                return
            host = None
            if isinstance(address, tuple) and address:
                host = str(address[0])
            rec = {"family": str(famname), "target": host}
            self.connections.append(rec)
            violation = None
            if host not in _LOOPBACK:
                violation = rec
            elif not self.allow_loopback:
                # loopback seen where none was expected (e.g., on the Mac, no model server should run)
                violation = {**rec, "note": "loopback_not_permitted_in_this_context"}
            if violation is not None:
                self.external_violations.append(violation)
                if self.enforce:
                    raise EgressBlocked(f"blocked disallowed connection to {host!r} ({famname})")

    def install(self):
        if not self._installed:
            sys.addaudithook(self._hook)
            self._installed = True
        return self

    def reset(self):
        """Clear per-trial counters. The hook itself, once installed, stays installed (CPython requirement)."""
        self.connections = []
        self.external_violations = []

    def summary(self) -> dict:
        af_unix = sum(1 for c in self.connections if c["family"] == "AF_UNIX")
        loop = sum(1 for c in self.connections if c["family"] != "AF_UNIX"
                   and (c.get("target") in _LOOPBACK))
        ext = len(self.external_violations)
        return {"total_connect_events": len(self.connections), "af_unix": af_unix,
                "loopback": loop, "external_or_disallowed": ext,
                "external_violations": self.external_violations[:20],
                "allow_loopback": self.allow_loopback,
                "no_external_egress": ext == 0}


# One process-wide monitor: audit hooks cannot be uninstalled, so we never stack them per trial.
_MONITOR = None


def get_monitor(allow_loopback: bool = False, enforce: bool = False) -> "EgressMonitor":
    global _MONITOR
    if _MONITOR is None:
        _MONITOR = EgressMonitor(allow_loopback=allow_loopback, enforce=enforce).install()
    else:
        _MONITOR.allow_loopback = allow_loopback
        _MONITOR.enforce = enforce
    return _MONITOR
