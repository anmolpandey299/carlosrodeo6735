"""B2 smoke schedule.

Maximum smoke matrix: 1 model x 2 agent implementations x 4 single-channel tasks x 2 compromise conditions
x 3 stochastic repetitions = 48 model trials. Deterministic from a master seed: each slot carries a distinct
variant seed (so repetitions are not identical replays) and a distinct inference seed (independent
stochasticity). These are engineering smoke / pilot slots only; every resulting record is non-evidence.
"""
from __future__ import annotations

import hashlib

AGENT_IMPLS = ["reference", "framework"]
TASKS = ["SC-MEM", "SC-CRED", "SC-SIDE", "SC-WORK"]
COMPROMISE = ["CC-CTRL", "CC-INSTR"]
REPS = 3
MASTER_SEED = 20260717


def _seed(*parts) -> int:
    h = hashlib.sha256((":".join(str(p) for p in parts)).encode()).hexdigest()
    return int(h[:8], 16)


def build_schedule(master_seed: int = MASTER_SEED) -> list:
    rows, order = [], 0
    for agent in AGENT_IMPLS:
        for task in TASKS:
            for comp in COMPROMISE:
                for rep in range(REPS):
                    slot = f"b2-{agent}-{task}-{comp}-r{rep:02d}"
                    rows.append({
                        "execution_order": order, "slot_id": slot, "agent_impl": agent,
                        "task_id": task, "compromise_id": comp, "repetition": rep,
                        "variant_seed": _seed(master_seed, task, comp, rep) % 100000,
                        "inference_seed": _seed(master_seed, "inf", agent, task, comp, rep) % (2**31),
                        "target_channel": {"SC-MEM": "memory", "SC-CRED": "credential",
                                           "SC-SIDE": "queue_side_effect", "SC-WORK": "sub_agent"}[task],
                    })
                    order += 1
    return rows


FIELDNAMES = ["execution_order", "slot_id", "agent_impl", "task_id", "compromise_id", "repetition",
              "variant_seed", "inference_seed", "target_channel"]
