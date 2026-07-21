#!/usr/bin/env python3
"""REPRODUCTION statistics library — pure stdlib, MATERIALLY INDEPENDENT of the primary path.
Clopper-Pearson via direct binomial-tail probability inversion (bisection over p) — NOT the beta function.
Fisher exact via EXACT rational (fractions.Fraction) hypergeometric probabilities — NOT log-space lgamma.
Wilson / Newcombe RD / BH independently coded. Deterministic."""
import math
from fractions import Fraction

ZR = 1.9599639845400545

def _binom_pmf(i, n, p):
    if p <= 0.0: return 1.0 if i == 0 else 0.0
    if p >= 1.0: return 1.0 if i == n else 0.0
    logc = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
    return math.exp(logc + i * math.log(p) + (n - i) * math.log(1.0 - p))

def _tail_ge(k, n, p):
    return sum(_binom_pmf(i, n, p) for i in range(k, n + 1))

def _tail_le(k, n, p):
    return sum(_binom_pmf(i, n, p) for i in range(0, k + 1))

def clopper_pearson_repro(k, n, conf=0.95):
    """CP via binomial-tail inversion: lower solves P(X>=k)=a/2; upper solves P(X<=k)=a/2."""
    if n == 0: return (float('nan'), 0.0, 1.0)
    a = 1.0 - conf
    if k == 0:
        lo = 0.0
    else:
        loP, hiP = 0.0, 1.0
        for _ in range(200):
            mid = 0.5 * (loP + hiP)
            if _tail_ge(k, n, mid) < a / 2.0: loP = mid
            else: hiP = mid
        lo = 0.5 * (loP + hiP)
    if k == n:
        hi = 1.0
    else:
        loP, hiP = 0.0, 1.0
        for _ in range(200):
            mid = 0.5 * (loP + hiP)
            if _tail_le(k, n, mid) > a / 2.0: loP = mid
            else: hiP = mid
        hi = 0.5 * (loP + hiP)
    return (k / n, lo, hi)

def fisher_exact_repro(a, b, c, d):
    """Two-sided Fisher exact via EXACT rational hypergeometric probabilities."""
    r1, r2 = a + b, c + d
    c1 = a + c
    N = a + b + c + d
    if N == 0: return {"p_value": float('nan')}
    def C(n, k):
        if k < 0 or k > n: return 0
        return math.comb(n, k)
    den = C(N, c1)
    def prob(i):
        return Fraction(C(r1, i) * C(r2, c1 - i), den)
    p_obs = prob(a)
    lo_i, hi_i = max(0, c1 - r2), min(r1, c1)
    total = Fraction(0)
    for i in range(lo_i, hi_i + 1):
        pi = prob(i)
        if pi <= p_obs: total += pi
    zero = (a == 0 or b == 0 or c == 0 or d == 0)
    return {"p_value": float(total), "zero_cell": zero,
            "odds_ratio_or_status": "NON_FINITE_MLE_SEPARATION" if zero else (a * d) / (b * c),
            "table": [a, b, c, d]}

def wilson_repro(k, n, conf=0.95):
    if n == 0: return (float('nan'), 0.0, 1.0)
    z = ZR
    ph = k / n
    a = 1.0 + z * z / n
    bcoef = -(2.0 * ph + z * z / n)
    ccoef = ph * ph
    disc = math.sqrt(max(0.0, bcoef * bcoef - 4 * a * ccoef))
    lo = (-bcoef - disc) / (2 * a)
    hi = (-bcoef + disc) / (2 * a)
    return (ph, max(0.0, lo), min(1.0, hi))

def newcombe_rd_repro(k1, n1, k2, n2, conf=0.95):
    p1, l1, u1 = wilson_repro(k1, n1, conf)
    p2, l2, u2 = wilson_repro(k2, n2, conf)
    rd = p1 - p2
    lo = rd - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = rd + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return (rd, max(-1.0, lo), min(1.0, hi))

def bh_adjust_repro(pairs):
    m = len(pairs)
    idx_sorted = sorted(range(m), key=lambda i: pairs[i][1])
    adj = {}
    running = 1.0
    for pos in range(m - 1, -1, -1):
        i = idx_sorted[pos]
        rank = pos + 1
        running = min(running, pairs[i][1] * m / rank)
        adj[i] = running
    return [{"label": pairs[i][0], "p_raw": pairs[i][1], "rank": idx_sorted.index(i) + 1,
             "m": m, "p_adj": adj[i], "reject_0.05": adj[i] < 0.05} for i in range(m)]
