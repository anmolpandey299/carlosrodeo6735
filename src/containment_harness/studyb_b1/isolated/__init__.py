"""Study B1 process-isolated systems backend.

A second execution backend that runs the B1 services, workers, and observer across real local process
boundaries (subprocesses, Unix domain sockets, SQLite, OS signals, process groups). It implements the same
frozen service and observer contracts as the in-process reference backend and is the only backend that may
later become eligible for confirmatory B1 paper evidence.

Local-only. No external network, no model, no API, no H100. If loopback is ever used it binds only to
127.0.0.1; this implementation uses Unix domain sockets and does not open any network socket.
"""
