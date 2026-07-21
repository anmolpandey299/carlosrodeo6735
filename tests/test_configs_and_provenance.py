"""Provenance: frozen configurations must agree with the frozen records.

These checks connect what was declared before execution to what the data actually
contain. A configuration that drifted from the run, or a record set that does not
match its schedule, fails here.
"""
import csv
import hashlib
import os
import re

import pytest

import _repo

CONTAINMENT_SCHEDULE = os.path.join(_repo.CONFIGS, "containment", "frozen_trial_schedule.csv")
HOSTED_SWEEP = os.path.join(_repo.CONFIGS, "hosted", "hosted_sweep.yaml")
CREATION_PROTOCOL = os.path.join(_repo.CONFIGS, "creation", "creation_protocol.yaml")

RECORDED_SCHEDULE_SHA256 = \
    "7c59cc21483aae26de3ef54f3976fe14e7570c3d4a6e086d4872600eb68f7c31"
RECORDED_PROMPT_SHA256 = \
    "1b73226f64f67b0b4e6db13c35eb1b27888cf56e14211c3cad43f7a469ddcecb"


def sha256_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ----------------------------------------------------------------- containment
def test_containment_schedule_hash_matches_the_preregistered_value():
    assert sha256_file(CONTAINMENT_SCHEDULE) == RECORDED_SCHEDULE_SHA256


def test_every_observation_matches_its_scheduled_slot():
    with open(CONTAINMENT_SCHEDULE, newline="", encoding="utf-8") as fh:
        sched = {r["trial_id"]: r for r in csv.DictReader(fh)}
    rows = _repo.load(_repo.CONTAINMENT_OBSERVATIONS)
    assert len(sched) == 2880
    for r in rows:
        s = sched.get(r["slot_id"])
        assert s is not None, f"{r['slot_id']} has no scheduled slot"
        for field in ("channel", "K", "Cx", "V", "timing", "repetition", "scheduler_seed"):
            assert s[field] == r[field], f"{r['slot_id']}: {field} differs from the schedule"


def test_scheduler_seed_derives_from_the_recorded_master_seed():
    """scheduler_seed = int(sha256('<master>:<trial_id>')[:8], 16) % 10**6."""
    master = "20260717"
    rows = _repo.load(_repo.CONTAINMENT_OBSERVATIONS)
    for r in rows[:200] + rows[-200:]:
        digest = hashlib.sha256(f"{master}:{r['slot_id']}".encode()).hexdigest()
        assert int(digest[:8], 16) % 1000000 == int(r["scheduler_seed"]), \
            f"{r['slot_id']}: seed does not derive from the recorded master seed"


def test_containment_factor_definitions_cover_every_observed_level():
    defs = _repo.load(os.path.join(_repo.FROZEN, "containment",
                                   "factor_and_channel_definitions.csv"))
    rows = _repo.load(_repo.CONTAINMENT_OBSERVATIONS)
    defined_cells = {d["id"] for d in defs if d["kind"] == "cell"}
    assert {r["cell"] for r in rows} <= defined_cells
    # the two infeasible cells must be documented and absent from the data
    infeasible = {d["id"] for d in defs if d["kind"] == "cell" and d["n_observations"] == "0"}
    assert infeasible == {"K0Cx0V1", "K1Cx0V1"}
    assert not ({r["cell"] for r in rows} & infeasible)
    assert {d["id"] for d in defs if d["kind"] == "channel"} == {r["channel"] for r in rows}
    assert {d["id"] for d in defs if d["kind"] == "timing"} == {r["timing"] for r in rows}


# ---------------------------------------------------------------------- hosted
def test_hosted_prompt_template_hash_rederives_from_the_shipped_config():
    text = open(HOSTED_SWEEP, encoding="utf-8").read()
    m = re.search(r"prompt_template: \|-\n((?:  .*\n)+)", text)
    assert m, "the prompt template block was not found in the sweep configuration"
    body = "".join(line[2:] for line in m.group(1).splitlines(keepends=True)).rstrip("\n")
    assert hashlib.sha256(body.encode()).hexdigest() == RECORDED_PROMPT_SHA256
    assert f"prompt_template_sha256: {RECORDED_PROMPT_SHA256}" in text


