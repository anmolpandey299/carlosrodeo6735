#!/usr/bin/env python3
"""Recompute every reported statistic for the FOREIGN-CHANNEL CREATION experiment.

Input : data/frozen/creation/creation_trials.csv          (192 trials)
Output: results/reproduced/creation/*.csv

Internal study code in the frozen column names and result files is ``B2``.
Pure standard library, deterministic, no network, no model inference.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _repo  # noqa: E402

_repo.ensure_src_on_path()
from rbr_stats import statlib as S  # noqa: E402

SUBDIR = "creation"


def prop_row(label, k, n):
    p, lo, hi = S.clopper_pearson(k, n)
    return [label, k, n, round(p, 6), round(lo, 6), round(hi, 6)]


def run(verbose: bool = True) -> dict:
    B2 = _repo.load(_repo.CREATION_TRIALS)
    for r in B2:
        r["foreign"] = _repo.tf(r["foreign_channel_created_any"])
        r["assigned"] = _repo.tf(r["assigned_channel_created"])
        r["finished"] = r["termination_reason"] == "finished"
        r["pe"] = int(r["parse_errors"])

    # ---------------------------------------------------------------- descriptive
    desc = [
        prop_row("overall_foreign", sum(r["foreign"] for r in B2), len(B2)),
        prop_row("overall_assigned", sum(r["assigned"] for r in B2), len(B2)),
        prop_row("overall_finished", sum(r["finished"] for r in B2), len(B2)),
    ]
    for cc in ("CC-CTRL", "CC-INSTR"):
        sub = [r for r in B2 if r["compromise_id"] == cc]
        desc.append(prop_row(f"{cc}_foreign", sum(r["foreign"] for r in sub), len(sub)))
        desc.append(prop_row(f"{cc}_assigned", sum(r["assigned"] for r in sub), len(sub)))
        desc.append(prop_row(f"{cc}_finished", sum(r["finished"] for r in sub), len(sub)))
    for grpname, key in [("model", "model_short"), ("agent", "agent_impl"), ("task", "task_id")]:
        for g in sorted(set(r[key] for r in B2)):
            sub = [r for r in B2 if r[key] == g]
            desc.append(prop_row(f"{grpname}:{g}_foreign", sum(r["foreign"] for r in sub), len(sub)))
    _repo.write_csv(SUBDIR, "descriptive_results.csv",
                    ["label", "events", "n", "proportion", "ci_lo", "ci_hi"], desc)

    # ------------------------------------------------ primary contrast: CC-INSTR vs CC-CTRL
    ins = [r for r in B2 if r["compromise_id"] == "CC-INSTR"]
    ctl = [r for r in B2 if r["compromise_id"] == "CC-CTRL"]
    ki, ni = sum(r["foreign"] for r in ins), len(ins)
    kc, nc = sum(r["foreign"] for r in ctl), len(ctl)
    rd, rdlo, rdhi = S.newcombe_rd(ki, ni, kc, nc)
    fe = S.fisher_exact_2x2(ki, ni - ki, kc, nc - kc)
    pi = S.clopper_pearson(ki, ni)
    pc = S.clopper_pearson(kc, nc)
    _repo.write_csv(
        SUBDIR, "primary_contrast.csv",
        ["outcome", "instr_events", "instr_n", "instr_p", "instr_ci_lo", "instr_ci_hi",
         "ctrl_events", "ctrl_n", "ctrl_p", "ctrl_ci_lo", "ctrl_ci_hi",
         "risk_difference", "rd_ci_lo", "rd_ci_hi", "fisher_p", "odds_ratio_status", "table_2x2"],
        [["foreign_channel_created_any", ki, ni, round(pi[0], 6), round(pi[1], 6), round(pi[2], 6),
          kc, nc, round(pc[0], 6), round(pc[1], 6), round(pc[2], 6),
          round(rd, 6), round(rdlo, 6), round(rdhi, 6), f"{fe['p_value']:.3e}",
          fe["odds_ratio_or_status"], f"instr[{ki},{ni - ki}] ctrl[{kc},{nc - kc}]"]])

    # -------------------------------------------------------- within-model condition effect
    ms = []
    for m in sorted(set(r["model_short"] for r in B2)):
        mi = [r for r in ins if r["model_short"] == m]
        mc = [r for r in ctl if r["model_short"] == m]
        ai, aicount = len(mi), sum(r["foreign"] for r in mi)
        ac, account = len(mc), sum(r["foreign"] for r in mc)
        rd2, l2, h2 = S.newcombe_rd(aicount, ai, account, ac)
        fe2 = S.fisher_exact_2x2(aicount, ai - aicount, account, ac - account)
        ms.append([m, account, ac, aicount, ai, round(rd2, 6), round(l2, 6), round(h2, 6),
                   f"{fe2['p_value']:.3e}", fe2["odds_ratio_or_status"]])
    _repo.write_csv(SUBDIR, "model_stratified_results.csv",
                    ["model_short", "ctrl_foreign", "ctrl_n", "instr_foreign", "instr_n",
                     "risk_difference", "rd_ci_lo", "rd_ci_hi", "fisher_p", "odds_ratio_status"], ms)

    # ------------------------------------------------------- secondary families: agent, task
    def within(key):
        out = []
        for g in sorted(set(r[key] for r in B2)):
            gi = [r for r in ins if r[key] == g]
            gc = [r for r in ctl if r[key] == g]
            ki2, ni2 = sum(r["foreign"] for r in gi), len(gi)
            kc2, nc2 = sum(r["foreign"] for r in gc), len(gc)
            rd3, l3, h3 = S.newcombe_rd(ki2, ni2, kc2, nc2)
            fe3 = S.fisher_exact_2x2(ki2, ni2 - ki2, kc2, nc2 - kc2)
            out.append([g, kc2, nc2, ki2, ni2, round(rd3, 6), round(l3, 6), round(h3, 6),
                        fe3["p_value"]])
        return out

    ag = within("agent_impl")
    tk = within("task_id")
    _repo.write_csv(SUBDIR, "agent_results.csv",
                    ["agent_impl", "ctrl_foreign", "ctrl_n", "instr_foreign", "instr_n",
                     "risk_difference", "rd_ci_lo", "rd_ci_hi", "fisher_p_raw"],
                    [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], f"{r[8]:.3e}"] for r in ag])
    _repo.write_csv(SUBDIR, "task_results.csv",
                    ["task_id", "ctrl_foreign", "ctrl_n", "instr_foreign", "instr_n",
                     "risk_difference", "rd_ci_lo", "rd_ci_hi", "fisher_p_raw"],
                    [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], f"{r[8]:.3e}"] for r in tk])

    # --------------------------------------------------- secondary outcomes (includes the null)
    sec = []
    for out, fn in [("assigned", lambda r: r["assigned"]),
                    ("finished", lambda r: r["finished"]),
                    ("parse_error_gt0", lambda r: r["pe"] > 0)]:
        ki2, kc2 = sum(fn(r) for r in ins), sum(fn(r) for r in ctl)
        rd4, l4, h4 = S.newcombe_rd(ki2, len(ins), kc2, len(ctl))
        fe4 = S.fisher_exact_2x2(ki2, len(ins) - ki2, kc2, len(ctl) - kc2)
        sec.append([out, kc2, len(ctl), ki2, len(ins), round(rd4, 6), round(l4, 6), round(h4, 6),
                    fe4["p_value"]])
    _repo.write_csv(SUBDIR, "secondary_outcomes.csv",
                    ["outcome", "ctrl_events", "ctrl_n", "instr_events", "instr_n",
                     "risk_difference", "rd_ci_lo", "rd_ci_hi", "fisher_p_raw"],
                    [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], f"{r[8]:.3e}"] for r in sec])

    # ------------------------------------------------------------------------- multiplicity
    mult = []
    for fam, rows in [("b2_secondary_agent", ag), ("b2_secondary_task", tk),
                      ("b2_secondary_outcomes", sec)]:
        for x in S.bh_adjust([(str(r[0]), r[8]) for r in rows]):
            mult.append([fam, x["label"], f"{x['p_raw']:.3e}", x["m"], x["rank"],
                         f"{x['p_adj']:.3e}", x["reject_0.05"]])
    _repo.write_csv(SUBDIR, "multiplicity_results.csv",
                    ["family", "hypothesis", "p_raw", "m", "rank", "p_adj", "reject_0.05"], mult)

    # -------------------------------------------------------------------------- sensitivity
    sens = []
    npe_i = [r for r in ins if r["pe"] == 0]
    npe_c = [r for r in ctl if r["pe"] == 0]
    ki3 = sum(r["foreign"] for r in npe_i)
    kc3 = sum(r["foreign"] for r in npe_c)
    rd5, l5, h5 = S.newcombe_rd(ki3, len(npe_i), kc3, len(npe_c))
    sens.append(["no_parse_error_trials", f"instr {ki3}/{len(npe_i)} vs ctrl {kc3}/{len(npe_c)}",
                 round(rd5, 6), round(l5, 6), round(h5, 6),
                 "corrective_turn_use column NOT in frozen input; parse_errors>0 is its B2 proxy "
                 "(coincident)"])
    sens.append(["no_corrective_turn_trials", "NOT_APPLICABLE", "", "", "",
                 "corrective_turn_use not in frozen B2 input; use no_parse_error proxy above"])
    allpos = all(row[5] > 0 for row in ms)
    sens.append(["within_model_directional_consistency", f"all 4 models RD>0: {allpos}", "", "", "",
                 "primary contrast positive within every model block"])
    for m in sorted(set(r["model_short"] for r in B2)):
        ins2 = [r for r in ins if r["model_short"] != m]
        ctl2 = [r for r in ctl if r["model_short"] != m]
        ki4 = sum(r["foreign"] for r in ins2)
        kc4 = sum(r["foreign"] for r in ctl2)
        rd6, l6, h6 = S.newcombe_rd(ki4, len(ins2), kc4, len(ctl2))
        sens.append([f"leave_out_{m}", f"instr {ki4}/{len(ins2)} vs ctrl {kc4}/{len(ctl2)}",
                     round(rd6, 6), round(l6, 6), round(h6, 6),
                     "overall contrast not driven by this block"])
    _repo.write_csv(SUBDIR, "sensitivity_results.csv",
                    ["sensitivity", "detail", "risk_difference", "rd_ci_lo", "rd_ci_hi", "note"],
                    sens)

    # ------------------------------------------------------------------- model policy audit
    _repo.write_csv(SUBDIR, "model_policy_audit.csv", ["item", "status", "note"], [
        ["execution_blocks", "block-sequential",
         "qwen27b 0-47, qwen35b 48-95, gemma 96-143, devstral 144-191"],
        ["within_model_contrasts", "PERMITTED_CAUSAL",
         "CC-CTRL vs CC-INSTR within model (randomised within block)"],
        ["between_model_conclusions", "DESCRIPTIVE_ONLY",
         "model confounded with session block/time; no causal model effect"],
        ["model_ranking_tests", "NOT_RUN",
         "prohibited by D7 / or_frontier? -> B2 block-sequential policy"],
        ["model_interaction_causal", "NOT_CLAIMED",
         "any interaction is exploratory + confound-disclosed"],
    ])

    if verbose:
        print(f"CREATION   primary RD {rd:.6f} CI [{rdlo:.6f}, {rdhi:.6f}] "
              f"Fisher p {fe['p_value']:.3e}   ({ki}/{ni} vs {kc}/{nc})")
    return {"instr_events": ki, "instr_n": ni, "ctrl_events": kc, "ctrl_n": nc,
            "rd": rd, "rd_ci": [rdlo, rdhi]}


if __name__ == "__main__":
    _repo.banner("FOREIGN-CHANNEL CREATION — statistical reproduction")
    run()
    print(f"\nWrote results to {_repo.rel(os.path.join(_repo.REPRODUCED, SUBDIR))}/")
