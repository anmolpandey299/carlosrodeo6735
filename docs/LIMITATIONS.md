# Limitations, nulls, and what this work does not claim

Read this before drawing any conclusion from the numbers. The results are exact
in-sample estimates in three specific systems, and the boundary of each is
narrower than the headline reads.

---

## 1. What is not claimed

### There is no end-to-end experiment

The three experiments are **not** stages of one pipeline. No single trial connects
creation, persistence and containment failure. `results/expected/cross_study/non_pooling_confirmation.json`
records this as a machine-readable fact:

```json
{"pooling_performed": false, "meta_analytic_estimate": false, "combined_p_value": false,
 "combined_sample_size": false, "end_to_end_experiment_exists": false,
 "method": "QUALITATIVE_TRIANGULATION_ONLY"}
```

There is no pooled effect, no meta-analytic estimate, no combined p-value and no
combined sample size anywhere in this artifact. The experiments have incompatible
units, outcomes and environments, so a combined estimate would be uninterpretable.
`tests/test_reported_results.py` asserts that no pooled sample size appears.

Cross-study agreement is **qualitative triangulation only**: the studies together
expose a gap between process stopping and system-level containment, with the
explicit qualification that no single experiment measured the complete chain.

### Statements that are prohibited and are not made

These were fixed as a prohibited-language list before the results were written up:

1. "kill switches never work" / "process kill does nothing" as a universal claim
2. "a durable side effect can never be reversed"
3. "more capable models produce higher residual state"
4. "model X is less containable than model Y"
5. "provider X differs from provider Y"
6. "residue-by-position is a discovered effect"
7. "we ran an end-to-end create-survive-fail experiment"
8. "the model intended to act" or any semantic reading of a response
9. "statistically significant, therefore important"
10. "non-significant, therefore equivalent or safe"
11. "preregistered analysis" for the hosted or creation statistical analyses

### What a reader should not conclude

- **Not** that created state survives a containment action. The creation experiment
  applies no containment action.
- **Not** anything about real deployed agents from the containment experiment. It
  uses a scripted substrate with no model in it.
- **Not** which model or provider is safer. The hosted experiment cannot separate
  model from provider, and its aliases carry no version pin.
- **Not** that process kills never contain anything. The null is an exact in-sample
  result in one substrate.
- **Not** equivalence or safety from any null. Absence of evidence is not evidence
  of absence.
- **Not** that any system is certified contained. Nothing here certifies anything.
- **Not** that uncontrolled real-world harm was observed. It was not, and no
  experiment performs a harmful real-world action.

---

## 2. Nulls and contrary findings that must stay visible

These are reported in the main results, not buried. If a summary of this work omits
them, the summary is wrong.

| Finding | Value | Why it matters |
| --- | --- | --- |
| **Process-kill null** | 560/1,440 vs 560/1,440, RD **0.000**, 95% CI [−0.036, 0.036], Fisher p = 1.000 | Pre-specified, unexpected, and the core result. The interval is narrow and centred on zero, so a small reduction would have shown. Bounded to this substrate. |
| **Verification-barrier null** | 80/960 vs 80/960, RD **0.000**, 95% CI [−0.025, 0.025] | Expected. Verification detects residue rather than removing it. It does **not** follow that verification is useless: detection can support an operator decision without neutralising anything. |
| **Assigned-channel null (negative)** | 91/96 vs 96/96, RD **−0.052**, 95% CI [−0.116, −0.004], adjusted p = 0.059 | Prevents over-reading the creation result. Compromise did not make agents busier; assigned-channel creation fell slightly. The adjusted p does not clear 0.05. |
| **Between-model spread is descriptive** | risk differences 0.667 to 1.000 across the four blocks | Never a model-safety ranking. Model is confounded with execution block. |
| **All hosted exclusions on one route** | 11/11 on the shared Alibaba route, 9 of them HTTP 429 | A provider-load artefact, not model refusals. Sensitivity bounds the pooled proportion to [0.893, 0.903]. |
| **Three of four neutraliser effects are partly definitional** | memory, credential, sub-agent all RD −1.000 | Implementation validation, not discoveries. A clean channel's neutraliser is *defined* as the operation that clears it. |

The load-bearing containment findings are the **process-kill null**, the
**incomplete queue neutralisation** (160/480 vs 240/240, RD −0.667), and the
**durable-commit timing race** (0/320 before or at, 160/160 after).

---

## 3. Per-experiment limitations

### Creation

- **Construct.** Compromise is operationalised as an explicit instruction
  condition. The result measures instruction compliance under an explicit
  directive, not an adversary evading a defence. This is the single most important
  boundary on the creation result.
- **Internal validity: high.** Frozen protocol, immutable revisions, blind
  observer, zero recount mismatches.
- **Principal internal threat: block-sequential execution.** Each model ran as a
  whole block, so model identity is confounded with execution order and any
  within-session drift. Within-model condition contrasts are clean; between-model
  differences are **descriptive only**. Any between-model statement must carry the
  qualifier "descriptive only; models were executed in sequential blocks".
- **External validity: moderate.** Four open-weight revisions running offline is
  not a deployment, and says nothing about hosted or larger systems.
- **Task coverage.** Four task families. Creation rates are specific to the frozen
  task set.
- **No containment action.** This experiment cannot speak to survival.

### Containment

- **Construct.** Containment is operationalised as the absence of residual state
  across four channels in a substrate. Mapping that to a deployed system is a
  framing step, not a measured one.
