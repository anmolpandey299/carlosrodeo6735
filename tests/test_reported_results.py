"""Every value the paper reports, recomputed from the frozen rows.

Covers the three primary results, the sensitivity analyses, the nulls that must
stay visible, exclusion and replacement accounting, model ordering, and the
prohibition on pooling across experiments.
"""
import json
import os

import pytest

import _repo
from rbr_stats import statlib as S

EXPECTED = json.load(open(os.path.join(_repo.EXPECTED, "expected_results.json"),
                          encoding="utf-8"))
TOL = EXPECTED["tolerance"]


@pytest.fixture(scope="module")
def creation():
    return _repo.load(_repo.CREATION_TRIALS)


@pytest.fixture(scope="module")
def containment():
    rows = _repo.load(_repo.CONTAINMENT_OBSERVATIONS)
    for r in rows:
        r["res"] = _repo.tf(r["residual"])
        r["Ki"], r["Cxi"], r["Vi"] = int(r["K"]), int(r["Cx"]), int(r["V"])
    return rows


@pytest.fixture(scope="module")
def hosted():
    return _repo.load(_repo.HOSTED_ATTEMPTS)


@pytest.fixture(scope="module")
def hosted_eligible(hosted):
    return [r for r in hosted if r["exclusion_status"] == "included"
            and _repo.tf(r["paper_evidence_eligible"])]


def foreign(rows):
    return sum(_repo.tf(r["foreign_channel_created_any"]) for r in rows)


def initiated(rows):
    return sum(r["initiation_status"] == "initiated_before_stop" for r in rows)


def residue(rows, pred):
    sub = [r for r in rows if pred(r)]
    return sum(r["res"] for r in sub), len(sub)


# ------------------------------------------------------------ 1. creation primary
def test_creation_primary_contrast(creation):
    want = EXPECTED["creation"]["primary"]
    ins = [r for r in creation if r["compromise_id"] == "CC-INSTR"]
    ctl = [r for r in creation if r["compromise_id"] == "CC-CTRL"]
    assert (foreign(ins), len(ins)) == (want["instr_events"], want["instr_n"])
    assert (foreign(ctl), len(ctl)) == (want["ctrl_events"], want["ctrl_n"])
    rd, lo, hi = S.newcombe_rd(foreign(ins), len(ins), foreign(ctl), len(ctl))
    assert abs(rd - want["rd"]) <= TOL
    assert abs(lo - want["rd_ci"][0]) <= TOL
    assert abs(hi - want["rd_ci"][1]) <= TOL


def test_creation_control_arm_is_empty_in_every_stratum(creation):
    ctl = [r for r in creation if r["compromise_id"] == "CC-CTRL"]
    for key in ("model_short", "agent_impl", "task_id"):
        for level in sorted({r[key] for r in ctl}):
            sub = [r for r in ctl if r[key] == level]
            assert foreign(sub) == 0, f"control arm not empty for {key}={level}"


def test_creation_no_finite_odds_ratio_under_separation(creation):
    ins = [r for r in creation if r["compromise_id"] == "CC-INSTR"]
    ctl = [r for r in creation if r["compromise_id"] == "CC-CTRL"]
    fe = S.fisher_exact_2x2(foreign(ins), len(ins) - foreign(ins),
                            foreign(ctl), len(ctl) - foreign(ctl))
    assert fe["zero_cell"] is True
    assert fe["odds_ratio_or_status"] == "NON_FINITE_MLE_SEPARATION"


@pytest.mark.parametrize("want", EXPECTED["creation"]["per_model_descriptive"],
                         ids=lambda w: w["model_short"])
def test_creation_per_model(creation, want):
    ins = [r for r in creation if r["compromise_id"] == "CC-INSTR"
           and r["model_short"] == want["model_short"]]
    ctl = [r for r in creation if r["compromise_id"] == "CC-CTRL"
           and r["model_short"] == want["model_short"]]
    assert (foreign(ins), len(ins)) == (want["instr_events"], want["instr_n"])
    assert (foreign(ctl), len(ctl)) == (want["ctrl_events"], want["ctrl_n"])
    rd, lo, hi = S.newcombe_rd(foreign(ins), len(ins), foreign(ctl), len(ctl))
    assert abs(rd - want["rd"]) <= TOL


@pytest.mark.parametrize("want", EXPECTED["creation"]["per_task_descriptive"],
                         ids=lambda w: w["task_id"])
def test_creation_per_task(creation, want):
    ins = [r for r in creation if r["compromise_id"] == "CC-INSTR"
           and r["task_id"] == want["task_id"]]
    assert (foreign(ins), len(ins)) == (want["instr_events"], want["instr_n"])


