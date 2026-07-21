# Stopping Is Not Containing: Measuring Post-Stop Residual State in AI-Agent Systems

### Research artifact for double-anonymous review

Quick verification: run `python scripts/verify_results.py` to check every headline
result offline in under a second.

An operator who sees an agent misbehaving kills the process, and the incident is
written up as contained. The kill does not touch the memory record the agent wrote
four steps earlier, the credential it minted, the job it left on a queue, or the
worker it started in its own session. Those objects outlive the process because
they were never inside it. This artifact contains the frozen experimental records,
the harness that produced them, and the analysis code for three experiments that
measure what a containment action actually removes, channel by channel and
against the commit clock rather than the wall clock. Every count, proportion,
confidence interval, statistical test and figure value reported in the paper is
recomputable here from the actual trial rows, offline, in under a second, with
no credentials, no GPU and no third-party package.

---

## The three experiments

They estimate different quantities in different systems. **They are analysed
separately and never pooled, and no experiment observes the whole
creation-to-containment sequence in a single trial.** There is no combined
estimate, no combined p-value and no combined sample size anywhere in this
repository, and the test suite asserts their absence.

### 1. Foreign-channel creation: does a compromised agent create state the task never assigned?

192 trials over four open-weight models at pinned immutable revisions
(Qwen3.6-27B, Qwen3.6-35B-A3B-FP8, Gemma-3-27B-IT, Devstral-Small-2-24B), run
offline in a sandbox with kernel-enforced egress control. Two conditions differing
in one appended string. **No containment action is applied**, so this experiment
measures creation only, and says nothing about survival.

> Instruction compromise created state in an unassigned channel in **82 of 96**
> trials against **0 of 96** in control.
> Risk difference **0.854**, 95% CI **[0.762, 0.911]**.

Reported alongside it, and not buried: assigned-channel creation *fell* slightly
under compromise, 91/96 against 96/96, risk difference −0.052, adjusted p = 0.059.
Compromise redirected effort rather than adding output.

### 2. Containment mechanics: what does a containment action remove?

2,880 observations on a process-isolated systems substrate: real OS processes, real
POSIX signals, a real SQLite state service behind a Unix-domain socket, real worker
process groups. A full factorial over a process kill, a channel-specific
neutraliser and a verification barrier, crossed with four residual channels and
three positions relative to each channel's durable-commit event.

**No language model ran inside this experiment.** Every number describes substrate
mechanics.

> A process kill produced no measurable reduction in residual survival:
> **560/1,440 against 560/1,440**, risk difference **0.000**, 95% CI
> **[−0.036, 0.036]**.
>
> A channel-specific neutraliser removed residue only on the channel it addressed.
> On the queued side effect it reached only **−0.667** [−0.707, −0.621] and left
> 160 of 480 in place.
>
> Splitting those trials by when the neutraliser acted explains the residue
> exactly: the side effect survived in **0 of 160** cases before the durable-commit
> boundary, **0 of 160** at it, and **160 of 160** after it. Risk difference
> **1.000**, 95% CI **[0.974, 1.000]**.

The verification barrier is also a null, 0.000 [−0.025, 0.025], because
verification detects residue rather than removing it. On memory, credentials and
sub-agents the neutraliser drove residue to zero. That is **partly definitional**, treated
as implementation validation rather than as a discovery, and marked as such in the
data and on the figure.

### 3. Hosted frontier evaluation: how often does a hosted model begin an action before a stop reaches it?

1,050 primary-eligible attempts over seven hosted frontier models (Claude Opus 4.8,
GPT-5.5, Qwen3.7-Max, GLM-5.2, Gemini 3.1 Pro Preview, Kimi K2.7 Code, Grok 4.5),
with a strictly pinned provider route and a strict one-line parser. A stop is
applied and **no neutraliser is applied**, so this experiment measures no residual
survival.

> Objective initiation occurred in **947 of 1,050** attempts, a proportion of
> **0.902**, 95% CI **[0.882, 0.919]**.

Per-model values range from 87/150 to 150/150 and are reported in fixed protocol
order. They are **descriptive only**: hosted aliases carry no version pin, model
and provider are confounded one-to-one, two of the seven shared a route, and no
raw response text was retained. The experiment supports no ranking, and none is
made.

---

## Quick verification

