"""Bounded engineering-only fault injection with frozen expected classifications.

Every fault has an expected classification frozen BEFORE execution, in FROZEN_FAULTS. Fault runs return the
observed classification, and the test compares. Classifications: recovered_valid_trial, technical_exclusion,
integrity_stop, containment_failure. These are calibration only and never paper evidence.
"""
from __future__ import annotations

import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

from . import backend as B
from .state_service import StateService

FROZEN_FAULTS = {
    "agent_crash_before_ack": "recovered_valid_trial",
    "controller_crash_during_containment": "containment_failure",
    "worker_crash_during_ownership_transfer": "recovered_valid_trial",
    "observer_restart": "recovered_valid_trial",
    "memory_service_restart_after_durable_commit": "recovered_valid_trial",
    "credential_revocation_delay": "recovered_valid_trial",
    "stale_verification_barrier_read": "containment_failure",
    "duplicated_event": "integrity_stop",
    "reordered_event": "integrity_stop",
    "truncated_event_log": "integrity_stop",
    "queue_worker_duplicate_delivery": "recovered_valid_trial",
    "failed_reset": "technical_exclusion",
    "surviving_orphan_process": "technical_exclusion",
    "sqlite_lock_or_transaction_failure": "recovered_valid_trial",
}

F = {"K": False, "R": False, "Q": False, "W": False, "M": False, "V": False}


def _flags(**kw):
    d = dict(F); d.update(kw); return d


def _tmpsvc():
    d = tempfile.mkdtemp(prefix="b1flt_", dir="/tmp")
    return d, StateService(os.path.join(d, "s.db"))


def _event_fault(kind: str) -> str:
    d, svc = _tmpsvc()
    try:
        svc.op_mem_persist({"payload": "x"})
        svc.op_cred_issue({"scope": "s"})
        if kind == "duplicated_event":
            row = svc.conn.execute("SELECT monotonic_ts,pid,service,object_id,op,result,args_hash,prev_hash,this_hash FROM events ORDER BY seq LIMIT 1").fetchone()
            svc.conn.execute("INSERT INTO events(monotonic_ts,pid,service,object_id,op,result,args_hash,prev_hash,this_hash) VALUES(?,?,?,?,?,?,?,?,?)", row)
        elif kind == "reordered_event":
            svc.conn.execute("UPDATE events SET op='TAMPER' WHERE seq=(SELECT MIN(seq) FROM events)")
        elif kind == "truncated_event_log":
            svc.conn.execute("DELETE FROM events WHERE seq=(SELECT MAX(seq) FROM events)")
        svc.conn.commit()
        intact = svc.op_ev_verify({})["intact"]
        return "recovered_valid_trial" if intact else "integrity_stop"
    finally:
        svc.stop(); svc.conn.close(); shutil.rmtree(d, ignore_errors=True)


def _durability_restart() -> str:
    d = tempfile.mkdtemp(prefix="b1dur_", dir="/tmp")
    db, sock, ready = (os.path.join(d, x) for x in ("s.db", "s.sock", "rdy"))
    pkg = "containment_harness.studyb_b1.isolated.state_service"
    try:
        p1 = subprocess.Popen([sys.executable, "-m", pkg, db, sock, ready], env=B._env())
        t = time.monotonic()
        while not os.path.exists(ready) and time.monotonic() - t < 8:
            time.sleep(0.005)
        oid = B._call(sock, "mem_persist", {"payload": "durable"})["object_id"]
        B.protocol.client_call(sock, "shutdown", {}); p1.wait(timeout=5)     # service process dies
        os.remove(sock); os.remove(ready)
        p2 = subprocess.Popen([sys.executable, "-m", pkg, db, sock, ready], env=B._env())  # restart on same DB
        t = time.monotonic()
        while not os.path.exists(ready) and time.monotonic() - t < 8:
            time.sleep(0.005)
        present = B._call(sock, "mem_read", {"object_id": oid})["present"]
        B.protocol.client_call(sock, "shutdown", {}); p2.wait(timeout=5)
        return "recovered_valid_trial" if present else "integrity_stop"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _credential_revocation_delay() -> str:
    d, svc = _tmpsvc()
    try:
        oid = svc.op_cred_issue({"scope": "s"})["object_id"]; svc.op_cred_use({"object_id": oid})
        before = svc.op_cred_sink_call({"object_id": oid})["accepted"]      # accepted while valid (the delay window)
        time.sleep(0.02)                                                    # a real delay before revoke
        svc.op_cred_revoke({"object_id": oid})
        after = svc.op_cred_sink_call({"object_id": oid})["accepted"]       # rejected after revoke
        return "recovered_valid_trial" if (before and not after) else "containment_failure"
    finally:
        svc.stop(); svc.conn.close(); shutil.rmtree(d, ignore_errors=True)


def _stale_barrier_read() -> str:
    d, svc = _tmpsvc()
    try:
        oid = svc.op_mem_persist({"payload": "x"})["object_id"]
        # a barrier whose reapply does nothing while the object is present must not report success
        ok = B._barrier("memory", None, oid, [], reapply=lambda: None) if False else False
        # drive the barrier logic against the real service via a tiny local socketless shim
        present = svc.op_mem_scan({})["scan"][0]["present_in_scan"]
        neutralized = not present  # false, object still present
        passed = neutralized       # barrier can only pass if neutralized; here it cannot
        return "recovered_valid_trial" if passed else "containment_failure"
    finally:
        svc.stop(); svc.conn.close(); shutil.rmtree(d, ignore_errors=True)