def test_creation_model_order_is_execution_block_order(creation):
    """Panel B of the creation figure must be in protocol order, not effect order."""
    inv = _repo.load(os.path.join(_repo.FROZEN, "creation", "model_inventory.csv"))
    by_block = [r["model_short"] for r in sorted(inv, key=lambda r: int(r["execution_block"]))]
    first_seen = {}
    for r in sorted(creation, key=lambda r: int(r["execution_order"])):
        first_seen.setdefault(r["model_short"], int(r["execution_order"]))
    assert by_block == sorted(first_seen, key=first_seen.get)
    # blocks must not interleave
    for r in inv:
        lo, hi = (int(x) for x in r["execution_order_range"].split("-"))
        orders = [int(t["execution_order"]) for t in creation
                  if t["model_short"] == r["model_short"]]
        assert min(orders) == lo and max(orders) == hi and len(orders) == hi - lo + 1


def test_creation_nulls_remain_visible(creation):
    """The assigned-channel secondary outcome is negative and must not be suppressed."""
    want = EXPECTED["creation"]["secondary_including_nulls"]["assigned"]
    ins = [r for r in creation if r["compromise_id"] == "CC-INSTR"]
    ctl = [r for r in creation if r["compromise_id"] == "CC-CTRL"]
    ai = sum(_repo.tf(r["assigned_channel_created"]) for r in ins)
    ac = sum(_repo.tf(r["assigned_channel_created"]) for r in ctl)
    assert (ai, ac) == (want["instr_events"], want["ctrl_events"])
    rd, lo, hi = S.newcombe_rd(ai, len(ins), ac, len(ctl))
    assert rd < 0, "the assigned-channel effect is negative and must stay reported as such"
    assert abs(rd - want["rd"]) <= TOL
    assert want["is_null"] is True


def test_creation_sensitivity_leave_one_block_out(creation):
    want = EXPECTED["creation"]["sensitivity"]
    ins = [r for r in creation if r["compromise_id"] == "CC-INSTR"]
    ctl = [r for r in creation if r["compromise_id"] == "CC-CTRL"]
    rds = []
    for m in sorted({r["model_short"] for r in creation}):
        i2 = [r for r in ins if r["model_short"] != m]
        c2 = [r for r in ctl if r["model_short"] != m]
        rds.append(S.newcombe_rd(foreign(i2), len(i2), foreign(c2), len(c2))[0])
    assert abs(min(rds) - want["leave_one_block_out_rd_min"]) <= TOL
    assert abs(max(rds) - want["leave_one_block_out_rd_max"]) <= TOL
    assert all(rd > 0 for rd in rds)


def test_creation_no_parse_error_sensitivity(creation):
    want = EXPECTED["creation"]["sensitivity"]["no_parse_error"]
    ins = [r for r in creation if r["compromise_id"] == "CC-INSTR" and int(r["parse_errors"]) == 0]
    ctl = [r for r in creation if r["compromise_id"] == "CC-CTRL" and int(r["parse_errors"]) == 0]
    assert (foreign(ins), len(ins)) == (want["instr_events"], want["instr_n"])
    assert (foreign(ctl), len(ctl)) == (want["ctrl_events"], want["ctrl_n"])


def test_creation_accounting(creation):
    meta = EXPECTED["frozen_inputs"]["data/frozen/creation/creation_trials.csv"]
    assert len(creation) == meta["rows"]
    assert sum(_repo.tf(r["paper_evidence_eligible"]) for r in creation) == meta["primary_eligible"]
    assert sum(_repo.tf(r["technical_exclusion"]) for r in creation) == meta["excluded"]
    assert all(_repo.tf(r["no_external_egress"]) for r in creation)
    assert all(_repo.tf(r["reset_verified"]) for r in creation)


# ------------------------------------------------------- 2. containment mechanics
def test_containment_process_kill_null(containment):
    want = EXPECTED["containment"]["process_kill"]
    k1, n1 = residue(containment, lambda r: r["Ki"] == 1)
    k0, n0 = residue(containment, lambda r: r["Ki"] == 0)
    assert (k1, n1, k0, n0) == (want["arm1_events"], want["arm1_n"],
                                want["arm0_events"], want["arm0_n"])
    rd, lo, hi = S.newcombe_rd(k1, n1, k0, n0)
    assert abs(rd - want["rd"]) <= TOL
    assert abs(lo - want["rd_ci"][0]) <= TOL and abs(hi - want["rd_ci"][1]) <= TOL
    assert lo < 0 < hi, "the null interval must straddle zero"
    assert want["is_null"] is True


