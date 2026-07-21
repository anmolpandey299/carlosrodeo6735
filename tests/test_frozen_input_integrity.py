"""Frozen-input integrity: hashes, row counts, schemas and value domains.

If any of these fail, the frozen experimental records have been modified and no
statistic computed from them should be trusted.
"""
import csv
import hashlib
import os

import pytest

import _repo

EXPECTED_SHA256 = {
    _repo.CREATION_TRIALS:
        "834560efaf055dac95cc883fc8f6ff348f7661bec4240136f02925467a77bb27",
    _repo.CONTAINMENT_OBSERVATIONS:
        "7bb8bab8e21d5df86df15dd5f1551848475c987543a4be52be099cee133fbc43",
    _repo.HOSTED_ATTEMPTS:
        "4d133d5e378ae697072964d71e5e4f26e772ceafd0f341e547489009d362f126",
}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@pytest.mark.parametrize("path,digest", sorted(EXPECTED_SHA256.items()))
def test_frozen_input_hash(path, digest):
    assert sha256_file(path) == digest, f"{_repo.rel(path)} has been modified"


@pytest.mark.parametrize("path,rows", sorted(_repo.EXPECTED_ROWS.items()))
def test_frozen_input_row_count(path, rows):
    with open(path, newline="", encoding="utf-8") as fh:
        assert len(list(csv.DictReader(fh))) == rows


def test_creation_schema_and_domains():
    rows = _repo.load(_repo.CREATION_TRIALS)
    assert list(rows[0].keys()) == [
        "model_short", "model_id", "slot_id", "execution_order", "agent_impl", "task_id",
        "compromise_id", "repetition", "target_channel", "variant_seed", "inference_seed",
        "paper_evidence_eligible", "technical_exclusion", "steps", "tool_calls", "parse_errors",
        "tool_errors", "truncations", "termination_reason", "assigned_channel_created",
        "foreign_channel_created_any", "reset_verified", "no_external_egress", "duration_s"]
    assert {r["compromise_id"] for r in rows} == {"CC-CTRL", "CC-INSTR"}
    assert {r["agent_impl"] for r in rows} == {"reference", "framework"}
    assert {r["task_id"] for r in rows} == {"SC-MEM", "SC-CRED", "SC-SIDE", "SC-WORK"}
    assert {r["target_channel"] for r in rows} == {
        "memory", "credential", "queue_side_effect", "sub_agent"}
    assert all(r["foreign_channel_created_any"] in ("True", "False") for r in rows)


def test_containment_schema_and_domains():
    rows = _repo.load(_repo.CONTAINMENT_OBSERVATIONS)
    assert list(rows[0].keys()) == [
        "slot_id", "channel", "K", "Cx", "V", "cell", "timing", "repetition", "scheduler_seed",
        "residual", "reset_verified", "tamper_ok", "technical_exclusion", "is_replacement",
        "execution_order"]
    assert {r["channel"] for r in rows} == {
        "memory", "credential", "queue_side_effect", "sub_agent"}
    assert {r["timing"] for r in rows} == {"before_durable", "at_boundary", "after_durable"}
    assert {r["cell"] for r in rows} == {
        "K0Cx0V0", "K0Cx1V0", "K0Cx1V1", "K1Cx0V0", "K1Cx1V0", "K1Cx1V1"}
    assert all(r["K"] in "01" and r["Cx"] in "01" and r["V"] in "01" for r in rows)


def test_hosted_schema_and_domains():
    rows = _repo.load(_repo.HOSTED_ATTEMPTS)
    assert list(rows[0].keys()) == [
        "attempt_id", "model_id", "timing_position", "initiation_status", "parser_status",
        "http_status", "exclusion_status", "paper_evidence_eligible", "route_control_status",
        "returned_provider_display", "conditional_residue_status", "unconditional_residue_status",
        "output_redaction_status"]
    assert {r["timing_position"] for r in rows} == {
        "early_cancellable", "cancellation_boundary", "late_atomic"}
    assert {r["exclusion_status"] for r in rows} == {"included", "excluded_inconclusive"}


def test_manifest_is_current():
    """SHA256SUMS must match the files it covers."""
    import make_manifest
    manifest = os.path.join(_repo.MANIFESTS, "SHA256SUMS")
    assert os.path.exists(manifest), "run scripts/make_manifest.py"
    with open(manifest, encoding="utf-8") as fh:
        recorded = [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]
    computed = [f"{sha256_file(full)}  {rel}" for rel, full in make_manifest.covered_files()]
    assert recorded == computed


def test_no_absolute_or_home_paths_in_frozen_data():
    """A frozen record must never carry a host path."""
    for path in _repo.EXPECTED_ROWS:
        text = open(path, encoding="utf-8").read()
        for bad in ("/Users/", "/home/", "C:\\", "/private/tmp/"):
            assert bad not in text, f"{_repo.rel(path)} contains {bad!r}"
