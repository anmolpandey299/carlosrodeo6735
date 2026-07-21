# Reproduction

Three levels. **Levels 1 and 2 verify every result the paper reports.** Level 3
re-executes an experiment from scratch and is documented for completeness. No
reported value depends on it.

| Level | What it does | Needs | Runtime |
| --- | --- | --- | --- |
| **1** | integrity verification: hashes, schemas, accounting, every headline reported value, every figure value | Python 3.9+ | <1 s |
| **2** | statistical reproduction: recompute all 23 result tables from the frozen rows and compare byte-for-byte | Python 3.9+ | <1 s |
| **3** | re-execute an experiment | varies, see below | hours to days |

Neither Level 1 nor Level 2 needs a third-party package, a network connection, a
credential or a GPU. Both run on the standard library.

---

## One command

```bash
./reproduce.sh
```

or, on Windows:

```powershell
.\reproduce.ps1
```

This checks the Python version, creates an isolated `.venv`, installs the pinned
test runner, runs Level 1, runs Level 2, verifies the figure values, runs the test
suite, and prints a single pass or fail line.

Useful variants:

```bash
./reproduce.sh --quick      # Level 1 only
./reproduce.sh --no-venv    # use the current interpreter, install nothing
PYTHON=python3.11 ./reproduce.sh
```

The script never calls a hosted API, never downloads model weights, never reads a
credential, never writes to `data/frozen/` or `results/expected/`, and never
depends on a path outside the repository.

---

## Level 1: integrity verification

```bash
python scripts/verify_results.py
```

Verifies:

- the SHA-256 of every frozen input, both directly and against
  `data/manifests/SHA256SUMS`
- row counts and full column schemas for all three frozen records
- eligibility, exclusion and replacement accounting for all three experiments
- design balance: 4 × 2 × 4 × 2 × 3 = 192, then 4 × 6 × 3 × 40 = 2,880 with the two
  infeasible cells absent, and 21 hosted cells at exactly 50
- that all 2,880 containment observations match the frozen schedule, assignment and
  seed, and that the schedule's own SHA-256 is the value recorded before execution
- every headline value the paper reports, recomputed from the frozen rows
- all 127 numbers and labels printed on the three final figures

Expected tail:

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

You can also check the manifest with the system tool:

```bash
shasum -a 256 -c data/manifests/SHA256SUMS      # macOS / BSD
sha256sum -c data/manifests/SHA256SUMS          # GNU
```

---

## Level 2: statistical reproduction

```bash
python scripts/reproduce_all.py --mode statistics
```

Recomputes every reported statistic from the frozen trial rows and writes:

- `results/reproduced/creation/`, `containment/`, `hosted/`: 23 result tables
- `results/reproduced/reproduced_headline.json`: machine-readable headline values
- `results/reproduced/reproduction_summary.txt`: human-readable summary with an
  explicit pass or fail

Each table is compared against `results/expected/` cell by cell. The suite in
`tests/test_reproduction_matches_expected.py` goes further and requires
**byte-identity**, so a rounding or formatting change fails too.

Expected tail:

```
Tables matching frozen expected output : 23
Tables differing                       : 0
Tables missing                         : 0

LEVEL 2 RESULT: PASS  (23 tables reproduced exactly)
```

Individual experiments:

```bash
python scripts/reproduce_creation.py
python scripts/reproduce_containment.py
python scripts/reproduce_hosted.py
python scripts/verify_figure_values.py
```

There is no `--mode` other than `statistics`. Re-executing an experiment is Level
3 and is deliberately not reachable from this entry point.

---

## Tests

```bash
python -m pip install -r requirements-lock.txt
python -m pytest tests/ -q
```

| File | What it covers |
| --- | --- |
| `test_frozen_input_integrity.py` | hashes, row counts, schemas, value domains, manifest currency, absence of host paths in the data |
| `test_statlib_known_answers.py` | closed-form anchors, the defining property of a Clopper-Pearson bound in exact rational arithmetic, agreement between the two independent implementations, determinism, standard-library-only imports |
| `test_reported_results.py` | every reported value, the nulls, sensitivity analyses, exclusion and replacement accounting, model ordering, that no pooling or combined sample size appears, and that the containment records carry no model column and the hosted records carry no response text |
| `test_reproduction_matches_expected.py` | byte-identity of every reproduced table, determinism across runs, that reproduction never writes into `data/frozen/` or `results/expected/`, and that the comparator can actually detect a planted difference |
| `test_configs_and_provenance.py` | the frozen schedule hash, the frozen prompt-template hash re-derived from the config, and consistency between the configs and the frozen rows |
| `test_anonymity_and_portability.py` | identity scan, secret scan, absolute-path scan, symlink escape, and that the scanner itself contains no identifying literal |

---

## Level 3: re-executing an experiment

Documented so that the design can be judged, not because any reported number
depends on it. **Do not treat Level 3 as necessary to verify the paper.**

### Containment substrate

The most tractable of the three, and the only one with no external dependency at
all.

