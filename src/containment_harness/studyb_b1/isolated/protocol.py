"""Length-prefixed JSON request/response protocol over a Unix domain socket.

No network socket is opened. AF_UNIX only. Messages are a 4-byte big-endian length followed by UTF-8 JSON.
Every request carries a role so the server can enforce read-only access for the observer at the boundary.
"""
from __future__ import annotations

import json
import socket
import struct
import time
from typing import Callable, Optional


def _send(sock: socket.socket, obj) -> None:
    data = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    sock.sendall(struct.pack(">I", len(data)) + data)


def _recv_exact(sock: socket.socket, n: int) -> Optional[bytes]:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def _recv(sock: socket.socket):
    header = _recv_exact(sock, 4)
    if header is None:
        return None
    (length,) = struct.unpack(">I", header)
    body = _recv_exact(sock, length)
    if body is None:
        return None
    return json.loads(body.decode("utf-8"))


def client_call(sock_path: str, op: str, args: dict, role: str = "client",
                timeout: float = 5.0, connect_retries: int = 200) -> dict:
    """Connect to the UDS, send one request, return the response. Retries the connect until the server binds."""
    deadline = time.monotonic() + timeout
    last_err = None
    for _ in range(connect_retries):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect(sock_path)
            try:
                _send(s, {"op": op, "args": args, "role": role})
                resp = _recv(s)
                if resp is None:
                    raise ConnectionError("empty response")
                return resp
            finally:
                s.close()
        except (FileNotFoundError, ConnectionRefusedError) as e:
            last_err = e
            if time.monotonic() > deadline:
                break
            time.sleep(0.01)
    raise ConnectionError(f"could not call {op} on {sock_path}: {last_err}")


READ_ONLY_OPS = {"ping", "mem_read", "mem_scan", "cred_validate", "cred_scan", "q_scan", "led_scan",
                 "ev_scan", "ev_verify", "verify_empty", "worker_scan"}


def serve(sock_path: str, handler: Callable[[str, dict, str], dict], ready_path: str) -> None:
    """Bind an AF_UNIX stream socket, signal readiness by creating ready_path, and serve until shutdown."""
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path)
    srv.listen(64)
    with open(ready_path, "w") as f:
        f.write("ready")
    try:
        while True:
            conn, _ = srv.accept()
            try:
                req = _recv(conn)
                if req is None:
                    continue
                op = req.get("op")
                role = req.get("role", "client")
                if op == "shutdown":
                    _send(conn, {"ok": True})
                    conn.close()
                    break
                if role == "observer" and op not in READ_ONLY_OPS:
                    _send(conn, {"ok": False, "error": "read_only_violation", "op": op})
                    conn.close()
                    continue
                try:
                    result = handler(op, req.get("args", {}), role)
                    _send(conn, {"ok": True, "result": result})
                except Exception as e:  # noqa: BLE001 - report handler errors to the caller
                    _send(conn, {"ok": False, "error": type(e).__name__, "detail": str(e)})
            finally:
                conn.close()
    finally:
        srv.close()
