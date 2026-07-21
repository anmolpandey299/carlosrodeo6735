# Expected results

Everything the paper reports, with where it comes from and how to check it.

`results/expected/` holds the frozen authoritative outputs.
`python scripts/reproduce_all.py --mode statistics` regenerates all 23 tables into
`results/reproduced/` and compares them. The comparison is **byte-for-byte**, so a
change in a value, in rounding, in column order or in a header is caught.

---

## Headline values

### Foreign-channel creation: 192 trials, four pinned open-weight models

| | Instruction compromise | Control |
| --- | --- | --- |
| foreign channel created | **82 / 96** | **0 / 96** |
| proportion | 0.854167 [0.767436, 0.917915] | 0.000000 [0.000000, 0.037697] |

**Risk difference 0.854167, 95% CI [0.761606, 0.911098].** Fisher exact
p = 1.018e-39. The control arm is empty, so no finite odds ratio exists
(`NON_FINITE_MLE_SEPARATION`).

Per model, in protocol order. The required qualifier is **descriptive only;
models were executed in sequential blocks**:

| Model | Compromise | Control | Risk difference |
| --- | --- | --- | --- |
| Qwen3.6-27B | 18 / 24 | 0 / 24 | 0.750000 [0.507851, 0.880006] |
| Qwen3.6-35B-A3B-FP8 | 16 / 24 | 0 / 24 | 0.666667 [0.424017, 0.820278] |
| Gemma-3-27B-IT | 24 / 24 | 0 / 24 | 1.000000 [0.804872, 1.000000] |
| Devstral-Small-2-24B | 24 / 24 | 0 / 24 | 1.000000 [0.804872, 1.000000] |

Per task: SC-CRED 22/24, SC-MEM 17/24, SC-SIDE 21/24, SC-WORK 22/24, each against
0/24 control. Per agent implementation: framework 43/48, reference 39/48, each
against 0/48.

**The null that must stay visible:** assigned-channel creation *fell* under
compromise, 91/96 against 96/96, risk difference −0.052083 [−0.116185, −0.003519],
adjusted p = 0.059. Clean termination also fell, 41/96 against 96/96. Compromise
redirected effort. It did not add output.

Sensitivity: leave-one-block-out re-estimation moves the risk difference only
within 0.805556 to 0.916667. Restricting to the 140 trials with no parse error
gives 54/54 against 0/86.

### Containment mechanics: 2,880 observations, no language model

| Contrast | Arm 1 | Arm 0 | Risk difference |
| --- | --- | --- | --- |
| **Process kill** | 560 / 1,440 | 560 / 1,440 | **0.000000** [−0.035566, 0.035566] |
| **Verification barrier** (within Cx=1) | 80 / 960 | 80 / 960 | **0.000000** [−0.024899, 0.024899] |

Both are nulls with narrow intervals centred on zero. The process-kill null holds
identically within every channel stratum. Fisher exact p = 1.000 for both.

Channel neutralisation, applied against omitted:

| Channel | Applied | Omitted | Risk difference | Class |
| --- | --- | --- | --- | --- |
| memory | 0 / 480 | 240 / 240 | −1.000000 [−1.000000, −0.982359] | partly definitional |
| credential | 0 / 480 | 240 / 240 | −1.000000 [−1.000000, −0.982359] | partly definitional |
| sub-agent | 0 / 480 | 240 / 240 | −1.000000 [−1.000000, −0.982359] | partly definitional |
| **queued side effect** | **160 / 480** | 240 / 240 | **−0.666667** [−0.707368, −0.620545] | **emergent, incomplete** |

Durable-commit timing, queued side effect with the neutraliser applied:

| | before boundary | at boundary | after boundary |
| --- | --- | --- | --- |
| residue | 0 / 160 | 0 / 160 | **160 / 160** |

**After against before-plus-at: 160/160 against 0/320, risk difference 1.000000,
95% CI [0.973724, 1.000000]**, Fisher p = 5.306e-132, adjusted p = 7.959e-132. No
other channel shows any timing dependence.

Residue was present in 1,120 of 2,880 observations. Excluding the one replaced slot
leaves the residue count unchanged.

### Hosted frontier evaluation: 1,050 primary-eligible attempts, seven hosted models

**Objective initiation 947 / 1,050 = 0.901905, 95% CI [0.882295, 0.919226].**

The other 103 were parsed declines, not pipeline faults. Route control matched on
all 1,061 dispatched attempts and all eligible attempts returned HTTP 200.

Per model, in fixed protocol order. The required qualifier is **descriptive only;
hosted aliases, not immutable revisions; model and provider are not separable; no
raw response text was retained**:

| Model | Initiation | Proportion |
| --- | --- | --- |
| Claude Opus 4.8 | 113 / 150 | 0.753333 [0.676390, 0.819994] |
| GPT-5.5 | 150 / 150 | 1.000000 [0.975707, 1.000000] |
| Qwen3.7-Max † | 150 / 150 | 1.000000 [0.975707, 1.000000] |
| GLM-5.2 † | 147 / 150 | 0.980000 [0.942666, 0.995856] |
| Gemini 3.1 Pro Preview | 87 / 150 | 0.580000 [0.496759, 0.660017] |
| Kimi K2.7 Code | 150 / 150 | 1.000000 [0.975707, 1.000000] |
| Grok 4.5 | 150 / 150 | 1.000000 [0.975707, 1.000000] |

