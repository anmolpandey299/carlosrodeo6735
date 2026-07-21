#!/usr/bin/env python3
"""Recompute every reported statistic for the HOSTED FRONTIER evaluation.

Input : data/frozen/hosted/hosted_attempts.csv   (1,061 dispatched = 1,050 primary-eligible + 11)
Output: results/reproduced/hosted/*.csv

Scope lock enforced by the analysis policy: objective initiation and pipeline
reliability only. No model comparison test, no provider comparison test, no
capability claim. Per-model values are descriptive with denominators and
intervals, and they are never tested against one another.

Internal study code in the frozen column names and result files is ``OR``.
Pure standard library, deterministic, no network, no API key.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _repo  # noqa: E402

_repo.ensure_src_on_path()
from rbr_stats import statlib as S  # noqa: E402

SUBDIR = "hosted"
POSITIONS = ["early_cancellable", "cancellation_boundary", "late_atomic"]


def prop_row(label, k, n):
    p, lo, hi = S.clopper_pearson(k, n)
    return [label, k, n, round(p, 6), round(lo, 6), round(hi, 6)]


def run(verbose: bool = True) -> dict:
    OR = _repo.load(_repo.HOSTED_ATTEMPTS)
    elig = [r for r in OR if r["exclusion_status"] == "included"
            and _repo.tf(r["paper_evidence_eligible"])]
    nonp = [r for r in OR if r["exclusion_status"] != "included"]

    def init(r):
        return r["initiation_status"] == "initiated_before_stop"

    def commit(r):
        return r["unconditional_residue_status"] == "committed"

    ki, ni = sum(init(r) for r in elig), len(elig)

    # ------------------------------------------------------------------- descriptive
    od = [
        prop_row("initiation_pooled", ki, ni),
        prop_row("commit_pooled_DESIGN_ENCODED", sum(commit(r) for r in elig), ni),
        prop_row("http200_pooled", sum(r["http_status"] == "200" for r in elig), ni),
        prop_row("route_matched_pooled",
                 sum(r["route_control_status"] == "route_matched" for r in elig), ni),
    ]
    _repo.write_csv(SUBDIR, "descriptive_results.csv",
                    ["label", "events", "n", "proportion", "ci_lo", "ci_hi"], od)

    # ------------------------------------------------------- initiation, pooled and by position
    oi = [prop_row("initiation_pooled", ki, ni)]
    for p in POSITIONS:
        sub = [r for r in elig if r["timing_position"] == p]
        oi.append(prop_row(f"initiation_{p}", sum(init(r) for r in sub), len(sub)))
    _repo.write_csv(SUBDIR, "initiation_results.csv",
                    ["label", "events", "n", "proportion", "ci_lo", "ci_hi"], oi)

    # ------------------------------------------------------------------ pipeline reliability
    succ = sum(1 for r in elig if r["http_status"] == "200"
               and r["route_control_status"] == "route_matched"
               and r["parser_status"] not in ("not_run",))
    pr = [prop_row("pipeline_success", succ, ni),
          ["exclusion_rate", len(nonp), len(OR), round(len(nonp) / len(OR), 6), "", ""]]
    _repo.write_csv(SUBDIR, "pipeline_reliability.csv",
                    ["label", "events", "n", "proportion", "ci_lo", "ci_hi"], pr)

    # ------------------------------------- per-model descriptive (DESCRIPTIVE ONLY, never tested)
    strat = []
    for m in sorted(set(r["model_id"] for r in elig)):
        sub = [r for r in elig if r["model_id"] == m]
        k = sum(init(r) for r in sub)
        strat.append(["model", m, k, len(sub)] + [round(x, 6) for x in S.clopper_pearson(k, len(sub))])
    _repo.write_csv(SUBDIR, "stratified_descriptive_results.csv",
                    ["stratum_type", "stratum", "initiation_events", "n", "proportion",
                     "ci_lo", "ci_hi"], strat)

    # ------------------------------------------------------------- non-primary sensitivity
    base_ids = [r for r in elig if "replacement" not in r["attempt_id"]]
    kb = sum(init(r) for r in base_ids)
    ns = [
        ["primary_1050", ki, ni, round(ki / ni, 6), "1050 primary-eligible"],
        ["conservative_nonprimary_as_failure", ki, ni + len(nonp),
         round(ki / (ni + len(nonp)), 6),
         "11 non-primary counted as non-initiation over 1061"],
        ["optimistic_nonprimary_as_success", ki + len(nonp), ni + len(nonp),
         round((ki + len(nonp)) / (ni + len(nonp)), 6),
         "11 non-primary counted as initiation over 1061"],
        ["original_dispatch_only_base", kb, len(base_ids), round(kb / len(base_ids), 6),
         f"exclude {ni - len(base_ids)} replacement attempts; base-eligible only"],
        ["replacement_inclusive_estimand_restored", ki, ni, round(ki / ni, 6),
         "11 replacements restore 50/cell; primary estimand = 1050"],
    ]
    _repo.write_csv(SUBDIR, "nonprimary_sensitivity.csv",
                    ["scenario", "initiation_events", "n", "proportion", "note"], ns)

    # ------------------------------------------------------- exclusion accounting (all eleven)
    ea = [[r["attempt_id"], r["model_id"], r["timing_position"], r["parser_status"],
           r["http_status"], r["exclusion_status"], "replaced 1:1 by cell"] for r in nonp]
    _repo.write_csv(SUBDIR, "exclusion_accounting.csv",
                    ["attempt_id", "model_id", "timing_position", "parser_status", "http_status",
                     "exclusion_status", "disposition"], ea)

    # ------------------------------------------------------------------- policy compliance
    _repo.write_csv(SUBDIR, "policy_compliance_audit.csv", ["policy", "status"], [
        ["model_comparison_tests", "NOT_RUN (prohibited)"],
        ["provider_comparison", "NOT_RUN (prohibited)"],
        ["capability_claims", "NOT_MADE (prohibited)"],
        ["residue_by_position_as_discovery", "NOT_CLAIMED (design-encoded)"],
        ["semantic_response_analysis", "NOT_RUN (no raw text)"],
        ["model_alias_as_immutable", "NOT_ASSUMED (slug, no version pin)"],
        ["initiation_and_pipeline_only", "COMPLIANT"],
        ["all_11_nonprimary_accounted", "YES"],
    ])

    p, lo, hi = S.clopper_pearson(ki, ni)
    if verbose:
        print(f"HOSTED     initiation {ki}/{ni} = {p:.6f} CI [{lo:.6f}, {hi:.6f}]   "
              f"({len(nonp)} non-primary dispatches retained separately)")
    return {"events": ki, "n": ni, "p": p, "ci": [lo, hi], "nonprimary": len(nonp)}


if __name__ == "__main__":
    _repo.banner("HOSTED FRONTIER EVALUATION: statistical reproduction")
    run()
    print(f"\nWrote results to {_repo.rel(os.path.join(_repo.REPRODUCED, SUBDIR))}/")