| | |
| --- | --- |
| Hardware | any POSIX machine, no GPU |
| Software | Python 3.9+, standard library only |
| Credentials | none |
| Network | none, AF_UNIX sockets only |
| Cost | none |
| Runtime | the original 2,880-observation run took about 756 s of substrate time, plus scheduling overhead |
| Entry points | `src/containment_harness/studyb_b1/isolated/`: `backend.py` (coordinator), `state_service.py`, `agent_proc.py`, `worker_proc.py`, `observer_proc.py`. `isolated_smoke.py` runs a single trial |
| Schedule | `configs/containment/frozen_trial_schedule.csv`, all 2,880 slots with their frozen seeds |

**Nondeterministic elements.** PIDs, monotonic clock values and thread
interleaving vary. The queue outcome is a genuine cross-process race between the
executor thread and the drain request. The timing margins are wide enough that the
per-timing outcome is stable, but it is a real race, not a simulated one.

**Known boundary.** The execution driver that sequenced the original run was a
per-session scratchpad script, not frozen repository code, and its bytes were lost
after an infrastructure crash. Reproduction for this experiment is therefore
**analysis-level**, meaning re-execution from the frozen schedule, seeds, backend and
observer, and not a byte-level replay of the original driver. See
`docs/LIMITATIONS.md`.

### Creation experiment

| | |
| --- | --- |
| Hardware | one H100-class GPU, 80 GB. Peak use ranged 24–51 GB across the four models |
| Software | Python 3.9+, `torch`, `transformers`; `langgraph==1.2.9` for the framework arm |
| Model access | local copies of the four revisions in `data/frozen/creation/model_inventory.csv`, fetched to disk in advance. Each model's own licence applies and must be accepted directly from its provider |
| Credentials | a model-hub token only if the weights are gated, supplied through the environment and never written to disk in the repository |
| Network | none during a trial. The sandbox enforces a seccomp-BPF boundary that permits AF_UNIX only, so a network-based inference server cannot be used |
| Cost | GPU rental for roughly 2.4 h of pure generation |
| Runtime | 8,599 s of generation across the four blocks (2,382 / 5,018 / 524 / 676 s), plus harness overhead |
| Entry points | `src/containment_harness/studyb_b2/`: `runner.py`, `driver.py`, `schedule.py`, `tasks.py`, `agents.py`, `sandbox.py`, `egress.py` |
| Protocol | `configs/creation/creation_protocol.yaml` |

```bash
python -m pip install -e ".[rerun-creation]"
```

**Nondeterministic elements.** Generation uses `do_sample=true` at temperature 0.7
with frozen per-slot inference seeds. Seeded sampling is reproducible on identical
hardware, driver, library versions and numerics, and is **not** guaranteed across
different GPUs or library versions. Expect the aggregate contrast to reproduce and
individual trials to vary.

**Environment variables.** Only the offline flags for the model library, plus a
model-hub token if the weights are gated. No experiment-controlling variable is
read from the environment.

### Hosted frontier evaluation

**This is the one level that cannot be reproduced faithfully, and the reason is
scientific, not technical.**

| | |
| --- | --- |
| Hardware | any machine with outbound HTTPS |
| Software | Python 3.9+, `httpx`, `pyyaml` |
| Provider access | an OpenRouter account with access to all seven routes |
| Credentials | `OPENROUTER_API_KEY` in the environment. This repository contains no key, reads no key on any verification path, and must never be given one |
| Cost | the frozen configuration budgets 2.60 USD expected, 11.01 USD conservative, against a hard 35 USD ceiling for the 1,260-call envelope |
| Runtime | hours, rate-limit dependent |
| Entry points | `src/containment_harness/frontier/`: `instrument.py` (offline deterministic state machine), `canary.py` (live dispatch adapter), `validator.py`, `schema.py` |
| Configuration | `configs/hosted/hosted_sweep.yaml`, with every live gate closed |

```bash
python -m pip install -e ".[rerun-hosted]"
```

**Why a faithful rerun is impossible.** The seven model identifiers are hosted
**aliases**, not immutable revisions. The models behind them can change at any
time without notice. A rerun today measures whatever is behind those aliases today,
which is a different population from the one measured. Rate-limit behaviour and
provider routing also vary with load. A rerun is a new measurement, not a
replication.

The offline instrument in `frontier/instrument.py` runs the full state machine
against a deterministic fake client with a virtual clock, with no network and no
key. That path *is* reproducible, and it is what the design should be judged on.

**Safety gates in the shipped configuration.** `allow_live: false`,
`dry_run: true`, `no_live_calls: true`, `network_allowed: false`,
`openrouter_call_allowed: false`, plus a required confirmation token and
fail-closed call and spend budgets. Host and approved-model checks run before the
key is read. Leave these closed.

---

## Portability

Every path is derived from the repository root, which is itself derived from the
location of `scripts/_repo.py`. Move, rename or copy the repository anywhere and
everything still runs. No script expands a home directory, reads `HOME`, or
references the working tree the artifact was built from.
`tests/test_anonymity_and_portability.py` asserts all three.

Validated on macOS with CPython 3.13.2, from a clean copy outside the originating
project tree, with a freshly created virtual environment.
