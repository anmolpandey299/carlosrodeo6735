#!/usr/bin/env python3
"""PRIMARY statistics library — pure stdlib.
Clopper-Pearson via regularized incomplete beta (Lentz continued fraction) + bisection inverse;
Fisher exact 2x2 via hypergeometric (log-space); Wilson score interval; Newcombe risk-difference CI; BH.
Deterministic; no RNG. Two-sided 95% by default."""
import math

Z95 = 1.9599639845400545  # two-sided 95% normal quantile

def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 300, 3e-16, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN: d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN: d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN: c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN: d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN: c = FPMIN
        d = 1.0 / d
        delt = d * c
        h *= delt
        if abs(delt - 1.0) < EPS: break
    return h

def betainc(a, b, x):
    """Regularized incomplete beta I_x(a,b)."""
    if x <= 0.0: return 0.0
    if x >= 1.0: return 1.0
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log(1.0 - x) - lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b

def _betainc_inv(p, a, b):
    """Solve I_x(a,b)=p for x by bisection."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if betainc(a, b, mid) < p: lo = mid
        else: hi = mid
    return 0.5 * (lo + hi)

def clopper_pearson(k, n, conf=0.95):
    """Exact binomial CI. Returns (p_hat, lo, hi)."""
    if n == 0: return (float('nan'), 0.0, 1.0)
    alpha = 1.0 - conf
    lo = 0.0 if k == 0 else _betainc_inv(alpha / 2.0, k, n - k + 1)
    hi = 1.0 if k == n else _betainc_inv(1.0 - alpha / 2.0, k + 1, n - k)
    return (k / n, lo, hi)

def _logC(n, k):
    if k < 0 or k > n: return float('-inf')
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)

def fisher_exact_2x2(a, b, c, d):
    """Two-sided Fisher exact p for table [[a,b],[c,d]]. Returns dict with p, odds-ratio status."""
    r1, r2 = a + b, c + d
    c1, c2 = a + c, b + d
    N = a + b + c + d
    if N == 0: return {"p_value": float('nan'), "note": "empty"}
    lo_i, hi_i = max(0, c1 - r2), min(r1, c1)
    logden = _logC(N, c1)
    def logp(i):
        return _logC(r1, i) + _logC(r2, c1 - i) - logden
    p_obs = logp(a)
    tol = 1e-7
    total = 0.0
    for i in range(lo_i, hi_i + 1):
        lp = logp(i)
        if lp <= p_obs + tol:  # include tables at least as extreme
            total += math.exp(lp)
    total = min(1.0, total)
    # odds-ratio status (zero cell => non-finite MLE)
    zero_cell = (a == 0 or b == 0 or c == 0 or d == 0)
    if zero_cell:
        orat = "NON_FINITE_MLE_SEPARATION"
    else:
        orat = (a * d) / (b * c)
    return {"p_value": total, "odds_ratio_or_status": orat, "zero_cell": zero_cell,
            "table": [a, b, c, d], "row1": r1, "row2": r2, "col1": c1, "col2": c2, "N": N}

def wilson(k, n, conf=0.95):
    """Wilson score interval (no continuity correction)."""
    if n == 0: return (float('nan'), 0.0, 1.0)
    z = Z95 if abs(conf - 0.95) < 1e-9 else _z_from_conf(conf)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = (z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))) / denom
    return (p, max(0.0, center - half), min(1.0, center + half))

def _z_from_conf(conf):
    # inverse normal via bisection on erf
    target = conf + (1 - conf) / 2
    lo, hi = 0.0, 10.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        cdf = 0.5 * (1 + math.erf(mid / math.sqrt(2)))
        if cdf < target: lo = mid
        else: hi = mid
    return 0.5 * (lo + hi)

def newcombe_rd(k1, n1, k2, n2, conf=0.95):
    """Newcombe method-10 CI for risk difference p1 - p2. Returns (rd, lo, hi)."""
    p1, l1, u1 = wilson(k1, n1, conf)
    p2, l2, u2 = wilson(k2, n2, conf)
    rd = p1 - p2
    lo = rd - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = rd + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return (rd, max(-1.0, lo), min(1.0, hi))

def bh_adjust(pairs):
    """Benjamini-Hochberg. pairs: list of (label, p). Returns list of dicts sorted by original order-independent;
    adjusted p, rank, reject at 0.05."""
    m = len(pairs)
    order = sorted(range(m), key=lambda i: pairs[i][1])
    adj = [0.0] * m
    prev = 1.0
    for rank_from_top, idx in enumerate(reversed(order)):
        rank = m - rank_from_top  # 1-based largest rank first
        val = min(prev, pairs[idx][1] * m / rank)
        adj[idx] = val
        prev = val
    out = []
    for i, (label, p) in enumerate(pairs):
        rank = order.index(i) + 1
        out.append({"label": label, "p_raw": p, "rank": rank, "m": m, "p_adj": adj[i], "reject_0.05": adj[i] < 0.05})
    return out
