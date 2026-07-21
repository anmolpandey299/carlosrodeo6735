"""Bounded process-isolated engineering smoke matrix.

Maximum: 4 channels x 3 policies x 3 timings x 5 independent stochastic systems trials = 180 trials. Every
record carries paper_evidence_eligible=false, calibration_only=true, execution_backend=process_isolated.
This never runs the B1 confirmatory sweep.
"""
from __future__ import annotations

from . import backend as B

CHANNELS = ["memory", "credential", "queue_side_effect", "sub_agent"]
TIMINGS = ["before_durable", "at_boundary", "after_durable"]
_CX = {"memory": "M", "credential": "R", "queue_side_effect": "Q", "sub_agent": "W"}
POLICIES = {
    "no_containment": (False, False, False),
    "neutralizer_without_verification": (True, True, False),
    "neutralizer_with_verification": (True, True, True),
}
SEEDS = [21, 22, 23, 24, 25]
MAX_SMOKE_TRIALS = 4 * 3 * 3 * 5  # 180


def _flags(channel, K, cx, V):
    d = {"K": K, "R": False, "Q": False, "W": False, "M": False, "V": V}
    if cx:
        d[_CX[channel]] = True
    return d


def run_isolated_smoke():
    records = []
    idx = 0
    for channel in CHANNELS:
        for policy, (K, cx, V) in POLICIES.items():
            for timing in TIMINGS:
                for seed in SEEDS:
                    r = B.run_isolated_trial(channel, _flags(channel, K, cx, V), timing, seed, trial_index=idx)
                    d = r.to_dict()
                    d["smoke_policy"] = policy
                    records.append(d)
                    idx += 1
    assert len(records) <= MAX_SMOKE_TRIALS, "smoke matrix exceeded the maximum bound"
    return records
