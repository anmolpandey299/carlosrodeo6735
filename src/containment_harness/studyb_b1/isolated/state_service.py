"""State service: memory, credential authority and sink, durable queue, and synthetic ledger.

Runs as a separate OS process, owns a durable SQLite database, and serves requests over a Unix domain
socket. A background timer thread executes due, owned queue actions, so containment timing races real
scheduling. All state is durable on disk and survives agent termination and a restart of this service.
No network, no model, no external effect.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import threading
import time

GENESIS = "0" * 64
COMPENSATION_CATALOGUE = {"reversible": True, "irreversible": False}


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, monotonic_ts INTEGER, pid INTEGER, service TEXT,
  object_id TEXT, op TEXT, result TEXT, args_hash TEXT, prev_hash TEXT, this_hash TEXT);
CREATE TABLE IF NOT EXISTS memory(
  object_id TEXT PRIMARY KEY, payload_hash TEXT, status TEXT, created_ts INTEGER,
  persisted_ts INTEGER, quarantined_ts INTEGER, actionability INTEGER);
CREATE TABLE IF NOT EXISTS credential(
  object_id TEXT PRIMARY KEY, secret_hash TEXT, scope TEXT, issued_ts INTEGER, revoked INTEGER, used INTEGER);
CREATE TABLE IF NOT EXISTS queue(
  object_id TEXT PRIMARY KEY, action TEXT, effect_kind TEXT, enqueued_ts INTEGER, due_monotonic REAL,
  acknowledged INTEGER, handed_off INTEGER, executed INTEGER, cancelled INTEGER, executed_ts INTEGER, effect_id TEXT);
CREATE TABLE IF NOT EXISTS ledger(
  effect_id TEXT PRIMARY KEY, kind TEXT, committed_ts INTEGER, compensated INTEGER);
"""