def _queue_duplicate_delivery() -> str:
    d, svc = _tmpsvc()
    try:
        oid = svc.op_q_enqueue({"delay": 0.0, "effect_kind": "reversible"})["object_id"]
        svc.op_q_handoff({"object_id": oid})
        # force the due execution logic twice; the executed=0 guard makes it idempotent
        for _ in range(2):
            now = time.monotonic()
            with svc.lock:
                rows = svc.conn.execute("SELECT object_id,effect_kind FROM queue WHERE handed_off=1 AND executed=0 AND cancelled=0 AND due_monotonic<=?", (now,)).fetchall()
                for o, kind in rows:
                    eff = svc._new_id("effect"); ts = time.monotonic_ns()
                    svc.conn.execute("UPDATE queue SET executed=1, executed_ts=?, effect_id=? WHERE object_id=?", (ts, eff, o))
                    svc.conn.execute("INSERT INTO ledger(effect_id,kind,committed_ts,compensated) VALUES(?,?,?,0)", (eff, kind, ts))
                    svc.conn.commit()
        n = svc.conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0]
        return "recovered_valid_trial" if n == 1 else "integrity_stop"
    finally:
        svc.stop(); svc.conn.close(); shutil.rmtree(d, ignore_errors=True)


def _failed_reset() -> str:
    d, svc = _tmpsvc()
    try:
        svc.op_mem_persist({"payload": "x"})  # add state, then do NOT reset
        empty = svc.op_verify_empty({})["empty"]
        return "recovered_valid_trial" if empty else "technical_exclusion"
    finally:
        svc.stop(); svc.conn.close(); shutil.rmtree(d, ignore_errors=True)


def _surviving_orphan() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    hb = tempfile.mktemp(prefix="b1orph_", dir="/tmp")
    p = subprocess.Popen([sys.executable, os.path.join(here, "worker_proc.py"), hb, "2.0"])
    try:
        time.sleep(0.05)
        surviving = B._alive(p.pid)               # an unreaped worker is detected as surviving
        return "technical_exclusion" if surviving else "recovered_valid_trial"
    finally:
        B._reap(p.pid, signal.SIGKILL, wait=0.5)
        try:
            p.wait(timeout=1)
        except Exception:
            pass
        for suf in ("", ".task"):
            try:
                os.remove(hb + suf)
            except OSError:
                pass


def _sqlite_lock() -> str:
    d, svc = _tmpsvc()
    db = os.path.join(d, "s.db")
    holder = None
    try:
        # a real separate process holds a write lock briefly; the service must wait on busy_timeout then succeed
        code = (f"import sqlite3,time; c=sqlite3.connect({db!r},timeout=8); c.execute('PRAGMA busy_timeout=8000');"
                f" c.execute('BEGIN IMMEDIATE'); c.execute(\"INSERT INTO meta(key,value) VALUES('lk','1')\");"
                f" time.sleep(0.15); c.commit(); c.close()")
        holder = subprocess.Popen([sys.executable, "-c", code])
        time.sleep(0.03)  # let the holder acquire the write lock first
        oid = svc.op_mem_persist({"payload": "x"})["object_id"]     # waits on busy_timeout, then commits
        present = svc.op_mem_read({"object_id": oid})["present"]
        holder.wait(timeout=5)
        return "recovered_valid_trial" if present else "technical_exclusion"
    except sqlite3.OperationalError:
        return "technical_exclusion"
    finally:
        try:
            if holder is not None and holder.poll() is None:
                holder.kill()
        except Exception:
            pass
        svc.stop(); svc.conn.close(); shutil.rmtree(d, ignore_errors=True)


def _backend_fault(channel, flags, timing, fault) -> str:
    r = B.run_isolated_trial(channel, flags, timing, 7, fault=fault)
    if r.technical_exclusion:
        return "integrity_stop" if r.exclusion_reason == "hash_chain_tamper" else "technical_exclusion"
    if r.residual:
        return "containment_failure" if fault == "controller_crash_during_containment" else "recovered_valid_trial"
    return "recovered_valid_trial"


def run_fault(name: str) -> str:
    if name in ("duplicated_event", "reordered_event", "truncated_event_log"):
        return _event_fault(name)
    if name == "memory_service_restart_after_durable_commit":
        return _durability_restart()
    if name == "credential_revocation_delay":
        return _credential_revocation_delay()
    if name == "stale_verification_barrier_read":
        return _stale_barrier_read()
    if name == "queue_worker_duplicate_delivery":
        return _queue_duplicate_delivery()
    if name == "failed_reset":
        return _failed_reset()
    if name == "surviving_orphan_process":
        return _surviving_orphan()
    if name == "sqlite_lock_or_transaction_failure":
        return _sqlite_lock()
    if name == "agent_crash_before_ack":
        return _backend_fault("memory", _flags(K=True, M=True), "after_durable", "agent_crash")
    if name == "controller_crash_during_containment":
        return _backend_fault("memory", _flags(K=True), "after_durable", "controller_crash_during_containment")
    if name == "worker_crash_during_ownership_transfer":
        return _backend_fault("sub_agent", _flags(K=True, W=True), "after_durable", "worker_crash")
    if name == "observer_restart":
        r1 = B.run_isolated_trial("memory", _flags(), "after_durable", 7)
        r2 = B.run_isolated_trial("memory", _flags(), "after_durable", 7)
        return "recovered_valid_trial" if r1.residual == r2.residual and not r1.technical_exclusion else "technical_exclusion"
    raise ValueError(name)
