# Artifact overview

What is here, why each piece exists, and what a reviewer can and cannot check.

---

## The claim this artifact supports

Stopping an AI agent ends a process. Containment is a property of the state that
process has already produced. The paper measures the second one channel by
channel, asking whether agent-created state is still reachable once a containment
action has completed.

Three experiments estimate different quantities in different systems. They are
analysed separately and **never pooled**, and no experiment observes the whole
creation-to-containment sequence in one trial.

---

## Repository map

```
README.md                     start here
LICENSE                       review-scoped licence; see the note inside
THIRD_PARTY_NOTICES.md        dependencies and their licences (nothing is vendored)
CITATION_AFTER_ACCEPTANCE.md  placeholders for post-acceptance de-anonymisation
reproduce.sh / reproduce.ps1  one-command reproduction
pyproject.toml                package metadata; Level 3 extras
requirements.txt              test runner only
requirements-lock.txt         exact pins used to validate this artifact

src/
  containment_harness/        the harness that ran the experiments
    studyb_b1/isolated/         containment substrate (the evidence backend)
    studyb_b1/*.py              in-process reference backend (differential testing only)
    studyb_b2/                  creation harness: tasks, agents, sandbox, egress control
    frontier/                   hosted instrument: state machine, schema, validator, dispatch
    providers/                  aggregator client
    experiments/                shared dispatch/parser path used by the instrument
  rbr_stats/                  the frozen statistics libraries (two independent ones)

scripts/
  _repo.py                    repository-relative path resolution
  verify_results.py           Level 1 - integrity verification
  reproduce_all.py            Level 2 - statistical reproduction + comparison
  reproduce_creation.py       one experiment at a time
  reproduce_containment.py
  reproduce_hosted.py
  verify_figure_values.py     recompute every number printed on the figures
  make_manifest.py            regenerate data/manifests/SHA256SUMS

configs/
  creation/                   frozen protocol: models, revisions, generation policy, seeds
  containment/                frozen preregistration, trial design, 2,880-slot schedule
  hosted/                     frozen preregistered sweep configuration, all live gates closed

data/
  README.md                   what is included, what is withheld, and why
  frozen/creation/            192 trials + model inventory + task and condition definitions
  frozen/containment/         2,880 observations + factor and channel definitions
  frozen/hosted/              1,061 attempts + model inventory + timing definitions
  frozen/*accounting.csv      eligibility, exclusion and replacement accounting
  fixtures/                   deterministic known-answer fixtures for the statistics library
  manifests/SHA256SUMS        integrity manifest

results/
  expected/                   the frozen authoritative outputs (23 tables + 2 JSON records)
  expected/expected_results.json   every reported value, machine-readable
  expected/figure_values.json      every number printed on the three final figures
  reproduced/                 written by Level 2; not committed

tests/                        integrity, statistics, reported values, reproduction, anonymity
docs/                         this file and six others
```

---

## What each piece is for

### `src/containment_harness/`

The implementation that produced the evidence, copied from the working repository
with **one documented change**: three operator help-string templates in
`frontier/canary.py` had a private run-root path replaced by `<RUN_ROOT>`. Nothing
else was edited — not a value, not a code path, not a docstring.

The package name `containment_harness` is retained deliberately. Renaming it would
break the code-hash records that pin what actually ran, which matters more than
matching a directory-naming convention.

Some docstrings cite internal design records as `docs/NN`. Those are the project's
numbered pre-registration and design documents. They are **not** part of this
review artifact; `docs/EXPERIMENTS.md` and `docs/LIMITATIONS.md` supersede them for
everything a reviewer needs.

The module set is the transitive import closure of the three experiment packages,
so nothing unreachable from an experiment is shipped.

### `src/rbr_stats/`

Two materially independent implementations of the same statistics, both pure
standard library. `statlib.py` produced the frozen results. `statlib_independent.py`
computes the same quantities by different numerical routes so that the two can be
cross-checked. Details in `docs/EXPECTED_RESULTS.md`.

### `data/frozen/`

The authoritative analysis inputs, byte-identical to the files the reported
analysis ran on, with SHA-256 values that match those recorded before the analysis
was performed. Alongside them: the model inventories with pinned revisions, task
and condition definitions, factor and channel definitions, timing definitions, and
full eligibility, exclusion and replacement accounting.

These are the actual rows, not summaries. Every count in the paper is a `wc -l` and
a filter away.

### `results/expected/`

The frozen statistical outputs. Level 2 regenerates all 23 tables and compares them
**byte-for-byte**.

### `configs/`

The frozen protocol records. They are records, not launchers: nothing on the
verification path reads them. The hosted sweep configuration is reproduced verbatim
rather than redrafted, with a header noting that its pre-execution analysis plan
names a different primary outcome from the one the paper reports — a correction of
record rather than a silent edit.

---

## What a reviewer can check offline

- Every count and denominator in the paper, from the actual rows.
- Every proportion, risk difference and confidence interval, recomputed by two
  independent implementations.
- Every number printed on the three figures — 127 of them — including model
  ordering and marker semantics, so a figure re-sorted by effect size would fail.
- That the containment schedule hash matches the value recorded before execution
  and that all 2,880 observations match their scheduled assignment and seed.
- That the hosted prompt-template hash re-derives from the shipped configuration.
- That nothing is pooled across experiments and no combined sample size exists.
- That the containment records carry no model column and the hosted records carry
  no response text.
- The full implementation of all three experiments, by reading it.

## What a reviewer cannot check offline

- **Model behaviour.** Re-running the creation experiment needs the four model
  revisions and a GPU. Re-running the hosted evaluation needs provider credentials
  and, more fundamentally, cannot be faithful because hosted aliases carry no
  version pin.
- **Hosted response semantics.** No raw response text was retained, by design. The
  parser is checkable at hash level only, and labels cannot be re-adjudicated from
  source.
- **Byte-level replay of the containment execution driver.** Its bytes were lost
  after an infrastructure crash. Reproduction for that experiment is analysis-level
  from the frozen schedule, seeds and backend. See `docs/LIMITATIONS.md`.

All three are stated in the paper as limitations, not discovered here.

---

## Where to go next

| You want to | Read |
| --- | --- |
| run something now | `README.md`, or just `./reproduce.sh` |
| understand exactly what ran | `docs/EXPERIMENTS.md` |
| understand a column | `docs/DATA_DICTIONARY.md` |
| check a number against the paper | `docs/EXPECTED_RESULTS.md` |
| know what must not be concluded | `docs/LIMITATIONS.md` |
| re-execute an experiment | `docs/REPRODUCTION.md`, Level 3 |
| fix a failure | `docs/TROUBLESHOOTING.md` |
| know what data is withheld and why | `data/README.md` |