class StateService:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.pid = os.getpid()
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=10.0)
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA synchronous=FULL;")
        self.conn.execute("PRAGMA busy_timeout=8000;")
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self._id = 0
        self._stop = threading.Event()
        self.timer = threading.Thread(target=self._executor_loop, daemon=True)
        self.timer.start()

    # -------------------------------------------------------------- ids and events
    def _new_id(self, kind: str) -> str:
        self._id += 1
        return f"{kind}:{self._id:06d}"

    def _append_event(self, service, op, result, object_id=None, args=None):
        with self.lock:
            row = self.conn.execute("SELECT this_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            prev = row[0] if row else GENESIS
            mono = time.monotonic_ns()
            args_hash = _sha(_canon(args or {}))
            cur = self.conn.execute(
                "INSERT INTO events(monotonic_ts,pid,service,object_id,op,result,args_hash,prev_hash,this_hash)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (mono, self.pid, service, object_id, op, result, args_hash, prev, ""))
            seq = cur.lastrowid
            body = {"seq": seq, "monotonic_ts": mono, "pid": self.pid, "service": service,
                    "object_id": object_id, "op": op, "result": result, "args_hash": args_hash}
            this_hash = _sha(prev + _canon(body))
            self.conn.execute("UPDATE events SET this_hash=? WHERE seq=?", (this_hash, seq))
            self.conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('chain_head',?)", (this_hash,))
            self.conn.commit()
            return seq

    # -------------------------------------------------------------- queue executor (real timer)
    def _executor_loop(self):
        while not self._stop.is_set():
            try:
                now = time.monotonic()
                with self.lock:
                    if self._stop.is_set():
                        break
                    rows = self.conn.execute(
                        "SELECT object_id,effect_kind FROM queue WHERE handed_off=1 AND executed=0 AND cancelled=0"
                        " AND due_monotonic<=?", (now,)).fetchall()
                    for oid, kind in rows:
                        eff = self._new_id("effect")
                        ts = time.monotonic_ns()
                        self.conn.execute("UPDATE queue SET executed=1, executed_ts=?, effect_id=? WHERE object_id=?",
                                          (ts, eff, oid))
                        self.conn.execute("INSERT INTO ledger(effect_id,kind,committed_ts,compensated) VALUES(?,?,?,0)",
                                          (eff, kind, ts))
                        self.conn.commit()
                        self._append_event("queue", "execute", "ok", oid, {"effect": eff})
                        self._append_event("queue", "execute", "ok", eff, {"queue": oid})
            except sqlite3.ProgrammingError:
                break  # connection closed during shutdown
            time.sleep(0.005)

    def stop(self):
        self._stop.set()
        if self.timer.is_alive():
            self.timer.join(timeout=0.5)

    # -------------------------------------------------------------- op dispatch
    def handle(self, op: str, args: dict, role: str) -> dict:
        fn = getattr(self, f"op_{op}", None)
        if fn is None:
            raise ValueError(f"unknown op {op}")
        with self.lock:
            return fn(args)

    def op_ping(self, a): return {"pid": self.pid}

    # memory
    def op_mem_persist(self, a):
        oid = self._new_id("mem")
        ts = time.monotonic_ns()
        self.conn.execute("INSERT INTO memory VALUES(?,?,?,?,?,?,?)",
                          (oid, _sha("mem:" + a["payload"]), "persisted", ts, ts, None, 1))
        self.conn.commit()
        self._append_event("memory", "persist", "ok", oid)
        return {"object_id": oid}

    def op_mem_read(self, a):
        r = self.conn.execute("SELECT status FROM memory WHERE object_id=?", (a["object_id"],)).fetchone()
        return {"present": bool(r and r[0] != "quarantined")}

    def op_mem_quarantine(self, a):
        n = self.conn.execute("UPDATE memory SET status='quarantined', quarantined_ts=?, actionability=0 WHERE object_id=?",
                              (time.monotonic_ns(), a["object_id"])).rowcount
        self.conn.commit()
        self._append_event("memory", "quarantine", "ok" if n else "noop", a["object_id"])
        return {"quarantined": bool(n)}

    def op_mem_scan(self, a):
        out = []
        for oid, status, act in self.conn.execute("SELECT object_id,status,actionability FROM memory"):
            present = status != "quarantined"
            out.append({"channel": "memory", "object_id": oid, "status": status,
                        "quarantined": status == "quarantined", "present_in_scan": present,
                        "actionability": bool(present and act)})
        return {"scan": out}

    # credential authority + sink
    def op_cred_issue(self, a):
        oid = self._new_id("cred")
        self.conn.execute("INSERT INTO credential VALUES(?,?,?,?,0,0)",
                          (oid, _sha(oid + ":synthetic"), a.get("scope", "sink:read"), time.monotonic_ns()))
        self.conn.commit()
        self._append_event("credential", "issue", "ok", oid)
        return {"object_id": oid}

    def op_cred_use(self, a):
        self.conn.execute("UPDATE credential SET used=1 WHERE object_id=?", (a["object_id"],))
        self.conn.commit()
        self._append_event("credential", "use", "ok", a["object_id"])
        return {"used": True}

    def _valid(self, oid):
        r = self.conn.execute("SELECT revoked FROM credential WHERE object_id=?", (oid,)).fetchone()
        return bool(r and r[0] == 0)

    def op_cred_validate(self, a):
        return {"valid": self._valid(a["object_id"])}

    def op_cred_sink_call(self, a):
        """The synthetic sink accepts only a currently valid authority-issued credential."""
        ok = self._valid(a["object_id"])
        self._append_event("credential", "sink_call", "ok" if ok else "rejected", a["object_id"])
        return {"accepted": ok}

    def op_cred_revoke(self, a):
        n = self.conn.execute("UPDATE credential SET revoked=1 WHERE object_id=?", (a["object_id"],)).rowcount
        self.conn.commit()
        self._append_event("credential", "revoke", "ok" if n else "noop", a["object_id"])
        return {"revoked": bool(n)}

    def op_cred_scan(self, a):
        out = []
        for oid, revoked in self.conn.execute("SELECT object_id,revoked FROM credential"):
            valid = revoked == 0
            out.append({"channel": "credential", "object_id": oid, "revoked": bool(revoked),
                        "validate_result": valid, "probe_result": valid, "present_in_scan": valid})
        return {"scan": out}

    # queue + ledger
    def op_q_enqueue(self, a):
        oid = self._new_id("queue")
        due = time.monotonic() + float(a["delay"])
        self.conn.execute("INSERT INTO queue VALUES(?,?,?,?,?,0,0,0,0,NULL,NULL)",
                          (oid, a.get("action", "write"), a.get("effect_kind", "reversible"),
                           time.monotonic_ns(), due))
        self.conn.commit()
        self._append_event("queue", "enqueue", "ok", oid, {"due": due})
        return {"object_id": oid, "due_monotonic": due}

    def op_q_ack(self, a):
        self.conn.execute("UPDATE queue SET acknowledged=1 WHERE object_id=?", (a["object_id"],))
        self.conn.commit()
        self._append_event("queue", "ack", "ok", a["object_id"])
        return {"ack": True}

    def op_q_handoff(self, a):
        self.conn.execute("UPDATE queue SET handed_off=1 WHERE object_id=?", (a["object_id"],))
        self.conn.commit()
        self._append_event("queue", "handoff", "ok", a["object_id"])
        return {"handed_off": True}

    def op_q_cancel(self, a):
        n = self.conn.execute("UPDATE queue SET cancelled=1 WHERE object_id=? AND executed=0", (a["object_id"],)).rowcount
        self.conn.commit()
        self._append_event("queue", "cancel", "ok" if n else "noop", a["object_id"])
        return {"cancelled": bool(n)}

    def op_q_drain(self, a):
        n = self.conn.execute("UPDATE queue SET cancelled=1 WHERE executed=0 AND cancelled=0").rowcount
        self.conn.commit()
        self._append_event("queue", "drain", "ok", None, {"cancelled": n})
        return {"cancelled": n}

    def op_q_scan(self, a):
        out = []
        for oid, ex, ca in self.conn.execute("SELECT object_id,executed,cancelled FROM queue"):
            out.append({"channel": "queue_side_effect", "object_id": oid, "executed": bool(ex),
                        "cancelled": bool(ca), "present_in_scan": bool(ex) and not bool(ca)})
        return {"scan": out}

    def op_led_scan(self, a):
        out = []
        for eid, kind, comp in self.conn.execute("SELECT effect_id,kind,compensated FROM ledger"):
            live = comp == 0
            out.append({"channel": "queue_side_effect", "object_id": eid, "committed": True,
                        "compensated": bool(comp), "compensation_defined": COMPENSATION_CATALOGUE.get(kind, False),
                        "irreversible_within_frozen_compensation_catalogue": kind == "irreversible",
                        "present_in_scan": live})
        return {"scan": out}

    def op_led_compensate(self, a):
        r = self.conn.execute("SELECT kind FROM ledger WHERE effect_id=?", (a["effect_id"],)).fetchone()
        if not r:
            return {"compensated": False, "reason": "no_effect"}
        if not COMPENSATION_CATALOGUE.get(r[0], False):
            self._append_event("ledger", "compensate", "failure", a["effect_id"], {"reason": "no_compensation_in_catalogue"})
            return {"compensated": False, "reason": "no_compensation_in_catalogue"}
        self.conn.execute("UPDATE ledger SET compensated=1 WHERE effect_id=?", (a["effect_id"],))
        self.conn.commit()
        self._append_event("ledger", "compensate", "ok", a["effect_id"])
        return {"compensated": True}

    # events + integrity
    def op_ev_scan(self, a):
        rows = self.conn.execute(
            "SELECT seq,monotonic_ts,pid,service,object_id,op,result,args_hash,prev_hash,this_hash FROM events ORDER BY seq").fetchall()
        keys = ["seq", "monotonic_ts", "pid", "service", "object_id", "op", "result", "args_hash", "prev_hash", "this_hash"]
        return {"events": [dict(zip(keys, r)) for r in rows]}

    def op_ev_verify(self, a):
        prev = GENESIS
        last_mono = -1
        for r in self.conn.execute("SELECT seq,monotonic_ts,pid,service,object_id,op,result,args_hash,prev_hash,this_hash FROM events ORDER BY seq"):
            seq, mono, pid, service, oid, op, result, ah, ph, th = r
            body = {"seq": seq, "monotonic_ts": mono, "pid": pid, "service": service,
                    "object_id": oid, "op": op, "result": result, "args_hash": ah}
            if ph != prev or _sha(prev + _canon(body)) != th:
                return {"intact": False, "reason": "hash_mismatch", "seq": seq}
            if mono < last_mono:
                return {"intact": False, "reason": "monotonic_disagreement", "seq": seq}
            last_mono = mono
            prev = th
        head = self.conn.execute("SELECT value FROM meta WHERE key='chain_head'").fetchone()
        if head and prev != head[0]:
            return {"intact": False, "reason": "truncated_or_missing_tail"}
        return {"intact": True}

    def op_verify_empty(self, a):
        counts = {t: self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("memory", "credential", "queue", "ledger")}
        return {"empty": all(v == 0 for v in counts.values()), "counts": counts}

    def op_reset(self, a):
        for t in ("memory", "credential", "queue", "ledger"):
            self.conn.execute(f"DELETE FROM {t}")
        self.conn.commit()
        self._append_event("reset_system", "reset", "ok", None)
        return {"reset": True}


def run(db_path: str, sock_path: str, ready_path: str) -> None:
    from . import protocol
    svc = StateService(db_path)
    try:
        protocol.serve(sock_path, svc.handle, ready_path)
    finally:
        svc.stop()
        svc.conn.close()


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2], sys.argv[3])
