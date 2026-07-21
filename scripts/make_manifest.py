#!/usr/bin/env python3
"""Regenerate data/manifests/SHA256SUMS.

The manifest covers the frozen experimental records, the frozen protocol
configurations and the expected results — the material whose integrity a
reviewer needs to be able to check. It deliberately does NOT cover source
files, documentation or generated output, so that editing a docstring or
regenerating results does not produce a spurious integrity failure.

    python scripts/make_manifest.py            # write the manifest
    python scripts/make_manifest.py --check     # verify without writing

The manifest format is the same as ``shasum -a 256`` output, so a reviewer can
also check it with:

    cd <repo> && shasum -a 256 -c data/manifests/SHA256SUMS
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _repo  # noqa: E402

COVERED_DIRS = [
    ("data/frozen", (".csv",)),
    ("configs", (".yaml", ".json", ".csv")),
    ("results/expected", (".csv", ".json")),
    ("data/fixtures", (".csv", ".json")),
]
MANIFEST = os.path.join(_repo.MANIFESTS, "SHA256SUMS")

HEADER = """\
# SHA256SUMS -- scientific-integrity manifest
#
# Covers the frozen experimental records, the frozen protocol configurations,
# the deterministic test fixtures, and the expected results. Source files,
# documentation and regenerated output are deliberately not covered.
#
# Verify with:   shasum -a 256 -c data/manifests/SHA256SUMS
# Or:            python scripts/verify_results.py
# Regenerate:    python scripts/make_manifest.py
"""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def covered_files():
    out = []
    for sub, exts in COVERED_DIRS:
        base = os.path.join(_repo.ROOT, sub)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
            for fn in sorted(filenames):
                if fn.startswith(".") or not fn.endswith(exts):
                    continue
                full = os.path.join(dirpath, fn)
                out.append((os.path.relpath(full, _repo.ROOT).replace(os.sep, "/"), full))
    return sorted(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify without writing")
    args = ap.parse_args()

    files = covered_files()
    lines = [f"{sha256_file(full)}  {rel}" for rel, full in files]

    if args.check:
        if not os.path.exists(MANIFEST):
            print("SHA256SUMS is missing")
            return 1
        with open(MANIFEST, encoding="utf-8") as fh:
            have = [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]
        if have == lines:
            print(f"SHA256SUMS is current ({len(lines)} files)")
            return 0
        print("SHA256SUMS is out of date")
        for ln in set(lines) - set(have):
            print(f"  + {ln}")
        for ln in set(have) - set(lines):
            print(f"  - {ln}")
        return 1

    os.makedirs(_repo.MANIFESTS, exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8") as fh:
        fh.write(HEADER)
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {_repo.rel(MANIFEST)} ({len(lines)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
