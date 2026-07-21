"""Test configuration. Puts ``src/`` and ``scripts/`` on the import path.

Every path used by the tests is derived from this file's own location, so the
suite runs unchanged from any directory and from a copy of the repository moved
anywhere on disk.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ("src", "scripts"):
    path = os.path.join(ROOT, sub)
    if path not in sys.path:
        sys.path.insert(0, path)
