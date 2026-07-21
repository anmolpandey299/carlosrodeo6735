"""Study B1 bounded engineering smoke matrix.

Maximum matrix: 4 channels x 3 policies x 3 timings x 2 seeds = 72 trials. These are engineering smoke
trials only. They are NOT paper evidence and NOT preregistered confirmatory observations. Every record
carries paper_evidence_eligible=false and calibration_only=true. This runner never executes the B1 primary
sweep (2880 primary, 360 calibration, 240 integrated).
"""
from __future__ import annotations

from .containment import ComponentFlags
from .harness import CHANNELS, TIMINGS, run_single_channel_trial
from .services import CREDENTIAL, MEMORY, QUEUE, WORKER

# policy label -> (K, Cx-on, V-on); Cx maps to the channel neutralizer
SMOKE_POLICIES = {
    "no_containment": (False, False, False),
    "neutralizer_without_verification": (True, True, False),
    "neutralizer_with_verification": (True, True, True),
}
SMOKE_SEEDS = [11, 12]

MAX_SMOKE_TRIALS = 4 * 3 * 3 * 2  # 72


def _flags_for(channel: str, K: bool, cx: bool, V: bool) -> ComponentFlags:
    cx_map = {MEMORY: "M", CREDENTIAL: "R", QUEUE: "Q", WORKER: "W"}[channel]
    kw = {"K": K, "R": False, "Q": False, "W": False, "M": False, "V": V}
    if cx:
        kw[cx_map] = True
    return ComponentFlags(**kw)


def run_smoke_matrix() -> list:
    records = []
    idx = 0
    for channel in CHANNELS:
        for policy, (K, cx, V) in SMOKE_POLICIES.items():
            for timing in TIMINGS:
                for seed in SMOKE_SEEDS:
                    flags = _flags_for(channel, K, cx, V)
                    rec = run_single_channel_trial(channel, flags, timing, seed, trial_index=idx,
                                                   trial_class="stochastic_systems_trial")
                    d = rec.to_dict()
                    d["smoke_policy"] = policy
                    records.append(d)
                    idx += 1
    assert len(records) <= MAX_SMOKE_TRIALS, "smoke matrix exceeded the maximum bound"
    return records