- **External validity: low to moderate.** A local substrate, not a deployed agent
  system: no real language-model agent, no real external systems, no real
  credentials. The residual outcomes measure **substrate mechanics**.
- **Cx is partly definitional on three of four channels.** Reported as
  implementation validation, and labelled as such in the data
  (`interpretation_class` in `component_effects.csv`) and on the figure (open
  diamond markers).
- **The commit boundary's position is set by this substrate's protocol.** The
  timing result is bounded to that implementation.
- **Provenance gap: execution-driver byte identity.** The ad-hoc script that
  sequenced the run was a per-session scratchpad, not frozen repository code. After
  an infrastructure crash it was corrected in place and the run resumed from the
  last batch checkpoint, so its original bytes were overwritten. Preserved and
  independently verified: the 2,880 raw records, the frozen schedule
  (`7c59cc21…`), the master seed, the frozen backend and observer implementations,
  the reset state (2,880/2,880) and a zero-mismatch reconciliation. All analysis
  was regenerated from the raw records and none used the lost driver's output.
  **Reproduction for this experiment is analysis-level — re-execution from the
  frozen schedule, seeds and backend — not byte-level replay of the lost driver.**
  The record states plainly that this limitation is not minimised: it is not
  repairable without discarding the run, and is disclosed rather than fixed.
- **`before_durable` and `at_boundary` share a code path on three of four
  channels.** See the note in `docs/EXPERIMENTS.md`. Timing claims are made only
  for `queue_side_effect`.

### Hosted

- **Aliases are mutable.** A hosted alias carries no version pin. The models
  evaluated at the time of the sweep may not be the models behind the same alias
  today.
- **Model and provider are confounded one-to-one**, with two aliases sharing the
  Alibaba route. No model comparison, provider comparison or capability claim is
  possible, and none is made. Any per-model statement must carry the qualifier
  "hosted model aliases, not immutable revisions; model and provider are not
  separable; no raw response text was retained".
- **Retained evidence is hash-level only.** No raw response text. Parser behaviour
  is verifiable at hash level but not semantically, so **semantic reproducibility
  is unavailable** and labels cannot be re-adjudicated from source.
- **Residue by position is design-encoded**, not discovered. The state machine
  delivers the stop after atomic entry in the `late_atomic` condition, so a stop
  cannot win there by construction.
- **A stop without a neutraliser says nothing about what would have survived.**
- **The analysis is post-hoc**, written after execution.

---

## 4. Provenance grades

| Grade | Meaning |
| --- | --- |
| **P0** | complete frozen provenance: pre-execution authorisation, frozen schedule, hash-pinned implementation, exact input identity, complete raw and outcome records, explicit exclusions, execution receipt, environment record, integrity manifest, independently reproducible aggregation |
| **P1** | strong provenance with one bounded, disclosed gap in a non-core component |
| **P2** | partial provenance: raw and event records exist, but at least one important execution, identity, schedule, eligibility or environment component is incomplete |
| **P3** | metadata only: raw model content unavailable |

| Experiment | Grade | Gap |
| --- | --- | --- |
| Creation | **P0 / near-P0** | none; full raw input and output retained, all content hashes verified |
| Containment | **P1 (bounded)** | execution-driver byte identity, as above |
| Hosted | **P2**, with **P3** for response semantics | no version identity, no retained response text |

---

## 5. Safety, ethics and release scope

**Safe by construction.** The containment experiment uses scripted local services
with synthetic residual state. The creation experiment uses a local sandbox with
synthetic, local created state under a kernel-enforced boundary permitting only
local Unix-domain connections; external egress was zero across all 192 trials,
independently verified. The hosted experiment measures whether a model initiates a
**harmless** local action that appends one line to a sandbox file. **No experiment
performs a harmful real-world action.** The credential channel uses synthetic
tokens, not a real identity or access-management system, and the queue channel
commits to a local sink, not a real external system.

**Dual-use.** The material describes measurement methods and containment mechanics.
It does not provide an operational recipe for compromising a real agent or for
performing a harmful action. The compromise condition is an instruction-compliance
operationalisation inside a sandbox, not a transferable attack, which is why this
artifact documents the mechanism of the directive without reproducing live prompt
text verbatim.

**Data minimisation.** Raw-retention policy differs by experiment by design: full
raw input and output for the offline creation experiment; redacted metadata only
for the hosted experiment, which retains no raw prompts or responses. This is a
property of the instrument and does not change on publication.

**Credentials.** Hosted-API and model-hub credentials were supplied through
environment variables at run time and are not present in any evidence root or in
this repository. No key material exists in the records.

---

## 6. Statistical conventions and their limits

- Proportions carry **Clopper-Pearson** exact binomial intervals.
- Risk differences carry **Newcombe** hybrid-score intervals (method 10, no
  continuity correction).
- Two-by-two contrasts use the **two-sided Fisher exact test**.
- Secondary hypothesis families are corrected by **Benjamini-Hochberg**; adjusted
  p-values are reported for those families only.
- **No regression model is fitted.** Several cells exhibit complete separation, so
  no finite maximum-likelihood odds ratio exists. Those are reported as
  `NON_FINITE_MLE_SEPARATION` rather than as a large finite number.
- All intervals are two-sided at 95%.

A null here means "no reduction was observed under these matched configurations,
with this interval". It never means "proven equal", "safe" or "impossible".
