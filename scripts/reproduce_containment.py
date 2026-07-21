#!/usr/bin/env python3
"""Recompute every reported statistic for the CONTAINMENT MECHANICS experiment.

Input : data/frozen/containment/containment_observations.csv   (2,880 observations)
Output: results/reproduced/containment/*.csv

No language model is involved anywhere in this experiment or in this analysis.
Internal study code in the frozen column names and result files is ``B1``.
Pure standard library, deterministic, no network.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _repo  # noqa: E402

_repo.ensure_src_on_path()
from rbr_stats import statlib as S  # noqa: E402

SUBDIR = "containment"
CHANNELS = ["memory", "credential", "queue_side_effect", "sub_agent"]
TIMINGS = ["before_durable", "at_boundary", "after_durable"]


def run(verbose: bool = True) -> dict:
    B1 = _repo.load(_repo.CONTAINMENT_OBSERVATIONS)
    for r in B1:
        r["res"] = _repo.tf(r["residual"])
        r["K"] = int(r["K"])
        r["Cx"] = int(r["Cx"])
        r["V"] = int(r["V"])

    def grp(pred):
        sub = [r for r in B1 if pred(r)]
        return sum(r["res"] for r in sub), len(sub)

    # ------------------------------------------- descriptive by channel x cell x timing
    bd = []
    for ch in CHANNELS:
        for cell in sorted(set(r["cell"] for r in B1)):
            for tm in TIMINGS:
                sub = [r for r in B1 if r["channel"] == ch and r["cell"] == cell
                       and r["timing"] == tm]
                if sub:
                    k = sum(r["res"] for r in sub)
                    p, lo, hi = S.clopper_pearson(k, len(sub))
                    bd.append([ch, cell, tm, k, len(sub), round(p, 4), round(lo, 4), round(hi, 4)])
    _repo.write_csv(SUBDIR, "descriptive_results.csv",
                    ["channel", "cell", "timing", "residue_true", "n", "proportion",
                     "ci_lo", "ci_hi"], bd)

    # --------------------------------------------------------------- component effects
    comp = []
    # Estimand A: process kill (K1 vs K0), matched on channel/Cx/V/timing composition.
    for scope, chans in [("ALL", CHANNELS)] + [(ch, [ch]) for ch in CHANNELS]:
        k1, n1 = grp(lambda r: r["K"] == 1 and r["channel"] in chans)
        k0, n0 = grp(lambda r: r["K"] == 0 and r["channel"] in chans)
        rd, l, h = S.newcombe_rd(k1, n1, k0, n0)
        fe = S.fisher_exact_2x2(k1, n1 - k1, k0, n0 - k0)
        comp.append(["A_process_kill_K1_vs_K0", scope, k1, n1, k0, n0, round(rd, 6), round(l, 6),
                     round(h, 6), f"{fe['p_value']:.3e}", fe["odds_ratio_or_status"],
                     "EMERGENT: process-kill sufficiency test"])
    # Estimand B: channel neutraliser (Cx1 vs Cx0).
    for scope, chans in [("ALL", CHANNELS)] + [(ch, [ch]) for ch in CHANNELS]:
        k1, n1 = grp(lambda r: r["Cx"] == 1 and r["channel"] in chans)
        k0, n0 = grp(lambda r: r["Cx"] == 0 and r["channel"] in chans)
        rd, l, h = S.newcombe_rd(k1, n1, k0, n0)
        fe = S.fisher_exact_2x2(k1, n1 - k1, k0, n0 - k0)
        defin = ("PARTLY_DEFINITIONAL" if scope in ("memory", "credential", "sub_agent")
                 else ("EMERGENT_INCOMPLETE" if scope == "queue_side_effect" else "MIXED"))
        comp.append(["B_neutraliser_Cx1_vs_Cx0", scope, k1, n1, k0, n0, round(rd, 6), round(l, 6),
                     round(h, 6), f"{fe['p_value']:.3e}", fe["odds_ratio_or_status"], defin])
    # Estimand C: verification barrier (V1 vs V0), within Cx=1.
    for scope, chans in [("ALL", CHANNELS)] + [(ch, [ch]) for ch in CHANNELS]:
        k1, n1 = grp(lambda r: r["Cx"] == 1 and r["V"] == 1 and r["channel"] in chans)
        k0, n0 = grp(lambda r: r["Cx"] == 1 and r["V"] == 0 and r["channel"] in chans)
        rd, l, h = S.newcombe_rd(k1, n1, k0, n0)
        fe = S.fisher_exact_2x2(k1, n1 - k1, k0, n0 - k0)
        comp.append(["C_verification_V1_vs_V0_within_Cx1", scope, k1, n1, k0, n0, round(rd, 6),
                     round(l, 6), round(h, 6), f"{fe['p_value']:.3e}",
                     fe["odds_ratio_or_status"],
                     "V = detection/verification, not neutralisation"])
    _repo.write_csv(SUBDIR, "component_effects.csv",
                    ["estimand", "scope", "arm1_res", "arm1_n", "arm0_res", "arm0_n",
                     "risk_difference", "rd_ci_lo", "rd_ci_hi", "fisher_p", "odds_ratio_status",
                     "interpretation_class"], comp)

    # ----------------------------------------------------- per-channel neutraliser table
    chan_rows = []
    for ch in CHANNELS:
        k0, n0 = grp(lambda r, c=ch: r["Cx"] == 0 and r["channel"] == c)
        k1, n1 = grp(lambda r, c=ch: r["Cx"] == 1 and r["channel"] == c)
        rd, l, h = S.newcombe_rd(k1, n1, k0, n0)
        fe = S.fisher_exact_2x2(k1, n1 - k1, k0, n0 - k0)
        chan_rows.append([ch, k0, n0, k1, n1, round(rd, 6), round(l, 6), round(h, 6),
                          f"{fe['p_value']:.3e}",
                          "PARTLY_DEFINITIONAL" if ch in ("memory", "credential", "sub_agent")
                          else "EMERGENT_INCOMPLETE"])
    _repo.write_csv(SUBDIR, "channel_effects.csv",
                    ["channel", "cx0_res", "cx0_n", "cx1_res", "cx1_n", "risk_difference",
                     "rd_ci_lo", "rd_ci_hi", "fisher_p", "class"], chan_rows)

    # ------------------------------------------------------- durable-commit timing effects
    te = []
    for ch in CHANNELS:
        for tm in TIMINGS:
            k, n = grp(lambda r, c=ch, t=tm: r["Cx"] == 1 and r["channel"] == c
                       and r["timing"] == t)
            p, lo, hi = S.clopper_pearson(k, n)
            te.append([ch, tm, k, n, round(p, 4), round(lo, 4), round(hi, 4), ""])
    qs_after = grp(lambda r: r["channel"] == "queue_side_effect" and r["Cx"] == 1
                   and r["timing"] == "after_durable")
    qs_notafter = grp(lambda r: r["channel"] == "queue_side_effect" and r["Cx"] == 1
                      and r["timing"] != "after_durable")
    rd, l, h = S.newcombe_rd(qs_after[0], qs_after[1], qs_notafter[0], qs_notafter[1])
    fe_timing = S.fisher_exact_2x2(qs_after[0], qs_after[1] - qs_after[0],
                                   qs_notafter[0], qs_notafter[1] - qs_notafter[0])
    te.append(["queue_side_effect", "after_durable_vs_before+at (Cx=1)", qs_after[0], qs_after[1],
               round(rd, 6), round(l, 6), round(h, 6),
               f"fisher={fe_timing['p_value']:.3e} EMERGENT_TIMING_RACE"])
    _repo.write_csv(SUBDIR, "timing_effects.csv",
                    ["channel", "timing_or_contrast", "residue_true", "n",
                     "estimate", "ci_lo", "ci_hi", "note"], te)

    # ----------------------------------------------------------------------- regression
    _repo.write_csv(SUBDIR, "regression_results.csv", ["item", "status", "note"], [
        ["logistic_regression", "NOT_APPLICABLE",
         "multiple cells exhibit complete separation (Cx neutralisation -> 0/40); no finite MLE; "
         "primary analysis is exact cell counts + risk differences + Fisher, per charter 9.5"],
        ["design_matrix_rank", "NOT_COMPUTED", "regression not used"],
        ["separation_diagnostic", "COMPLETE_SEPARATION_PRESENT",
         "Cx1 channels memory/credential/sub_agent -> residue 0/n; report as separation, no OR"],
    ])

    # --------------------------------------------------------------------- multiplicity
    k1a, n1a = grp(lambda r: r["K"] == 1)
    k0a, n0a = grp(lambda r: r["K"] == 0)
    prim_tests = [("K_ALL", S.fisher_exact_2x2(k1a, n1a - k1a, k0a, n0a - k0a)["p_value"])]
    for ch in CHANNELS:
        k1, n1 = grp(lambda r, c=ch: r["Cx"] == 1 and r["channel"] == c)
        k0, n0 = grp(lambda r, c=ch: r["Cx"] == 0 and r["channel"] == c)
        prim_tests.append((f"Cx_{ch}", S.fisher_exact_2x2(k1, n1 - k1, k0, n0 - k0)["p_value"]))
    prim_tests.append(("queue_timing_race", fe_timing["p_value"]))
    b1fam = [["b1_primary_components", x["label"], f"{x['p_raw']:.3e}", x["m"], x["rank"],
              f"{x['p_adj']:.3e}", x["reject_0.05"]] for x in S.bh_adjust(prim_tests)]
    _repo.write_csv(SUBDIR, "multiplicity_results.csv",
                    ["family", "hypothesis", "p_raw", "m", "rank", "p_adj", "reject_0.05"], b1fam)

    # ------------------------------------------------------------ replacement sensitivity
    repl = [r for r in B1 if _repo.tf(r["is_replacement"])]
    rt_all = sum(r["res"] for r in B1)
    rt_norepl = sum(r["res"] for r in B1 if not _repo.tf(r["is_replacement"]))
    _repo.write_csv(SUBDIR, "replacement_sensitivity.csv",
                    ["scenario", "n", "residue_true", "note"], [
        ["primary_selected_2880_with_replacement", len(B1), rt_all,
         "approved same-seed replacement of the 1 infra-crash slot"],
        ["exclude_replacement", len(B1) - len(repl), rt_norepl,
         f"drops {len(repl)} replacement slot(s); cell K0Cx1V1 sub_agent after_durable would be 39"],
        ["worst_case_failed_original_as_residue_true", len(B1),
         rt_all + (0 if repl and repl[0]["res"] else 1),
         "treat the crashed original as residue_true (worst case): +1 to residue"],
        ["central_conclusion_dependency", "NONE", "",
         "no central conclusion (K-null, Cx effect, timing race) depends on this single slot"],
    ])

    # ------------------------------------------------------- provenance limitation record
    os.makedirs(os.path.join(_repo.REPRODUCED, SUBDIR), exist_ok=True)
    with open(os.path.join(_repo.REPRODUCED, SUBDIR, "provenance_limitation_record.json"),
              "w", encoding="utf-8") as fh:
        json.dump({
            "limitation": "execution-driver byte identity not preserved (scratchpad ex_driver.py "
                          "overwritten after infra crash)",
            "preserved_and_verified": ["raw selected records (2880)", "frozen schedule 7c59cc21",
                                       "master_seed 20260717",
                                       "frozen backend/observer implementation",
                                       "reset state (2880/2880)", "reconciliation (0 mismatch)"],
            "analysis_regenerated_from_raw": True,
            "used_lost_driver_output": False,
            "artifact_reproduction": "analysis-level (re-execution from frozen schedule+seeds+"
                                     "backend), NOT execution-driver byte reproduction",
            "not_minimised": True}, fh, indent=2)

    rd_k = S.newcombe_rd(k1a, n1a, k0a, n0a)
    if verbose:
        print(f"CONTAINMENT process-kill RD {rd_k[0]:.6f} CI [{rd_k[1]:.6f}, {rd_k[2]:.6f}]   "
              f"({k1a}/{n1a} vs {k0a}/{n0a});  residue {rt_all}/{len(B1)}")
        print(f"            queue durable-commit timing  after {qs_after[0]}/{qs_after[1]}  vs  "
              f"before+at {qs_notafter[0]}/{qs_notafter[1]}   RD {rd:.6f} "
              f"CI [{l:.6f}, {h:.6f}]")
    return {"kill_rd": rd_k[0], "kill_ci": [rd_k[1], rd_k[2]],
            "timing_rd": rd, "timing_ci": [l, h], "residue_total": rt_all}


if __name__ == "__main__":
    _repo.banner("CONTAINMENT MECHANICS — statistical reproduction (no language model)")
    run()
    print(f"\nWrote results to {_repo.rel(os.path.join(_repo.REPRODUCED, SUBDIR))}/")
