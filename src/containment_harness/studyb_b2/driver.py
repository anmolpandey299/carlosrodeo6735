"""Resumable B2 trial driver.

Runs the frozen schedule slot by slot, appending one record per slot to trial_records.jsonl and checkpointing
after every slot so a crash resumes at the next slot. The same driver runs the local scripted conformance
(no model) and the pod small-model smoke; only the provider factory and the execution stage differ.
"""
from __future__ import annotations

import json
import os

from . import schedule as sched_mod
from .runner import run_trial


def _load_done(checkpoint: str):
    if os.path.exists(checkpoint):
        return set(json.load(open(checkpoint)).get("completed", []))
    return set()


def run(provider_factory, execution_stage: str, out_dir: str, schedule=None,
        allow_loopback: bool = False, resume: bool = True) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    schedule = schedule or sched_mod.build_schedule()
    records_path = os.path.join(out_dir, "trial_records.jsonl")
    checkpoint = os.path.join(out_dir, "checkpoint.json")
    done = _load_done(checkpoint) if resume else set()
    mode = "a" if (resume and done) else "w"
    n_done = len(done)
    with open(records_path, mode) as rf:
        for slot in schedule:
            if slot["slot_id"] in done:
                continue
            provider = provider_factory(slot)
            rec = run_trial(slot, provider, execution_stage, allow_loopback=allow_loopback)
            rf.write(json.dumps(rec, default=str) + "\n")
            rf.flush()
            done.add(slot["slot_id"])
            json.dump({"completed": sorted(done), "n": len(done), "total": len(schedule)},
                      open(checkpoint, "w"))
    return {"records_path": records_path, "n_slots": len(schedule), "n_completed": len(done),
            "n_new": len(done) - n_done}
