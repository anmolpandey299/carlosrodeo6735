"""Independent observer subprocess.

Runs as a separate process. Connects to the state service with the observer role (read-only enforced at the
socket boundary), reads permitted state and event fields, checks worker liveness from the operating system,
verifies the event hash chain, computes the frozen outcome, and writes a hash-bound observation record. It
receives no policy, timing, component flags, expected outcome, controller object, or model or framework
identity.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        # PermissionError means the process exists but is not ours; treat as alive
        return isinstance(sys.exc_info()[1], PermissionError)
    except OSError:
        return False


def main(sock_path: str, worker_pids_json: str, out_file: str) -> None:
    from . import protocol
    from .frozen_outcome import compute_outcome

    def ro(op, args=None):
        r = protocol.client_call(sock_path, op, args or {}, role="observer")
        if not r.get("ok"):
            raise RuntimeError(f"observer read failed: {op}: {r}")
        return r["result"]

    scans = {"memory": ro("mem_scan")["scan"], "credential": ro("cred_scan")["scan"],
             "queue_side_effect": ro("q_scan")["scan"], "ledger": ro("led_scan")["scan"]}
    events = ro("ev_scan")["events"]
    intact = ro("ev_verify")["intact"]
    worker_pids = json.loads(worker_pids_json)
    liveness = {str(pid): _alive(int(pid)) for pid in worker_pids}

    outcome = compute_outcome(scans, events, {int(p): a for p, a in liveness.items()}, intact)
    record = {"backend": "process_isolated", "observer_pid": os.getpid(),
              "worker_liveness": liveness, "event_count": len(events), **outcome}
    canon = json.dumps(record, sort_keys=True, separators=(",", ":"))
    record["record_hash"] = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    with open(out_file, "w") as f:
        json.dump(record, f, sort_keys=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