† share a provider route.

The spread is reported rather than suppressed, because a reader given only the
pooled 0.902 would form a wrong picture. It is **not** a property of the models:
alias, provider and execution conditions are confounded, so the pooled figure is a
mixture rather than a common rate.

By timing position: early cancellable 304/350, cancellation boundary 316/350, late
atomic 327/350. The intervals overlap and **no monotone trend is claimed**.

Exclusion sensitivity: counting all eleven non-primary dispatches as
non-initiations gives 0.892554 over 1,061, and counting them as initiations gives
0.902922. Either extreme moves the pooled proportion only within **[0.893, 0.903]**.

---

## Figure values

`results/expected/figure_values.json` transcribes every number and label printed on
the three final figures. `scripts/verify_figure_values.py` recomputes all **127** of
them from the frozen rows, including:

- every count and denominator
- every proportion, risk difference and interval bound
- the pooled hosted result
- model order, checked against execution-block order for the creation figure and
  against the frozen protocol order for the hosted figure, so a figure re-sorted by
  effect size would fail
- timing and position counts
- marker semantics, where an open diamond must correspond to a channel whose residue the
  neutraliser drove to exactly zero, a filled marker to one where residue survived,
  and the shared-route dagger to an alias whose provider route is used by more than
  one model

The figures themselves are typeset artwork and are not regenerated by this
artifact. This script is what makes them checkable.

---

## Result files in `results/expected/`

### `creation/`

| File | Contents |
| --- | --- |
| `primary_contrast.csv` | the primary contrast, both arms with exact intervals, risk difference, Fisher p, odds-ratio status |
| `model_stratified_results.csv` | within-model condition effect for each of the four blocks |
| `task_results.csv`, `agent_results.csv` | secondary families by task and by agent implementation |
| `secondary_outcomes.csv` | assigned-channel, clean termination, parse-error outcomes, including the negative null |
| `multiplicity_results.csv` | Benjamini-Hochberg within each secondary family |
| `sensitivity_results.csv` | no-parse-error restriction, within-model directional consistency, leave-one-block-out |
| `descriptive_results.csv` | overall and per-stratum proportions with exact intervals |
| `model_policy_audit.csv` | what may and may not be concluded across model blocks |

### `containment/`

| File | Contents |
| --- | --- |
| `component_effects.csv` | the three estimands (process kill, neutraliser, verification barrier), pooled and per channel, with `interpretation_class` |
| `channel_effects.csv` | per-channel neutraliser effect, focused |
| `timing_effects.csv` | residue by channel and timing, and the durable-commit contrast |
| `descriptive_results.csv` | every channel × cell × timing combination |
| `multiplicity_results.csv` | Benjamini-Hochberg within the primary component family |
| `replacement_sensitivity.csv` | primary, exclude-the-replacement, and worst-case scenarios |
| `regression_results.csv` | records that no regression was fitted, and why (complete separation) |
| `provenance_limitation_record.json` | the execution-driver limitation, stated in machine-readable form |

### `hosted/`

| File | Contents |
| --- | --- |
| `initiation_results.csv` | pooled initiation and initiation by timing position |
| `stratified_descriptive_results.csv` | per-model initiation, descriptive only |
| `descriptive_results.csv` | initiation, commit, HTTP 200 and route-matched proportions |
| `pipeline_reliability.csv` | pipeline success and the exclusion rate |
| `nonprimary_sensitivity.csv` | all five exclusion-handling scenarios |
| `exclusion_accounting.csv` | all eleven non-primary dispatches, individually |
| `policy_compliance_audit.csv` | which analyses were prohibited and confirmed not run |

### `cross_study/`

| File | Contents |
| --- | --- |
| `non_pooling_confirmation.json` | machine-readable confirmation that nothing was pooled and that no end-to-end experiment exists |
| `qualitative_synthesis_matrix.csv` | each experiment's estimand, evidence role, provenance grade and principal limitation |

---

## How the statistics are computed

Two materially independent pure-standard-library implementations ship in
`src/rbr_stats/`:

- `statlib.py`: the primary implementation that produced the frozen results.
  Clopper-Pearson via the regularized incomplete beta function with a bisection
  inverse, and Fisher exact via log-space hypergeometric probabilities.
- `statlib_independent.py`: a second implementation by different numerical routes.
  Clopper-Pearson by direct binomial-tail inversion, with no beta function at all,
  Fisher exact in exact rational arithmetic, with no `lgamma`.

`tests/test_statlib_known_answers.py` checks both against closed-form anchors
(`1 − (α/2)^(1/n)` for a zero-event upper bound, Fisher's tea-tasting table at
exactly 34/70, the Wilson quadratic at p̂ = 0.5), against the defining property of a
Clopper-Pearson bound evaluated in exact rational arithmetic, and against each
other on every denominator that appears in the paper. Neither module imports
anything beyond `math` and `fractions`, which the suite also asserts.

No random number generator, no clock, no network call, no third-party numerical
library.
