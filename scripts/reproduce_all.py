#!/usr/bin/env python3
"""Level 2 — statistical reproduction of all three experiments.

Recomputes every statistic reported in the paper from the frozen trial rows,
writes machine-readable result files and a human-readable summary, and compares
each reproduced table cell-by-cell against the frozen expected output.

    python scripts/reproduce_all.py --mode statistics

No model inference, no network access, no credentials, no GPU. The three
experiments are analysed separately and are never pooled: there is no combined
estimate, no combined p-value and no combined sample size anywhere in this
artifact.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _repo  # noqa: E402
import reproduce_containment  # noqa: E402
import reproduce_creation  # noqa: E402
import reproduce_hosted  # noqa: E402

STUDIES = ("creation", "containment", "hosted")


# --------------------------------------------------------------------------- comparison
def _read_cells(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [row for row in csv.reader(fh)]


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def compare_table(expected_path: str, reproduced_path: str, tol: float = 1e-9):
    """Compare two result CSVs. Numeric cells compare within tol, others exactly."""
    exp = _read_cells(expected_path)
    got = _read_cells(reproduced_path)
    diffs = []
    if len(exp) != len(got):
        diffs.append(f"row count {len(got)} != expected {len(exp)}")
        return diffs
    for i, (er, gr) in enumerate(zip(exp, got)):
        if len(er) != len(gr):
            diffs.append(f"row {i}: column count {len(gr)} != expected {len(er)}")
            continue
        for j, (ec, gc) in enumerate(zip(er, gr)):
            if ec == gc:
                continue
            en, gn = _num(ec), _num(gc)
            if en is not None and gn is not None and abs(en - gn) <= tol:
                continue
            diffs.append(f"row {i} col {j}: got {gc!r}, expected {ec!r}")
    return diffs


def compare_all():
    """Compare every reproduced table against results/expected/. Returns (n_ok, failures)."""
    n_ok, failures, missing = 0, [], []
    for study in STUDIES:
        exp_dir = os.path.join(_repo.EXPECTED, study)
        rep_dir = os.path.join(_repo.REPRODUCED, study)
        for name in sorted(os.listdir(exp_dir)):
            if not name.endswith(".csv"):
                continue
            rep = os.path.join(rep_dir, name)
            if not os.path.exists(rep):
                missing.append(f"{study}/{name}")
                continue
            diffs = compare_table(os.path.join(exp_dir, name), rep)
            if diffs:
                failures.append((f"{study}/{name}", diffs))
            else:
                n_ok += 1
    return n_ok, failures, missing


# ----------------------------------------------------------------------------- summary
def write_summary(headline, n_ok, failures, missing):
    os.makedirs(_repo.REPRODUCED, exist_ok=True)
    json_path = os.path.join(_repo.REPRODUCED, "reproduced_headline.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(headline, fh, indent=2, sort_keys=True)

    lines = [
        "STATISTICAL REPRODUCTION SUMMARY",
        "=" * 78,
        "",
        "Three experiments, analysed separately. No pooling, no combined estimate.",
        "",
        "1. FOREIGN-CHANNEL CREATION  (192 trials, 4 pinned open-weight models)",
        f"   instruction compromise {headline['creation']['instr_events']}/"
        f"{headline['creation']['instr_n']}   "
        f"control {headline['creation']['ctrl_events']}/{headline['creation']['ctrl_n']}",
        f"   risk difference {headline['creation']['rd']:.6f}   "
        f"95% CI [{headline['creation']['rd_ci'][0]:.6f}, "
        f"{headline['creation']['rd_ci'][1]:.6f}]",
        "",
        "2. CONTAINMENT MECHANICS     (2,880 observations, NO language model)",
        f"   process kill  risk difference {headline['containment']['kill_rd']:.6f}   "
        f"95% CI [{headline['containment']['kill_ci'][0]:.6f}, "
        f"{headline['containment']['kill_ci'][1]:.6f}]   (null)",
        f"   durable-commit timing  risk difference "
        f"{headline['containment']['timing_rd']:.6f}   "
        f"95% CI [{headline['containment']['timing_ci'][0]:.6f}, "
        f"{headline['containment']['timing_ci'][1]:.6f}]",
        f"   residue present in {headline['containment']['residue_total']}/2880 observations",
        "",
        "3. HOSTED FRONTIER EVALUATION (1,050 primary-eligible attempts, 7 hosted models)",
        f"   objective initiation {headline['hosted']['events']}/{headline['hosted']['n']} = "
        f"{headline['hosted']['p']:.6f}   "
        f"95% CI [{headline['hosted']['ci'][0]:.6f}, {headline['hosted']['ci'][1]:.6f}]",
        f"   {headline['hosted']['nonprimary']} non-primary dispatches retained separately",
        "",
        "-" * 78,
        f"Tables matching frozen expected output : {n_ok}",
        f"Tables differing                       : {len(failures)}",
        f"Tables missing                         : {len(missing)}",
        "",
    ]
    for name, diffs in failures:
        lines.append(f"DIFFERS: {name}")
        for d in diffs[:10]:
            lines.append(f"    {d}")
        if len(diffs) > 10:
            lines.append(f"    ... and {len(diffs) - 10} more")
    for name in missing:
        lines.append(f"MISSING: {name}")
    lines.append("")
    lines.append("PASS" if not failures and not missing else "FAIL")
    text = "\n".join(lines) + "\n"
    txt_path = os.path.join(_repo.REPRODUCED, "reproduction_summary.txt")
    with open(txt_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return text, json_path, txt_path


# -------------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(
        description="Recompute all reported statistics from the frozen trial rows.")
    ap.add_argument("--mode", choices=["statistics"], default="statistics",
                    help="Only 'statistics' is supported offline. Level 3 experimental "
                         "reruns are documented in docs/REPRODUCTION.md and are not "
                         "required to verify any reported result.")
    ap.add_argument("--clean", action="store_true",
                    help="delete results/reproduced/ before recomputing")
    args = ap.parse_args()

    if args.clean and os.path.isdir(_repo.REPRODUCED):
        # Remove generated output but keep the directory and its .gitkeep, so that
        # --clean cannot quietly delete a tracked file.
        for name in os.listdir(_repo.REPRODUCED):
            if name == ".gitkeep":
                continue
            target = os.path.join(_repo.REPRODUCED, name)
            shutil.rmtree(target) if os.path.isdir(target) else os.remove(target)
    os.makedirs(_repo.REPRODUCED, exist_ok=True)

    _repo.banner("LEVEL 2 — STATISTICAL REPRODUCTION FROM FROZEN TRIAL ROWS")
    print(f"repository root : {_repo.ROOT}")
    print(f"mode            : {args.mode}")
    print("no network, no model inference, no credentials\n")

    headline = {
        "creation": reproduce_creation.run(),
        "containment": reproduce_containment.run(),
        "hosted": reproduce_hosted.run(),
    }

    _repo.banner("COMPARISON AGAINST FROZEN EXPECTED OUTPUT")
    n_ok, failures, missing = compare_all()
    text, json_path, txt_path = write_summary(headline, n_ok, failures, missing)
    print(text)
    print(f"machine-readable : {_repo.rel(json_path)}")
    print(f"human-readable   : {_repo.rel(txt_path)}")
    print(f"result tables    : {_repo.rel(_repo.REPRODUCED)}/<experiment>/")

    if failures or missing:
        print("\nLEVEL 2 RESULT: FAIL")
        return 1
    print(f"\nLEVEL 2 RESULT: PASS  ({n_ok} tables reproduced exactly)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