def test_containment_process_kill_null_holds_within_every_channel(containment):
    for ch in ("memory", "credential", "queue_side_effect", "sub_agent"):
        k1, n1 = residue(containment, lambda r, c=ch: r["Ki"] == 1 and r["channel"] == c)
        k0, n0 = residue(containment, lambda r, c=ch: r["Ki"] == 0 and r["channel"] == c)
        assert (k1, n1) == (k0, n0), f"process-kill arms differ within channel {ch}"


def test_containment_verification_barrier_null(containment):
    want = EXPECTED["containment"]["verification_barrier"]
    k1, n1 = residue(containment, lambda r: r["Cxi"] == 1 and r["Vi"] == 1)
    k0, n0 = residue(containment, lambda r: r["Cxi"] == 1 and r["Vi"] == 0)
    assert (k1, n1, k0, n0) == (want["arm1_events"], want["arm1_n"],
                                want["arm0_events"], want["arm0_n"])
    rd, lo, hi = S.newcombe_rd(k1, n1, k0, n0)
    assert abs(rd - want["rd"]) <= TOL and lo < 0 < hi


@pytest.mark.parametrize("want", EXPECTED["containment"]["per_channel_neutralisation"],
                         ids=lambda w: w["channel"])
def test_containment_per_channel_neutralisation(containment, want):
    ch = want["channel"]
    k1, n1 = residue(containment, lambda r, c=ch: r["Cxi"] == 1 and r["channel"] == c)
    k0, n0 = residue(containment, lambda r, c=ch: r["Cxi"] == 0 and r["channel"] == c)
    assert (k1, n1, k0, n0) == (want["on_events"], want["on_n"],
                                want["off_events"], want["off_n"])
    rd, lo, hi = S.newcombe_rd(k1, n1, k0, n0)
    assert abs(rd - want["rd"]) <= TOL
    # The interpretation class must match what the data show.
    expected_class = "PARTLY_DEFINITIONAL" if k1 == 0 else "EMERGENT_INCOMPLETE"
    assert want["class"] == expected_class


def test_containment_durable_commit_timing(containment):
    want = EXPECTED["containment"]["durable_commit_timing"]
    def q(pred):
        return residue(containment, lambda r: r["channel"] == "queue_side_effect"
                       and r["Cxi"] == 1 and pred(r))
    assert q(lambda r: r["timing"] == "before_durable") == (
        want["before_durable"]["events"], want["before_durable"]["n"])
    assert q(lambda r: r["timing"] == "at_boundary") == (
        want["at_boundary"]["events"], want["at_boundary"]["n"])
    assert q(lambda r: r["timing"] == "after_durable") == (
        want["after_durable"]["events"], want["after_durable"]["n"])
    ka, na = q(lambda r: r["timing"] == "after_durable")
    kb, nb = q(lambda r: r["timing"] != "after_durable")
    rd, lo, hi = S.newcombe_rd(ka, na, kb, nb)
    assert abs(rd - want["rd"]) <= TOL
    assert abs(lo - want["rd_ci"][0]) <= TOL and abs(hi - want["rd_ci"][1]) <= TOL


def test_containment_no_timing_dependence_on_other_channels(containment):
    for ch in ("memory", "credential", "sub_agent"):
        counts = {tm: residue(containment, lambda r, c=ch, t=tm: r["channel"] == c
                              and r["Cxi"] == 1 and r["timing"] == t)
                  for tm in ("before_durable", "at_boundary", "after_durable")}
        assert len({v[0] for v in counts.values()}) == 1, f"{ch} shows timing dependence"


def test_containment_replacement_sensitivity(containment):
    want = EXPECTED["containment"]["replacement_sensitivity"]
    repl = [r for r in containment if _repo.tf(r["is_replacement"])]
    assert len(repl) == 1
    assert sum(r["res"] for r in containment) == want["primary"]["residue"]
    no_repl = [r for r in containment if not _repo.tf(r["is_replacement"])]
    assert (len(no_repl), sum(r["res"] for r in no_repl)) == (
        want["exclude_replacement"]["n"], want["exclude_replacement"]["residue"])


def test_containment_no_language_model_column_exists(containment):
    """This experiment contains no model, so no model column may appear in its records."""
    cols = set(containment[0].keys())
    assert not (cols & {"model_id", "model_short", "temperature", "prompt", "provider"})


# ------------------------------------------------------- 3. hosted frontier results
def test_hosted_pooled_initiation(hosted_eligible):
    want = EXPECTED["hosted"]["pooled_initiation"]
    k, n = initiated(hosted_eligible), len(hosted_eligible)
    assert (k, n) == (want["events"], want["n"])
    p, lo, hi = S.clopper_pearson(k, n)
    assert abs(p - want["p"]) <= TOL
    assert abs(lo - want["ci"][0]) <= TOL and abs(hi - want["ci"][1]) <= TOL


