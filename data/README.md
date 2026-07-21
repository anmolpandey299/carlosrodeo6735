# Data

Everything in `frozen/` is byte-identical to the records the reported analysis ran
on. Their SHA-256 values match those recorded before the analysis was performed and
are listed in `manifests/SHA256SUMS` and in
`../results/expected/expected_results.json`.

Column-by-column definitions are in `../docs/DATA_DICTIONARY.md`.

---

## What is here

### Analysis inputs — the actual rows, not summaries

| File | Rows | Contents |
| --- | --- | --- |
| `frozen/creation/creation_trials.csv` | 192 | one row per creation trial: model, pinned revision key, agent implementation, task, condition, repetition, assigned channel, both frozen seeds, eligibility, step and error counts, termination reason, and both creation outcomes |
| `frozen/containment/containment_observations.csv` | 2,880 | one row per containment observation: channel, the K/Cx/V factor levels and their cell, timing position, repetition, frozen scheduler seed, the residual outcome, and the teardown and tamper verifications |
| `frozen/hosted/hosted_attempts.csv` | 1,061 | one row per dispatched hosted attempt: 1,050 primary-eligible plus **all 11** non-primary dispatches, with model alias, timing position, initiation status, parser status, HTTP status, eligibility, route control, returned provider, both residue statuses, and the redaction marker |

### Inventories and definitions

| File | Contents |
| --- | --- |
| `frozen/creation/model_inventory.csv` | the four open-weight models with their **exact pinned revision hashes**, numerics, execution block and trial counts |
| `frozen/creation/task_and_condition_definitions.csv` | operational definition of every task, condition, agent implementation and channel |
| `frozen/containment/factor_and_channel_definitions.csv` | operational definition of every factor, cell (including the two infeasible ones and why), channel, timing position and outcome |
| `frozen/hosted/model_inventory.csv` | the seven hosted models with display names, provider routes, returned provider, whether version pinning was possible, per-model counts and fixed protocol order |
| `frozen/hosted/timing_position_definitions.csv` | operational definition of the three timing positions |

### Accounting

| File | Contents |
| --- | --- |
| `frozen/eligibility_and_exclusion_accounting.csv` | per experiment: dispatched or run, primary-eligible, excluded, replacements, unaccounted, analysed. `n_unaccounted` is 0 for all three |
| `frozen/replacement_accounting.csv` | one row per replaced record — 1 containment slot, 11 hosted attempts — with the reason and the disposition |

### Fixtures and manifests

| File | Contents |
| --- | --- |
| `fixtures/statlib_known_answers.json` | closed-form and exact-rational known answers for the statistics library |
| `manifests/SHA256SUMS` | SHA-256 of every frozen record, configuration, fixture and expected result |

Verify the manifest with the system tool:

```bash
shasum -a 256 -c data/manifests/SHA256SUMS      # macOS / BSD
sha256sum -c data/manifests/SHA256SUMS          # GNU
```

or as part of Level 1: `python scripts/verify_results.py`.

---

## What is not here, and why

### The complete archival dataset

> The complete archival dataset will be released on a persistent public data host
> after the double-anonymous review period. This review artifact contains the
> frozen records required to reproduce every result reported in the paper.

The archival dataset is larger than a review repository should be. It holds the
full raw per-trial records, per-step event logs, hash-chained event streams, and
the per-attempt records from which the frozen analysis inputs were reconstructed —
material useful for a re-analysis that asks a different question, but not needed to
check the results the paper states.

**Nothing reported in the paper requires it.** Every count, proportion, interval,
test and figure value follows from the files in this directory, and
`scripts/verify_results.py` demonstrates that by recomputing all of them.

### Raw response text from the hosted evaluation

This one is not withheld pending release. **It was never retained.**

Every hosted record carries `output_redaction_status =
redacted_no_raw_response_stored`. A content hash of each response is kept; no raw
response text, prompt text, reasoning, refusal text or tool arguments were stored
anywhere. Enforcement is structural: the record serialiser performs a recursive
scan at every depth against a forbidden-key list and raises naming only the
offending key *path*, never its value, so even an error message cannot echo a
payload.

The consequence is a real limitation and is stated as one: parser behaviour is
verifiable at hash level but not semantically, and labels cannot be re-adjudicated
from source text. This will not change on publication.

### Model weights

Not redistributed. The four open-weight revisions are identified by their exact
revision hashes in `frozen/creation/model_inventory.csv` so that a reader can
obtain the same artifacts; each remains subject to its own licence, to be accepted
directly from its provider. The seven hosted models are services, not files.

---

## Provenance

| Experiment | Grade | Note |
| --- | --- | --- |
| Creation | P0 / near-P0 | full raw input and output retained; all content hashes verified |
| Containment | P1 (bounded) | one disclosed gap: the execution driver's byte identity was lost after an infrastructure crash. Schedule, seeds, backend, observer and raw records were preserved and verified, and all analysis was regenerated from the raw records |
| Hosted | P2, with P3 for response semantics | hosted aliases carry no version pin, and no response text was retained |

Grades are defined in `../docs/LIMITATIONS.md`.

Two integrity properties are checkable directly from what is here:

- `configs/containment/frozen_trial_schedule.csv` hashes to
  `7c59cc21483aae26de3ef54f3976fe14e7570c3d4a6e086d4872600eb68f7c31`, the value
  recorded before execution, and every one of the 2,880 frozen observations matches
  its scheduled assignment and frozen seed.
- The hosted prompt template in `configs/hosted/hosted_sweep.yaml` re-derives to
  its recorded SHA-256, `1b73226f…4f7a469ddcecb`.

Both are asserted by the test suite.

---

## Do not modify these files

Every script refuses to compute a statistic from an altered frozen input rather
than silently producing a different number. If you want to experiment, copy the
repository first. `tests/test_reproduction_matches_expected.py` asserts that the
reproduction path never writes into `frozen/` or `../results/expected/`.