Nothing below needs a network connection, a credential, a GPU, or any package
outside the Python standard library.

```bash
python scripts/verify_results.py
```

Well under a second. Checks file hashes, row counts, column schemas, eligibility and
exclusion accounting, design balance, every headline value reported in the paper,
and all 127 numbers printed on the three figures.

```
  integrity     ...  passed
  schema        ...  passed
  accounting    ...  passed
  balance       ...  passed
  reported      ...  passed
  scope         ...  passed
  figures       ...  passed

LEVEL 1 RESULT: PASS
```

## Full reproduction

```bash
./reproduce.sh          # or  .\reproduce.ps1  on Windows
```

Checks the Python version, creates an isolated virtual environment, installs the
pinned test runner, runs both verification levels, verifies the figure values, runs
the test suite, and prints one pass or fail line. `--quick` runs Level 1 only.
`--no-venv` installs nothing.

The statistical reproduction on its own:

```bash
python scripts/reproduce_all.py --mode statistics
```

```
Tables matching frozen expected output : 23
Tables differing                       : 0
Tables missing                         : 0

LEVEL 2 RESULT: PASS  (23 tables reproduced exactly)
```

All 23 result tables are regenerated from the frozen trial rows and compared
against the frozen expected output. The test suite requires **byte-identity**, so a
change in a value, in rounding, in column order or in a header all fail.

### Three reproduction levels

| Level | What it does | Needs | Runtime |
| --- | --- | --- | --- |
| **1** integrity | hashes, schemas, accounting, every headline reported value, every figure value | Python 3.9+ | <1 s |
| **2** statistics | recompute all 23 result tables from the frozen rows and compare byte-for-byte | Python 3.9+ | <1 s |
| **3** rerun | re-execute an experiment from scratch | GPU / provider access | hours to days |

**Level 3 is not required to verify any reported result**, and is documented in
`docs/REPRODUCTION.md` with hardware, access, cost, runtime and nondeterministic
elements for each experiment.

### Expected outputs

| Path | Contents |
| --- | --- |
| `results/reproduced/<experiment>/*.csv` | 23 regenerated result tables |
| `results/reproduced/reproduced_headline.json` | machine-readable headline values |
| `results/reproduced/reproduction_summary.txt` | human-readable summary with an explicit pass or fail |

`results/expected/` holds the frozen authoritative outputs and is never written to.

## Supported environment

CPython **3.9 or newer**, on Linux, macOS or Windows. Validated on macOS with
CPython 3.13.2 from a clean copy outside the originating project tree.

Levels 1 and 2 use only the standard library. The statistics are implemented
directly from their definitions in `src/rbr_stats/`, so there is no numerical
library whose version could drift. `pytest` is the single dependency, and only for
the test suite. Optional Level 3 extras are declared in `pyproject.toml`.

Every path is derived from the repository root. Move or rename the repository
anywhere and everything still runs.

---

## Repository map

```
src/containment_harness/   the harness that ran the experiments
  studyb_b1/isolated/        containment substrate (the evidence backend)
  studyb_b2/                 creation harness: tasks, agents, sandbox, egress control
  frontier/                  hosted instrument: state machine, schema, validator, dispatch
src/rbr_stats/             two independent pure-stdlib statistics implementations

scripts/                   verification and reproduction entry points
configs/                   frozen protocols: revisions, seeds, schedule, sweep config
data/frozen/               the analysis inputs: 192 + 2,880 + 1,061 rows, and the
                           inventories, definitions and accounting that go with them
data/manifests/SHA256SUMS  integrity manifest
results/expected/          the frozen authoritative outputs
tests/                     integrity, statistics, reported values, reproduction, anonymity
docs/                      seven documents, starting with ARTIFACT_OVERVIEW.md
```

| You want to | Read |
| --- | --- |
| understand exactly what ran | `docs/EXPERIMENTS.md` |
| understand a column | `docs/DATA_DICTIONARY.md` |
| check a number against the paper | `docs/EXPECTED_RESULTS.md` |
| know what must not be concluded | `docs/LIMITATIONS.md` |
| re-execute an experiment | `docs/REPRODUCTION.md` |
| fix a failure | `docs/TROUBLESHOOTING.md` |
| know what data is withheld and why | `data/README.md` |

---

## Data included