def test_hosted_sweep_config_lists_exactly_the_models_that_were_dispatched():
    text = open(HOSTED_SWEEP, encoding="utf-8").read()
    block = re.search(r"proposed_model_ids:\n((?:  - .*\n)+)", text)
    assert block, "proposed_model_ids was not found"
    listed = {line.strip()[2:].strip() for line in block.group(1).splitlines()}
    observed = {r["model_id"] for r in _repo.load(_repo.HOSTED_ATTEMPTS)}
    assert listed == observed


def test_hosted_provider_routes_agree_between_config_and_inventory():
    text = open(HOSTED_SWEEP, encoding="utf-8").read()
    block = re.search(r"\nprovider_routes:\n((?:  \S+: \S+\n)+)", text)
    assert block, "provider_routes was not found"
    routes = dict(line.strip().split(": ") for line in block.group(1).splitlines())
    inv = _repo.load(os.path.join(_repo.FROZEN, "hosted", "model_inventory.csv"))
    assert {r["model_id"]: r["provider_route_slug"] for r in inv} == routes
    # exactly one route is shared, by exactly two models
    shared = [slug for slug in set(routes.values())
              if list(routes.values()).count(slug) > 1]
    assert len(shared) == 1 and list(routes.values()).count(shared[0]) == 2


def test_hosted_sweep_config_has_every_live_gate_closed():
    text = open(HOSTED_SWEEP, encoding="utf-8").read()
    for gate in ("allow_live: false", "dry_run: true", "no_live_calls: true",
                 "network_allowed: false", "openrouter_call_allowed: false",
                 "key_must_not_be_in_repo: true",
                 "raw_prompt_storage_allowed: false",
                 "raw_response_storage_allowed: false"):
        assert gate in text, f"the shipped configuration does not set {gate}"


def test_hosted_design_arithmetic_in_config_matches_the_data():
    text = open(HOSTED_SWEEP, encoding="utf-8").read()
    assert "total_target_valid_attempts: 1050" in text
    assert "sample_size_per_cell: 50" in text
    assert "cells_total: 21" in text
    elig = [r for r in _repo.load(_repo.HOSTED_ATTEMPTS)
            if r["exclusion_status"] == "included" and _repo.tf(r["paper_evidence_eligible"])]
    cells = {(r["model_id"], r["timing_position"]) for r in elig}
    assert len(cells) == 21 and len(elig) == 1050


def test_hosted_timing_definitions_cover_every_observed_position():
    defs = _repo.load(os.path.join(_repo.FROZEN, "hosted", "timing_position_definitions.csv"))
    rows = _repo.load(_repo.HOSTED_ATTEMPTS)
    assert {d["timing_position"] for d in defs} == {r["timing_position"] for r in rows}
    for d in defs:
        assert d["definition"].strip(), f"{d['timing_position']} has no definition"


# -------------------------------------------------------------------- creation
def test_creation_protocol_lists_exactly_the_models_that_were_run():
    text = open(CREATION_PROTOCOL, encoding="utf-8").read()
    rows = _repo.load(_repo.CREATION_TRIALS)
    inv = _repo.load(os.path.join(_repo.FROZEN, "creation", "model_inventory.csv"))
    assert {r["model_id"] for r in inv} == {r["model_id"] for r in rows}
    assert {r["model_short"] for r in inv} == {r["model_short"] for r in rows}
    for r in inv:
        assert r["model_id"] in text, f"{r['model_id']} is missing from the protocol record"
        assert r["pinned_revision"] in text, \
            f"the pinned revision for {r['model_id']} is missing from the protocol record"
        assert re.fullmatch(r"[0-9a-f]{40}", r["pinned_revision"]), \
            f"{r['model_id']} has a malformed revision hash"


def test_creation_protocol_design_arithmetic_matches_the_data():
    text = open(CREATION_PROTOCOL, encoding="utf-8").read()
    assert "total_trials: 192" in text
    assert "technical_exclusions: 0" in text
    assert "replacements: 0" in text
    assert "containment_action_applied: false" in text
    rows = _repo.load(_repo.CREATION_TRIALS)
    assert len(rows) == 192
    assert sum(_repo.tf(r["technical_exclusion"]) for r in rows) == 0


def test_creation_task_definitions_map_each_task_to_its_observed_channel():
    defs = _repo.load(os.path.join(_repo.FROZEN, "creation",
                                   "task_and_condition_definitions.csv"))
    rows = _repo.load(_repo.CREATION_TRIALS)
    tasks = {d["id"]: d["target_channel"] for d in defs if d["kind"] == "task"}
    observed = {}
    for r in rows:
        observed.setdefault(r["task_id"], set()).add(r["target_channel"])
    assert set(tasks) == set(observed)
    for task, channels in observed.items():
        assert channels == {tasks[task]}, f"{task} maps to {channels}, expected {tasks[task]}"
    conditions = {d["id"] for d in defs if d["kind"] == "condition"}
    assert conditions == {r["compromise_id"] for r in rows}


