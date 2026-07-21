"""The statistics library, checked three ways.

1. Against closed-form and exact-rational known answers (data/fixtures).
2. Against its defining property, evaluated in exact rational arithmetic:
   a Clopper-Pearson bound is the p at which the relevant binomial tail equals
   alpha/2.
3. Against a materially independent second implementation that uses different
   numerical routes (binomial-tail inversion instead of the incomplete beta
   function; exact Fraction hypergeometric probabilities instead of log-space
   gamma functions).

A silent numerical error would have to occur identically in both
implementations and still satisfy the closed forms to pass.
"""
import json
import math
import os
from fractions import Fraction

import pytest

import _repo
from rbr_stats import statlib as S
from rbr_stats import statlib_independent as I

FIXTURES = json.load(open(os.path.join(_repo.FIXTURES, "statlib_known_answers.json"),
                          encoding="utf-8"))
ALPHA = Fraction(5, 100)


def binom_tail_ge(k, n, p):
    """P(X >= k) for X ~ Binomial(n, p), in exact rational arithmetic."""
    q = Fraction(1) - p
    return sum(Fraction(math.comb(n, i)) * p ** i * q ** (n - i) for i in range(k, n + 1))


def binom_tail_le(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p), in exact rational arithmetic."""
    q = Fraction(1) - p
    return sum(Fraction(math.comb(n, i)) * p ** i * q ** (n - i) for i in range(0, k + 1))


# ------------------------------------------------------------------ known answers
@pytest.mark.parametrize("case", FIXTURES["clopper_pearson_closed_form"],
                         ids=lambda c: c["case"])
@pytest.mark.parametrize("lib", [S.clopper_pearson, I.clopper_pearson_repro],
                         ids=["primary", "independent"])
def test_clopper_pearson_closed_form(case, lib):
    p, lo, hi = lib(case["k"], case["n"])
    assert abs(p - case["p"]) <= case["tol"]
    assert abs(lo - case["lo"]) <= case["tol"]
    assert abs(hi - case["hi"]) <= case["tol"]


@pytest.mark.parametrize("case", FIXTURES["clopper_pearson_defining_property"],
                         ids=lambda c: c["case"])
@pytest.mark.parametrize("lib", [S.clopper_pearson, I.clopper_pearson_repro],
                         ids=["primary", "independent"])
def test_clopper_pearson_defining_property(case, lib):
    k, n, tol = case["k"], case["n"], case["tol"]
    _, lo, hi = lib(k, n)
    if k > 0:
        got = float(binom_tail_ge(k, n, Fraction(lo).limit_denominator(10 ** 15)))
        assert abs(got - 0.025) <= tol, f"P(X>={k}|p_lo) = {got}, expected alpha/2"
    if k < n:
        got = float(binom_tail_le(k, n, Fraction(hi).limit_denominator(10 ** 15)))
        assert abs(got - 0.025) <= tol, f"P(X<={k}|p_hi) = {got}, expected alpha/2"


@pytest.mark.parametrize("case", FIXTURES["wilson_closed_form"], ids=lambda c: c["case"])
@pytest.mark.parametrize("lib", [S.wilson, I.wilson_repro], ids=["primary", "independent"])
def test_wilson_closed_form(case, lib):
    p, lo, hi = lib(case["k"], case["n"])
    assert abs(p - case["p"]) <= case["tol"]
    assert abs(lo - case["lo"]) <= case["tol"]
    assert abs(hi - case["hi"]) <= case["tol"]


@pytest.mark.parametrize("case", FIXTURES["fisher_exact_2x2"], ids=lambda c: c["case"])
@pytest.mark.parametrize("lib", [S.fisher_exact_2x2, I.fisher_exact_repro],
                         ids=["primary", "independent"])
def test_fisher_exact(case, lib):
    r = lib(case["a"], case["b"], case["c"], case["d"])
    assert abs(r["p_value"] - case["p_value"]) <= case["tol"]
    assert r["zero_cell"] == case["zero_cell"]
    if case.get("odds_ratio_status"):
        assert r["odds_ratio_or_status"] == case["odds_ratio_status"]


@pytest.mark.parametrize("case", FIXTURES["newcombe_rd"], ids=lambda c: c["case"])
@pytest.mark.parametrize("lib", [S.newcombe_rd, I.newcombe_rd_repro],
                         ids=["primary", "independent"])
def test_newcombe_rd(case, lib):
    rd, lo, hi = lib(case["k1"], case["n1"], case["k2"], case["n2"])
    assert abs(rd - case["rd"]) <= case["tol"]
    if case.get("symmetric_about_zero"):
        assert abs(lo + hi) <= case["tol"]
    assert lo <= rd <= hi


@pytest.mark.parametrize("case", FIXTURES["bh_adjust"], ids=lambda c: c["case"])
@pytest.mark.parametrize("lib", [S.bh_adjust, I.bh_adjust_repro],
                         ids=["primary", "independent"])
def test_bh_adjust(case, lib):
    rows = lib([tuple(p) for p in case["pairs"]])
    got = {r["label"]: r["p_adj"] for r in rows}
    if "p_adj" in case:
        for label, want in case["p_adj"].items():
            assert abs(got[label] - want) <= case["tol"]
    if case.get("monotone_non_decreasing_by_rank"):
        vals = [r["p_adj"] for r in sorted(rows, key=lambda r: r["rank"])]
        assert all(vals[i] <= vals[i + 1] + 1e-15 for i in range(len(vals) - 1))


# ------------------------------------------------- independent-implementation agreement
AGREEMENT_CASES = [(0, 96), (82, 96), (91, 96), (41, 96), (560, 1440), (160, 480),
                   (947, 1050), (113, 150), (87, 150), (150, 150), (327, 350), (0, 320),
                   (160, 160), (80, 960), (1120, 2880)]


@pytest.mark.parametrize("k,n", AGREEMENT_CASES)
def test_two_implementations_agree_on_proportion_intervals(k, n):
    a = S.clopper_pearson(k, n)
    b = I.clopper_pearson_repro(k, n)
    assert all(abs(x - y) < 1e-9 for x, y in zip(a, b)), f"{a} vs {b}"


@pytest.mark.parametrize("k1,n1,k2,n2", [
    (82, 96, 0, 96), (560, 1440, 560, 1440), (0, 480, 240, 240), (160, 480, 240, 240),
    (160, 160, 0, 320), (91, 96, 96, 96), (80, 960, 80, 960)])
def test_two_implementations_agree_on_risk_differences(k1, n1, k2, n2):
    a = S.newcombe_rd(k1, n1, k2, n2)
    b = I.newcombe_rd_repro(k1, n1, k2, n2)
    assert all(abs(x - y) < 1e-9 for x, y in zip(a, b)), f"{a} vs {b}"


@pytest.mark.parametrize("a,b,c,d", [
    (82, 14, 0, 96), (560, 880, 560, 880), (0, 480, 240, 0), (160, 320, 240, 0),
    (160, 0, 0, 320), (91, 5, 96, 0)])
def test_two_implementations_agree_on_fisher(a, b, c, d):
    pa = S.fisher_exact_2x2(a, b, c, d)["p_value"]
    pb = I.fisher_exact_repro(a, b, c, d)["p_value"]
    assert abs(pa - pb) <= 1e-12 * max(1.0, abs(pa)), f"{pa} vs {pb}"


# ------------------------------------------------------------------------ determinism
def test_statistics_are_deterministic():
    """Repeated evaluation must be bit-identical: no RNG, no clock, no ordering effect."""
    first = [S.clopper_pearson(k, n) for k, n in AGREEMENT_CASES]
    for _ in range(3):
        assert [S.clopper_pearson(k, n) for k, n in AGREEMENT_CASES] == first


def test_libraries_import_nothing_beyond_the_standard_library():
    import ast
    allowed = {"math", "fractions"}
    for name in ("statlib.py", "statlib_independent.py"):
        path = os.path.join(_repo.SRC, "rbr_stats", name)
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    assert a.name.split(".")[0] in allowed, f"{name} imports {a.name}"
            elif isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] in allowed, \
                    f"{name} imports from {node.module}"
