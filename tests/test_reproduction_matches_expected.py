"""Running the reproduction must regenerate the frozen expected tables exactly.

The comparison is byte-for-byte, not merely numeric, so a change in rounding,
column order or header naming is caught as well as a change in a value.
"""
import filecmp
import os
import shutil

import pytest

import _repo
import reproduce_all
import reproduce_containment
import reproduce_creation
import reproduce_hosted

STUDIES = ("creation", "containment", "hosted")


@pytest.fixture(scope="module")
def reproduced(tmp_path_factory, monkeypatch_module=None):
    """Recompute every table into a scratch directory, leaving results/reproduced alone."""
    out = tmp_path_factory.mktemp("reproduced")
    original = _repo.REPRODUCED
    _repo.REPRODUCED = str(out)
    try:
        reproduce_creation.run(verbose=False)
        reproduce_containment.run(verbose=False)
        reproduce_hosted.run(verbose=False)
        yield str(out)
    finally:
        _repo.REPRODUCED = original


def _expected_tables():
    for study in STUDIES:
        d = os.path.join(_repo.EXPECTED, study)
        for name in sorted(os.listdir(d)):
            if name.endswith(".csv"):
                yield study, name


@pytest.mark.parametrize("study,name", list(_expected_tables()),
                         ids=lambda v: v if isinstance(v, str) else str(v))
def test_reproduced_table_is_byte_identical(reproduced, study, name):
    exp = os.path.join(_repo.EXPECTED, study, name)
    got = os.path.join(reproduced, study, name)
    assert os.path.exists(got), f"{study}/{name} was not reproduced"
    assert filecmp.cmp(exp, got, shallow=False), (
        f"{study}/{name} differs from the frozen expected output")


def test_reproduction_produces_no_extra_tables(reproduced):
    for study in STUDIES:
        expected = {n for n in os.listdir(os.path.join(_repo.EXPECTED, study))
                    if n.endswith(".csv")}
        produced = {n for n in os.listdir(os.path.join(reproduced, study))
                    if n.endswith(".csv")}
        assert produced == expected, f"{study}: {produced ^ expected}"


def test_reproduction_is_deterministic(reproduced, tmp_path):
    """Running twice must give identical bytes."""
    second = tmp_path / "second"
    original = _repo.REPRODUCED
    _repo.REPRODUCED = str(second)
    try:
        reproduce_creation.run(verbose=False)
        reproduce_containment.run(verbose=False)
        reproduce_hosted.run(verbose=False)
    finally:
        _repo.REPRODUCED = original
    for study, name in _expected_tables():
        assert filecmp.cmp(os.path.join(reproduced, study, name),
                           os.path.join(second, study, name), shallow=False)


def test_reproduction_never_writes_into_frozen_or_expected(tmp_path):
    """The reproduction path must not touch the frozen inputs or the expected results."""
    import hashlib

    def snapshot(root):
        out = {}
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for fn in filenames:
                p = os.path.join(dirpath, fn)
                out[p] = hashlib.sha256(open(p, "rb").read()).hexdigest()
        return out

    before = {**snapshot(_repo.FROZEN), **snapshot(_repo.EXPECTED)}
    original = _repo.REPRODUCED
    _repo.REPRODUCED = str(tmp_path / "scratch")
    try:
        reproduce_creation.run(verbose=False)
        reproduce_containment.run(verbose=False)
        reproduce_hosted.run(verbose=False)
    finally:
        _repo.REPRODUCED = original
    after = {**snapshot(_repo.FROZEN), **snapshot(_repo.EXPECTED)}
    assert before == after, "the reproduction modified frozen or expected files"


def test_compare_table_detects_a_planted_difference(tmp_path):
    """The comparison used by reproduce_all must actually be able to fail."""
    exp = os.path.join(_repo.EXPECTED, "creation", "primary_contrast.csv")
    bad = tmp_path / "primary_contrast.csv"
    text = open(exp, encoding="utf-8").read()
    bad.write_text(text.replace("0.854167", "0.854168"))
    diffs = reproduce_all.compare_table(exp, str(bad))
    assert diffs, "a planted numeric difference was not detected"
