# Post-acceptance release checklist

This repository is the double-anonymous review copy. Everything in it that would
identify the authors, their institution, or their accounts has been removed. This
file records what must be **added back** once the paper is accepted and the
anonymity requirement lifts.

Every value below is a placeholder. No real identifying information appears in
this file or anywhere else in this repository.

---

## 1. Replace the licence

`LICENSE` currently contains the review-scoped Anonymous Peer-Review Evaluation
Licence. Replace it with a permanent open-source licence naming the real copyright
holders.

    Copyright (c) <YEAR> <AUTHOR NAMES OR INSTITUTION>
    <CHOSEN LICENCE: e.g. MIT, Apache-2.0, BSD-3-Clause>

Decide separately whether code and data carry the same licence. A common split is
a permissive code licence plus CC-BY-4.0 for the frozen data. Update
`pyproject.toml` (`license`, `authors`) to match.

**This decision has not been made and cannot be made anonymously.** See the
explanation in `LICENSE`.

## 2. Add the citation file

Create `CITATION.cff` at the repository root:

```yaml
cff-version: 1.2.0
title: "Stopping Is Not Containing: Measuring Post-Stop Residual State in AI-Agent Systems"
message: "If you use this artifact, please cite the paper."
type: software
authors:
  - family-names: <FAMILY NAME>
    given-names: <GIVEN NAME>
    orcid: "https://orcid.org/<ORCID>"
    affiliation: <INSTITUTION>
  # ... one block per author, in the paper's author order
version: 1.0.0
date-released: <YYYY-MM-DD>
license: <CHOSEN LICENCE>
repository-code: "https://github.com/<ORG-OR-USER>/<PUBLIC-REPO-NAME>"
doi: <ARTIFACT DOI>
preferred-citation:
  type: conference-paper
  title: "Stopping Is Not Containing: Measuring Post-Stop Residual State in AI-Agent Systems"
  authors:
    - family-names: <FAMILY NAME>
      given-names: <GIVEN NAME>
  collection-title: <PROCEEDINGS TITLE>
  conference:
    name: <VENUE NAME>
  year: <YEAR>
  publisher:
    name: <PUBLISHER>
  doi: <PAPER DOI>
  start: <FIRST PAGE>
  end: <LAST PAGE>
```

## 3. Publish the code repository

| Field | Placeholder |
| --- | --- |
| Public repository URL | `https://github.com/<ORG-OR-USER>/<PUBLIC-REPO-NAME>` |
| Release tag | `v1.0.0` |
| Archival DOI for the code | `<ZENODO OR FIGSHARE DOI>` |

Add the URL and DOI to `README.md` and to the paper's artifact-availability
statement.

## 4. Publish the complete archival dataset

This review artifact contains the frozen records needed to reproduce every result
reported in the paper. The complete archival dataset, comprising full raw per-trial
records, per-step event logs and the per-attempt records behind the hosted evaluation, is
larger and is released separately.

| Field | Placeholder |
| --- | --- |
| Persistent data host | `<PERSISTENT PUBLIC DATA HOST>` |
| Dataset URL | `<DATASET URL>` |
| Dataset DOI | `<DATASET DOI>` |
| Dataset licence | `<DATASET LICENCE>` |
| Dataset version / revision | `<VERSION>` |

Then update `data/README.md`, replacing the "withheld during review" note with the
concrete citation, and add a download command.

**Data-minimisation policy carries over unchanged.** The hosted evaluation retains
no raw response text. That is a design property of the instrument, not a review-
period restriction, and it does not change on publication. State it explicitly in
the dataset description so users are not left expecting response text.

## 5. Restore de-anonymised metadata

| Item | Where | Placeholder |
| --- | --- | --- |
| Author list and order | `CITATION.cff`, `pyproject.toml`, `README.md` | `<AUTHORS>` |
| Affiliations | `CITATION.cff` | `<INSTITUTIONS>` |
| Corresponding author contact | `README.md` | `<CONTACT>` |
| Funding and grant numbers | `README.md` acknowledgements | `<FUNDER>`, `<GRANT NUMBER>` |
| Acknowledgements | `README.md` | `<ACKNOWLEDGEMENTS>` |
| Ethics or governance approval reference | `docs/LIMITATIONS.md` | `<APPROVAL REFERENCE>` |
| Compute-provider acknowledgement | `README.md` | `<PROVIDER>` |

## 6. Update the paper

Replace the anonymised artifact pointer in the paper with:

    Artifact: <PUBLIC REPOSITORY URL>, archived at <CODE DOI>.
    Data: <DATASET URL>, archived at <DATASET DOI>.

## 7. Re-run the release checks after de-anonymising

The anonymity tests in `tests/test_anonymity_and_portability.py` are written
against the review copy and will fail once real names are added. That is expected.
Before publishing:

1. Run `python scripts/verify_results.py`. All checks must still pass.
2. Run `python scripts/reproduce_all.py --mode statistics`. All tables must still
   reproduce byte-identically.
3. Run `python -m pytest tests/ --deselect tests/test_anonymity_and_portability.py`.
   Everything else must still pass.
4. Regenerate `data/manifests/SHA256SUMS` only if a frozen file legitimately
   changed. It should not change.
5. Re-run a secret scan on the public repository before the first push.

## 8. Do not carry over

- The review-scoped licence.
- Any reference to the anonymising mirror service used during review.
- This file itself, once every item above is done.
