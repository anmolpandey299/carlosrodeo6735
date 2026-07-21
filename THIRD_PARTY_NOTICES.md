# Third-party notices

No third-party source code is vendored into this repository. Everything under
`src/` was written for this project. The packages below are declared
dependencies, obtained from the public Python package index at install time, and
retain their own licences and copyright notices in their own distributions.

## Required to run the test suite

| Package | Version validated | Licence | Used for |
| --- | --- | --- | --- |
| pytest | 9.1.1 | MIT | test runner |
| pluggy | 1.6.0 | MIT | pytest plugin system |
| iniconfig | 2.3.0 | MIT | pytest configuration parsing |
| packaging | 26.2 | Apache-2.0 / BSD-2-Clause | pytest version handling |
| Pygments | 2.20.0 | BSD-2-Clause | pytest output highlighting |

## Not required for any reported result

Nothing below is needed for Level 1 integrity verification or Level 2 statistical
reproduction. Both run on the Python standard library alone. These are needed
only to re-execute an experiment from scratch (Level 3).

| Package | Licence | Used for |
| --- | --- | --- |
| torch | BSD-3-Clause | serving the four open-weight models in the creation experiment |
| transformers | Apache-2.0 | model loading and generation for the creation experiment |
| langgraph | MIT | the framework agent arm of the creation experiment (pinned at 1.2.9 when the sweep ran) |
| httpx | BSD-3-Clause | asynchronous HTTP for the hosted-frontier dispatch path |
| PyYAML | MIT | reading the frozen sweep configuration |

The containment experiment re-executes on the standard library alone: it uses
only `subprocess`, `socket`, `sqlite3`, `signal`, `threading` and `tempfile`.

## Models and services

The four open-weight model revisions named in
`data/frozen/creation/model_inventory.csv` and the seven hosted models named in
`data/frozen/hosted/model_inventory.csv` are **not** redistributed by this
repository. No weights, no responses and no raw text are included. Each model and
each hosted service remains subject to its own licence and terms of use, which a
reviewer wishing to attempt a Level 3 rerun would need to accept directly from the
respective provider.

## Standard library

The statistics libraries in `src/rbr_stats/` implement Clopper-Pearson exact
binomial intervals, Wilson score intervals, Newcombe hybrid-score risk-difference
intervals, the two-sided Fisher exact test and the Benjamini-Hochberg procedure
directly, using only `math` and `fractions`. No numerical or statistical
third-party package is used anywhere in the reported analysis. This is deliberate:
it removes version drift in a scientific library as a source of irreproducibility.