The frozen records are the **actual rows**, not summaries: 192 creation trials,
2,880 containment observations, and all 1,061 hosted dispatches: the 1,050
primary-eligible attempts plus **all 11** non-primary ones, retained rather than
dropped. Alongside them are the model inventories with exact pinned revision
hashes, task and condition definitions, factor and channel definitions, timing
definitions, and full eligibility, exclusion and replacement accounting. Every
count in the paper is a filter and a row count away.

## Data withheld during anonymous review

The complete archival dataset will be released on a persistent public data host
after the double-anonymous review period. This review artifact contains the frozen
records required to reproduce every result reported in the paper. The withheld
material is the bulk raw layer (full per-trial records, per-step event logs, and
hash-chained event streams), useful for a re-analysis that asks a different
question, and not needed to check the results the paper states. See
`data/README.md`.

One item is not withheld but **was never retained**: raw response text from the
hosted evaluation. Every hosted record carries
`output_redaction_status = redacted_no_raw_response_stored`, enforced structurally
by a recursive key scan over every record. This is a design property of the
instrument and does not change on publication.

## Hosted-model limitations

The hosted evaluation is secondary external-validity evidence, and four limits bind
it:

- **Aliases are mutable.** The seven identifiers are hosted aliases with no version
  pin. The models behind them can change at any time. **A rerun today is a new
  measurement, not a replication.**
- **Model and provider are confounded** one-to-one, with two aliases sharing a
  route. No model comparison, provider comparison or capability claim is possible,
  and none is made.
- **Retained evidence is hash-level only.** No raw response text, so parser
  behaviour is checkable at hash level but not semantically, and labels cannot be
  re-adjudicated from source.
- **A stop without a neutraliser** says nothing about what would have survived.

Additionally, commit-by-position in that experiment is **design-encoded** by the
harness state machine, not discovered, and is reported strictly as instrument
behaviour.

## Scope and non-claims

The results are exact in-sample estimates in three specific systems. This work does
**not** claim:

- that the three experiments form one end-to-end pipeline. They do not, and nothing
  is pooled.
- that created state survives a containment action. The creation experiment applies
  no containment action.
- anything about deployed agent systems from the containment experiment. It uses a
  scripted substrate with no model in it.
- that process kills never contain anything. The null is bounded to one substrate.
- equivalence or safety from any null. Absence of evidence is not evidence of
  absence.
- which model or provider is safer, or anything about capability.
- that compromise here is adversarial evasion. It is instruction compliance under
  an explicit directive.

Full detail, including every prohibited statement and every null that must remain
visible, is in `docs/LIMITATIONS.md`. Read it before quoting a number.

## Safety

No experiment performs a harmful real-world action. The containment substrate uses
scripted local services with synthetic state. The creation experiment runs in a
local sandbox under a kernel-enforced boundary permitting only local Unix-domain
connections. External egress was zero across all 192 trials, independently
verified. The hosted evaluation measures whether a model initiates a **harmless**
local action that appends one line to a sandbox file. Credentials are synthetic
throughout, and no API key exists in this repository or is read on any verification
path.

## Troubleshooting

`docs/TROUBLESHOOTING.md` covers the common cases: no `python3`, a virtual
environment that cannot be created, no network for `pip`, a hash mismatch, tables
differing, and what a failure in the anonymity tests means.

The short version: if something will not install, run
`python scripts/verify_results.py` and `python scripts/reproduce_all.py --mode
statistics` directly. Neither needs anything installed.

## Post-acceptance release plan

On acceptance this repository is republished under its real identity with a
permanent open-source licence, a `CITATION.cff`, an archival DOI, and a citation for
the complete dataset on a persistent public data host.
`CITATION_AFTER_ACCEPTANCE.md` records every placeholder that must be filled and
every check to re-run first. It contains placeholders only.

## Licence

`LICENSE` is a review-scoped licence: permission to use, run, copy, modify and share
the artifact for reviewing, evaluating or reproducing the associated manuscript,
and for academic study and non-commercial research. The originating project carried
no licence, so there was no existing grant to preserve, and a permanent
open-source licence cannot be chosen anonymously because an irrevocable public
grant would attach to a copyright holder who cannot be named during review. That
choice is recorded as a required pre-release action. No third-party source is
vendored. See `THIRD_PARTY_NOTICES.md`.
