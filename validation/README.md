# Validation

Published dynamic-column-breakthrough data, and the code that runs this simulator on the same cases and
compares the two. The comparison itself is generated: [VALIDATION.md](VALIDATION.md).

```
validation/
  cases.json          one entry per paper: citation, DOI, licence, system, findings, show
  tolerances.json     regression bound for every comparison (generated, reviewed by hand)
  run_validation.py   runs the cases, checks the bounds, writes summary.json, VALIDATION.md, figures/
  lib.py              shared helpers: data reading, front crossings, NRMSE/RMSE, comparison records, plot style
  cases/<id>.py       builds the case from the paper's inputs; run() -> {'comparisons': [...], 'figures': [...]}
  data/<id>/          the paper's data as CSV ('#' header names source and copyright) + README (provenance, inputs)
  figures/            generated: paper layout, solid = app, open circles = experiment, dashed = paper's model
```

**Data and copyright.** The data in `data/` stay in this private repository: they are not distributed with the app, its builds or the public repository. Copyright in the published figures and supporting data has not been cleared and no decision on sharing them has been taken. What is shared is the list of papers the engine is validated against and the results of the comparison (the tables and figures generated here).

## Protocol

1. Every model input comes from the paper (tables, SI, or the first author's thesis where the paper points
   there). Anything assumed is named in the case's data README.
2. The data are the paper's: digitised from its figures (vector extraction where the PDF allows), or taken
   from its supporting information. Each CSV header names the figure, the method and states that the data
   belong to the paper's authors and publisher.
3. Each comparison names what it is **against**: `experiment` (the measurements) or `paper model` (the
   authors' own simulation of the same run). Agreement with the paper's model checks the implementation;
   agreement with the experiment checks the physics both models leave out.
4. The adsorbed amount comes first: where the paper reports a loading (from its breakthrough mass balance or
   its equilibrium data), the app's change in bed-averaged adsorbed loading over the run (solid phase only,
   gas hold-up excluded) is compared with it before any curve. A front that is off while the loading agrees
   points at the bed (mass, voidage), not the isotherm.
5. Metrics: NRMSE of an outlet curve at the reference points, divided by the feed mole fraction (or feed
   flow); RMSE of a temperature in K; relative error (simulated / reference - 1) of a front time or a
   loading; difference (simulated - reference) of a peak temperature or a plateau.
6. A tolerance is a **regression bound**, not a pass mark: the error recorded when the case was reviewed,
   x 1.2 rounded up. Any engine change that moves a result outside it fails the run and has to be
   explained, then the bound re-recorded. A large bound records a large disagreement that the case's
   findings explain.
7. `show: false` cases (Haghpanah 2013, the code-to-code check of the model) run and are bounded but are
   not listed in VALIDATION.md.

## Running

From the repository root, with the app's Python environment (numpy, scipy, sksundae) and matplotlib:

```
python validation/run_validation.py                       # all cases, about 15 min
python validation/run_validation.py ward2022              # one case; summary keeps the others
python validation/run_validation.py --update-tolerances   # re-record every bound after a reviewed change
```

Exit status 1 if any comparison is outside its bound or has none.

## Adding a case

1. `data/<id>/`: the CSVs with the '#' provenance header, and a README with the citation, licence, how the
   data were read and the paper-to-app input table.
2. `cases/<id>.py` with `run(n_grid=None)` returning `lib.comparison(...)` records and the figure paths.
3. An entry in `cases.json`; then `python validation/run_validation.py <id> --update-tolerances` and review
   the new bounds and the figure before committing.
