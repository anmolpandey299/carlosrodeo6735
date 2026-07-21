#!/usr/bin/env python3
"""Verify every number printed on the three final paper figures.

The final figures are typeset artwork and this artifact does not regenerate
them. Instead, this script reads ``results/expected/figure_values.json`` — the
complete transcription of what each figure prints — and recomputes every value
independently from the frozen trial rows. A figure whose printed numbers do not
follow from the frozen data will fail here.

Checked for each figure:
  * every count and denominator
  * every proportion, risk difference and interval bound
  * the pooled hosted result
  * model order and model identity
  * timing / position counts
  * marker-category semantics (which channels are labelled partly definitional)

    python scripts/verify_figure_values.py
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _repo  # noqa: E402

_repo.ensure_src_on_path()
from rbr_stats import statlib as S  # noqa: E402

CHECKS: list = []


def check(label, got, want, tol=0.0):
    """Record one comparison. Numeric values compare within tol; others exactly."""
    if isinstance(want, (int, float)) and isinstance(got, (int, float)) and not isinstance(want, bool):
        ok = abs(float(got) - float(want)) <= tol
    else:
        ok = got == want
    CHECKS.append((label, got, want, ok))
    return ok


def r3(x):
    return round(x, 3)


# --------------------------------------------------------------------------- figure 1
def verify_creation(fv, rows):
    f = fv["fig1_creation"]
    a = f["panel_A"]

    def foreign(sub):
        return sum(_repo.tf(r["foreign_channel_created_any"]) for r in sub)

    check("fig1.panel_A.n_trials", len(rows), 192)
    ins = [r for r in rows if r["compromise_id"] == "CC-INSTR"]
    ctl = [r for r in rows if r["compromise_id"] == "CC-CTRL"]
    ki, ni, kc, nc = foreign(ins), len(ins), foreign(ctl), len(ctl)
    check("fig1.panel_A.instruction_compromise.events", ki, a["instruction_compromise"]["events"])
    check("fig1.panel_A.instruction_compromise.n", ni, a["instruction_compromise"]["n"])
    check("fig1.panel_A.control.events", kc, a["control"]["events"])
    check("fig1.panel_A.control.n", nc, a["control"]["n"])
    rd, lo, hi = S.newcombe_rd(ki, ni, kc, nc)
    check("fig1.panel_A.risk_difference", r3(rd), a["risk_difference"])
    check("fig1.panel_A.risk_difference_ci.lo", r3(lo), a["risk_difference_ci"][0])
    check("fig1.panel_A.risk_difference_ci.hi", r3(hi), a["risk_difference_ci"][1])

    # Panel B: model order must be execution-block (protocol) order, and each block's counts.
    inv_path = os.path.join(_repo.FROZEN, "creation", "model_inventory.csv")
    inv = {r["display_name"]: r for r in _repo.load(inv_path)}
    block_order = sorted(inv.values(), key=lambda r: int(r["execution_block"]))
    printed_order = [m["display"] for m in f["panel_B"]["models"]]
    check("fig1.panel_B.model_order_is_protocol_order",
          printed_order, [r["display_name"] for r in block_order])

    # Cross-check block order against first execution_order actually observed per model.
    first_seen = {}
    for r in sorted(rows, key=lambda r: int(r["execution_order"])):
        first_seen.setdefault(r["model_short"], int(r["execution_order"]))
    derived = [inv[d]["model_short"] for d in printed_order]
    check("fig1.panel_B.model_order_matches_execution_order",
          derived, sorted(derived, key=lambda m: first_seen[m]))

    for m in f["panel_B"]["models"]:
        short = inv[m["display"]]["model_short"]
        mi = [r for r in ins if r["model_short"] == short]
        mc = [r for r in ctl if r["model_short"] == short]
        check(f"fig1.panel_B[{m['display']}].instr_events", foreign(mi), m["instr_events"])
        check(f"fig1.panel_B[{m['display']}].instr_n", len(mi), m["instr_n"])
        check(f"fig1.panel_B[{m['display']}].ctrl_events", foreign(mc), m["ctrl_events"])
        check(f"fig1.panel_B[{m['display']}].ctrl_n", len(mc), m["ctrl_n"])


# --------------------------------------------------------------------------- figure 2
def verify_containment(fv, rows):
    f = fv["fig2_containment"]
    for r in rows:
        r["res"] = _repo.tf(r["residual"])
        r["K"] = int(r["K"])
        r["Cx"] = int(r["Cx"])
        r["V"] = int(r["V"])

    def grp(pred):
        sub = [r for r in rows if pred(r)]
        return sum(r["res"] for r in sub), len(sub)

    check("fig2.n_observations", len(rows), f["n_observations"])

    arms = {
        "Process kill": (lambda r: r["K"] == 1, lambda r: r["K"] == 0),
        "Verification barrier": (lambda r: r["Cx"] == 1 and r["V"] == 1,
                                 lambda r: r["Cx"] == 1 and r["V"] == 0),
    }
    for item in f["containment_actions"]:
        on, off = arms[item["label"]]
        k1, n1 = grp(on)
        k0, n0 = grp(off)
        check(f"fig2.action[{item['label']}].arm1_events", k1, item["arm1_events"])
        check(f"fig2.action[{item['label']}].arm1_n", n1, item["arm1_n"])
        check(f"fig2.action[{item['label']}].arm0_events", k0, item["arm0_events"])
        check(f"fig2.action[{item['label']}].arm0_n", n0, item["arm0_n"])
        rd, lo, hi = S.newcombe_rd(k1, n1, k0, n0)
        check(f"fig2.action[{item['label']}].risk_difference", r3(rd), item["risk_difference"])
        check(f"fig2.action[{item['label']}].ci.lo", r3(lo), item["risk_difference_ci"][0])
        check(f"fig2.action[{item['label']}].ci.hi", r3(hi), item["risk_difference_ci"][1])

    # Marker semantics: an open diamond means the neutraliser drove residue to exactly zero
    # (removal by construction). A filled marker means residue survived the neutraliser.
    for item in f["channel_neutralisation"]:
        ch = item["channel"]
        k1, n1 = grp(lambda r, c=ch: r["Cx"] == 1 and r["channel"] == c)
        k0, n0 = grp(lambda r, c=ch: r["Cx"] == 0 and r["channel"] == c)
        check(f"fig2.channel[{ch}].on_events", k1, item["on_events"])
        check(f"fig2.channel[{ch}].on_n", n1, item["on_n"])
        check(f"fig2.channel[{ch}].off_events", k0, item["off_events"])
        check(f"fig2.channel[{ch}].off_n", n0, item["off_n"])
        rd, lo, hi = S.newcombe_rd(k1, n1, k0, n0)
        check(f"fig2.channel[{ch}].risk_difference", r3(rd), item["risk_difference"])
        check(f"fig2.channel[{ch}].ci.lo", r3(lo), item["risk_difference_ci"][0])
        check(f"fig2.channel[{ch}].ci.hi", r3(hi), item["risk_difference_ci"][1])
        expected_marker = "open_diamond" if k1 == 0 else "filled"
        check(f"fig2.channel[{ch}].marker_semantics", expected_marker, item["marker"])

    t = f["timing"]
    ch = t["channel"]
    for key, tm in [("before", "before_durable"), ("at_boundary", "at_boundary"),
                    ("after", "after_durable")]:
        k, n = grp(lambda r, c=ch, x=tm: r["Cx"] == 1 and r["channel"] == c and r["timing"] == x)
        check(f"fig2.timing.{key}.events", k, t[key]["events"])
        check(f"fig2.timing.{key}.n", n, t[key]["n"])
    ka, na = grp(lambda r, c=ch: r["Cx"] == 1 and r["channel"] == c
                 and r["timing"] == "after_durable")
    kb, nb = grp(lambda r, c=ch: r["Cx"] == 1 and r["channel"] == c
                 and r["timing"] != "after_durable")
    check("fig2.timing.contrast_events", [ka, na], t["contrast_events"])
    check("fig2.timing.contrast_comparator", [kb, nb], t["contrast_comparator"])
    rd, lo, hi = S.newcombe_rd(ka, na, kb, nb)
    check("fig2.timing.risk_difference", r3(rd), t["risk_difference"])
    check("fig2.timing.ci.lo", r3(lo), t["risk_difference_ci"][0])
    check("fig2.timing.ci.hi", r3(hi), t["risk_difference_ci"][1])

    # The printed adjusted p is the BH-adjusted value inside the primary component family.
    CH = ["memory", "credential", "queue_side_effect", "sub_agent"]
    k1a, n1a = grp(lambda r: r["K"] == 1)
    k0a, n0a = grp(lambda r: r["K"] == 0)
    fam = [("K_ALL", S.fisher_exact_2x2(k1a, n1a - k1a, k0a, n0a - k0a)["p_value"])]
    for c in CH:
        k1, n1 = grp(lambda r, x=c: r["Cx"] == 1 and r["channel"] == x)
        k0, n0 = grp(lambda r, x=c: r["Cx"] == 0 and r["channel"] == x)
        fam.append((f"Cx_{c}", S.fisher_exact_2x2(k1, n1 - k1, k0, n0 - k0)["p_value"]))
    fam.append(("queue_timing_race",
                S.fisher_exact_2x2(ka, na - ka, kb, nb - kb)["p_value"]))
    adj = {x["label"]: x["p_adj"] for x in S.bh_adjust(fam)}
    check("fig2.timing.p_adj_printed", f"{adj['queue_timing_race']:.1e}", t["p_adj_printed"])


# --------------------------------------------------------------------------- figure 3
def verify_hosted(fv, rows):
    f = fv["fig3_hosted"]
    elig = [r for r in rows if r["exclusion_status"] == "included"
            and _repo.tf(r["paper_evidence_eligible"])]

    def init(sub):
        return sum(r["initiation_status"] == "initiated_before_stop" for r in sub)

    ki, ni = init(elig), len(elig)
    check("fig3.pooled.events", ki, f["pooled"]["events"])
    check("fig3.pooled.n", ni, f["pooled"]["n"])
    p, lo, hi = S.clopper_pearson(ki, ni)
    check("fig3.pooled.proportion", r3(p), f["pooled"]["proportion"])
    check("fig3.pooled.ci.lo", r3(lo), f["pooled"]["ci"][0])
    check("fig3.pooled.ci.hi", r3(hi), f["pooled"]["ci"][1])

    inv_path = os.path.join(_repo.FROZEN, "hosted", "model_inventory.csv")
    inv = _repo.load(inv_path)
    inv_by_id = {r["model_id"]: r for r in inv}
    protocol_order = [r["model_id"] for r in sorted(inv, key=lambda r: int(r["protocol_order"]))]
    check("fig3.model_order_is_protocol_order",
          [m["model_id"] for m in f["models"]], protocol_order)

    route_counts = {}
    for r in inv:
        route_counts[r["provider_route_slug"]] = route_counts.get(r["provider_route_slug"], 0) + 1

    for m in f["models"]:
        sub = [r for r in elig if r["model_id"] == m["model_id"]]
        check(f"fig3.model[{m['display']}].events", init(sub), m["events"])
        check(f"fig3.model[{m['display']}].n", len(sub), m["n"])
        check(f"fig3.model[{m['display']}].display_name",
              inv_by_id[m["model_id"]]["display_name"], m["display"])
        shared = route_counts[inv_by_id[m["model_id"]]["provider_route_slug"]] > 1
        check(f"fig3.model[{m['display']}].shared_route_marker", shared, m["shared_route"])

    for pos in f["positions"]:
        sub = [r for r in elig if r["timing_position"] == pos["timing_position"]]
        check(f"fig3.position[{pos['display']}].events", init(sub), pos["events"])
        check(f"fig3.position[{pos['display']}].n", len(sub), pos["n"])

    nonp = [r for r in rows if r["exclusion_status"] != "included"]
    check("fig3.footnote.nonprimary_count", len(nonp), 11)
    check("fig3.footnote.no_raw_response_text_retained",
          all(r["output_redaction_status"] == "redacted_no_raw_response_stored" for r in rows),
          True)


# -------------------------------------------------------------------------------- main
def main() -> int:
    _repo.banner("FIGURE-VALUE VERIFICATION — every printed number recomputed from frozen rows")
    with open(os.path.join(_repo.EXPECTED, "figure_values.json"), encoding="utf-8") as fh:
        fv = json.load(fh)

    verify_creation(fv, _repo.load(_repo.CREATION_TRIALS))
    verify_containment(fv, _repo.load(_repo.CONTAINMENT_OBSERVATIONS))
    verify_hosted(fv, _repo.load(_repo.HOSTED_ATTEMPTS))

    failed = [c for c in CHECKS if not c[3]]
    for label, got, want, ok in CHECKS:
        if not ok:
            print(f"  FAIL  {label}: recomputed {got!r}, figure prints {want!r}")
    print(f"\nfigure values checked : {len(CHECKS)}")
    print(f"agreeing              : {len(CHECKS) - len(failed)}")
    print(f"disagreeing           : {len(failed)}")
    if failed:
        print("\nFIGURE VERIFICATION: FAIL")
        return 1
    print("\nFIGURE VERIFICATION: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