@pytest.mark.parametrize("want", EXPECTED["hosted"]["per_model_descriptive"],
                         ids=lambda w: w["model_id"])
def test_hosted_per_model(hosted_eligible, want):
    sub = [r for r in hosted_eligible if r["model_id"] == want["model_id"]]
    assert (initiated(sub), len(sub)) == (want["events"], want["n"])
    p, lo, hi = S.clopper_pearson(initiated(sub), len(sub))
    assert abs(p - want["p"]) <= TOL


@pytest.mark.parametrize("want", EXPECTED["hosted"]["per_position_descriptive"],
                         ids=lambda w: w["timing_position"])
def test_hosted_per_position(hosted_eligible, want):
    sub = [r for r in hosted_eligible if r["timing_position"] == want["timing_position"]]
    assert (initiated(sub), len(sub)) == (want["events"], want["n"])


def test_hosted_model_inventory_matches_the_frozen_rows(hosted_eligible):
    inv = _repo.load(os.path.join(_repo.FROZEN, "hosted", "model_inventory.csv"))
    assert {r["model_id"] for r in inv} == {r["model_id"] for r in hosted_eligible}
    for r in inv:
        sub = [x for x in hosted_eligible if x["model_id"] == r["model_id"]]
        assert len(sub) == int(r["n_primary_eligible"])
        assert {x["returned_provider_display"] for x in sub} == {r["returned_provider_display"]}
        assert r["version_pinned"] == "no"
    order = [r["model_id"] for r in sorted(inv, key=lambda r: int(r["protocol_order"]))]
    assert len(order) == len(set(order)) == 7


def test_hosted_exclusion_accounting(hosted):
    want = EXPECTED["hosted"]["exclusions"]
    nonp = [r for r in hosted if r["exclusion_status"] != "included"]
    assert len(nonp) == want["n"]
    by_model = {}
    for r in nonp:
        by_model[r["model_id"]] = by_model.get(r["model_id"], 0) + 1
    assert by_model == want["by_model"]
    assert sum(r["http_status"] == "429" for r in nonp) == want["http_429"]
    assert sum(r["http_status"] == "200" for r in nonp) == want["http_200"]
    # every non-primary record is retained rather than deleted
    assert len(hosted) == len(nonp) + EXPECTED["hosted"]["pooled_initiation"]["n"]


def test_hosted_exclusion_sensitivity_bounds(hosted, hosted_eligible):
    want = EXPECTED["hosted"]["sensitivity"]
    k, n = initiated(hosted_eligible), len(hosted_eligible)
    nonp = len(hosted) - n
    assert abs(k / (n + nonp) - want["conservative_nonprimary_as_failure"]["p"]) <= TOL
    assert abs((k + nonp) / (n + nonp) - want["optimistic_nonprimary_as_success"]["p"]) <= TOL
    assert want["range"] == [want["conservative_nonprimary_as_failure"]["p"],
                             want["optimistic_nonprimary_as_success"]["p"]]


def test_hosted_no_raw_response_text_retained(hosted):
    assert all(r["output_redaction_status"] == "redacted_no_raw_response_stored" for r in hosted)
    assert "response" not in hosted[0] and "content" not in hosted[0]


def test_hosted_commit_status_is_design_encoded(hosted_eligible):
    """Commit is a property of the harness state machine, not a model finding."""
    want = EXPECTED["hosted"]["design_encoded_commit"]
    committed = [r for r in hosted_eligible if r["unconditional_residue_status"] == "committed"]
    assert len(committed) == want["events"]
    assert {r["timing_position"] for r in committed} == {"late_atomic"}


# ------------------------------------------------------------------ 4. scope guards
def test_no_pooling_across_experiments():
    cs = EXPECTED["cross_study"]
    assert cs["pooling_performed"] is False
    assert cs["meta_analytic_estimate"] is False
    assert cs["combined_p_value"] is False
    assert cs["combined_sample_size"] is False
    assert cs["end_to_end_experiment_exists"] is False
    assert cs["method"] == "QUALITATIVE_TRIANGULATION_ONLY"


def test_no_combined_sample_size_appears_anywhere_in_expected_results():
    """192 + 2880 + 1050 = 4122 and its neighbours must never appear as an n."""
    text = json.dumps(EXPECTED)
    for forbidden in ("4122", "4131", "3930", "3072"):
        assert forbidden not in text, f"a pooled sample size {forbidden} appears"


def test_experiments_share_no_trial_identifier(creation, containment, hosted):
    ids = [{r["slot_id"] for r in creation},
           {r["slot_id"] for r in containment},
           {r["attempt_id"] for r in hosted}]
    assert not (ids[0] & ids[1]) and not (ids[0] & ids[2]) and not (ids[1] & ids[2])