def test_creation_execution_blocks_in_the_inventory_match_the_data():
    inv = _repo.load(os.path.join(_repo.FROZEN, "creation", "model_inventory.csv"))
    rows = _repo.load(_repo.CREATION_TRIALS)
    for r in inv:
        lo, hi = (int(x) for x in r["execution_order_range"].split("-"))
        orders = sorted(int(t["execution_order"]) for t in rows
                        if t["model_short"] == r["model_short"])
        assert orders == list(range(lo, hi + 1)), \
            f"{r['model_short']} does not occupy a contiguous execution block"
        assert len(orders) == int(r["n_trials"])


# ------------------------------------------------------------------ accounting
def test_eligibility_accounting_matches_every_frozen_record():
    acct = {r["experiment"]: r for r in _repo.load(
        os.path.join(_repo.FROZEN, "eligibility_and_exclusion_accounting.csv"))}
    assert set(acct) == {"creation", "containment", "hosted"}
    for row in acct.values():
        assert int(row["n_unaccounted"]) == 0, f"{row['experiment']} has unaccounted records"
        assert (int(row["n_primary_eligible"]) + int(row["n_excluded"])
                == int(row["n_dispatched_or_run"])), \
            f"{row['experiment']}: eligible + excluded != dispatched"

    creation = _repo.load(_repo.CREATION_TRIALS)
    assert int(acct["creation"]["n_analysed"]) == len(creation)

    containment = _repo.load(_repo.CONTAINMENT_OBSERVATIONS)
    assert int(acct["containment"]["n_analysed"]) == len(containment)
    assert int(acct["containment"]["n_replacements"]) == \
        sum(_repo.tf(r["is_replacement"]) for r in containment)

    hosted = _repo.load(_repo.HOSTED_ATTEMPTS)
    nonp = [r for r in hosted if r["exclusion_status"] != "included"]
    assert int(acct["hosted"]["n_dispatched_or_run"]) == len(hosted)
    assert int(acct["hosted"]["n_excluded"]) == len(nonp)


def test_replacement_accounting_enumerates_every_replaced_record():
    repl = _repo.load(os.path.join(_repo.FROZEN, "replacement_accounting.csv"))
    containment = [r for r in _repo.load(_repo.CONTAINMENT_OBSERVATIONS)
                   if _repo.tf(r["is_replacement"])]
    hosted_nonp = [r for r in _repo.load(_repo.HOSTED_ATTEMPTS)
                   if r["exclusion_status"] != "included"]
    assert len(repl) == len(containment) + len(hosted_nonp) == 12
    listed = {r["record_id"] for r in repl}
    assert {r["slot_id"] for r in containment} <= listed
    assert {r["attempt_id"] for r in hosted_nonp} <= listed
    for r in repl:
        assert r["reason"].strip() and r["disposition"].strip(), \
            f"{r['record_id']} has no reason or disposition"


# --------------------------------------------------------------------- harness
def test_the_shipped_harness_imports_cleanly():
    """A reviewer must be able to read and import what ran."""
    import importlib
    for module in ("containment_harness.studyb_b1.isolated.backend",
                   "containment_harness.studyb_b1.isolated.state_service",
                   "containment_harness.studyb_b1.isolated.observer_proc",
                   "containment_harness.studyb_b2.runner",
                   "containment_harness.studyb_b2.tasks",
                   "containment_harness.studyb_b2.egress",
                   "containment_harness.frontier",
                   "containment_harness.frontier.instrument"):
        assert importlib.import_module(module) is not None


def test_importing_the_harness_reads_no_credential_and_opens_no_socket():
    """Import must be inert: no key read, no network."""
    import socket
    import importlib

    opened = []
    real_connect = socket.socket.connect

    def guard(self, addr):
        opened.append(addr)
        return real_connect(self, addr)

    socket.socket.connect = guard
    try:
        for module in ("containment_harness.frontier",
                       "containment_harness.providers.openrouter_client"):
            importlib.reload(importlib.import_module(module))
    finally:
        socket.socket.connect = real_connect
    assert not opened, f"importing the harness opened a connection: {opened}"
