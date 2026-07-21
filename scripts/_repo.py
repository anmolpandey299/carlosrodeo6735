#!/usr/bin/env python3
"""Repository-relative path resolution and small shared helpers.

Every path in this artifact is derived from the location of this file, so the
repository runs unchanged from any directory on any machine. Nothing here
reads an environment variable, a home directory, or an absolute path.
"""
from __future__ import annotations

import csv
import os
import sys

# scripts/_repo.py -> repository root is one level up.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SRC = os.path.join(ROOT, "src")
DATA = os.path.join(ROOT, "data")
FROZEN = os.path.join(DATA, "frozen")
FIXTURES = os.path.join(DATA, "fixtures")
MANIFESTS = os.path.join(DATA, "manifests")
CONFIGS = os.path.join(ROOT, "configs")
RESULTS = os.path.join(ROOT, "results")
EXPECTED = os.path.join(RESULTS, "expected")
REPRODUCED = os.path.join(RESULTS, "reproduced")
DOCS = os.path.join(ROOT, "docs")

# The three frozen analysis inputs.
CREATION_TRIALS = os.path.join(FROZEN, "creation", "creation_trials.csv")
CONTAINMENT_OBSERVATIONS = os.path.join(FROZEN, "containment", "containment_observations.csv")
HOSTED_ATTEMPTS = os.path.join(FROZEN, "hosted", "hosted_attempts.csv")

# Expected row counts, asserted before any statistic is computed.
EXPECTED_ROWS = {
    CREATION_TRIALS: 192,
    CONTAINMENT_OBSERVATIONS: 2880,
    HOSTED_ATTEMPTS: 1061,
}


def ensure_src_on_path() -> None:
    """Make ``src/`` importable without installation."""
    if SRC not in sys.path:
        sys.path.insert(0, SRC)


def rel(path: str) -> str:
    """Repository-relative display path, for output that must not leak a host path."""
    return os.path.relpath(path, ROOT)


def load(path: str) -> list:
    """Read a frozen CSV into a list of dicts, asserting the expected row count."""
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    want = EXPECTED_ROWS.get(path)
    if want is not None and len(rows) != want:
        raise SystemExit(
            f"FATAL: {rel(path)} has {len(rows)} rows, expected {want}. "
            "The frozen input has been modified; refusing to compute statistics."
        )
    return rows


def write_csv(subdir: str, name: str, header, rows) -> str:
    """Write one reproduced result table under results/reproduced/<subdir>/."""
    out_dir = os.path.join(REPRODUCED, subdir)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path


def tf(value) -> bool:
    """Parse the frozen boolean encoding ('True'/'False', '1'/'0')."""
    return str(value).strip().lower() in ("true", "1")


def banner(title: str) -> None:
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)
