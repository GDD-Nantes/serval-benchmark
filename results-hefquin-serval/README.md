# Results of HeFQUIN-serval (branch `hefquin-serval`)

HeFQUIN-serval is HeFQUIN's development version, its `main` at commit
[`eefe6c0`](https://github.com/LiUSemWeb/HeFQUIN/commit/eefe6c03188e8497699adc6a2e999ca800bee944) of 2026-12-05
(version 0.0.15-SNAPSHOT), run on the queries of the campaign of 2026-12 to see what the fixes made since HeFQUIN 0.0.14
change. It is not a release, so it is not part of the campaign nor of the paper, which use the latest release of every
engine on 2026-12-01 (`results/`).

## Setup

The setting of the campaign of 2026-12 (`results/SETUP.md`), with these differences:

- **Engine image:** `serval/engines:2026-12-05-hefquin-serval` (`sha256:f04ce87eff66c5c688ed10b5aa87e84fc241cb036bdf950ee55fd77246308e85`),
  the campaign's image `serval/engines:2026-12-01` plus HeFQUIN-serval (`engines/hefquin-serval/Dockerfile`,
  `engines/README.md`). The `REPORT.md` files name `serval/engines:2026-12-01`: they copy the description of the setting
  of `config/config.yaml`, which was corrected after these runs.
- **Repository:** branch `hefquin-serval` at commit `3c8f4f1`, in a separate worktree on the lab server, with its own output
  `output-hefquin-serval`. Its working directories are copies of the campaign's (queries, source assignments, reference
  answers), so HeFQUIN-serval runs the same queries and is judged against the same answers. The campaign's output was
  not written to.
- **Endpoint:** the same QLever indexes and proxy setting, restarted from the worktree, so that its proxy log and trace
  hold these runs only.
- **Runs:** HeFQUIN-serval alone, three repetitions, timeout 120 s, on 2026-12-05 (UTC): FedShop200 16:56–18:31
  (540 runs per repetition: iri, var-jou, var-uoj), LargeRDFBench 18:46–21:23 (96 runs per repetition: the queries as
  written, var-jou, var-uoj; the generated service-iri queries, which the campaign no longer reports, were not run).
  Evaluation, execution times, failures and traces as in the `Snakefile` (rules `evaluate` and `traces`, with
  `ENGINES=hefquin-serval`).
- **L4 not up to date.** These runs predate the correction of LargeRDFBench L4 (2026-12-06, `REGEX(STR(?country), …)`,
  `queries/README.md`). `main` has the correction, and so does this branch since `main` was merged into it. The L4
  rows of HeFQUIN-serval come from the former query: correct with 0 answers, judged against the former reference of
  0 rows. The campaign's L4 rows, in `results/`, come from the corrected query (397,204 answers). The rewritten
  references of C5, L5 and L6 change no outcome of the campaign, and HeFQUIN-serval times out on these three queries.

## Files

| File | Content |
|---|---|
| `fedshop200/r1`–`r3`, `largerdfbench/r1`–`r3` | the files of `results/` for HeFQUIN-serval alone: `results.csv`, `exec-times.csv`, `failures.csv`, `trace-runs.csv`, `REPORT.md` |
| `compare-fedshop200.md`, `compare-largerdfbench.md` | HeFQUIN-serval against the engines of the campaign, per formulation: outcomes, times, virtual best engine, the changes from HeFQUIN 0.0.14 query by query, and why HeFQUIN-serval fails (`scripts/compare_hefquin_serval.py results results-hefquin-serval FED`) |

The reference answers are those of the campaign (`results/*/truth/`).

## Explore

The explorer with the nine engines, from `results/` and this directory:

    python3 scripts/merge_results.py output-hefquin-serval/merged results results-hefquin-serval
    python3 scripts/explore.py --output output-hefquin-serval/merged --to output-hefquin-serval/merged/explore

then open `output-hefquin-serval/merged/explore/index.html`.

## Outcome

Correct answers of the median run of three, HeFQUIN 0.0.14 (campaign) and HeFQUIN-serval:

| Federation | Formulation | HeFQUIN 0.0.14 | HeFQUIN-serval |
|---|---|---|---|
| FedShop200 | iri | 140 / 180 | 160 / 180 |
| | var-jou | 50 / 180 | 151 / 180 |
| | var-uoj | 109 / 180 | 150 / 180 |
| LargeRDFBench | iri (as written) | 28 / 32 | 29 / 32 |
| | var-jou | 0 / 32 | 21 / 32 |
| | var-uoj | 20 / 32 | 21 / 32 |
| **Total** | | **347 / 636** | **532 / 636** |

- **Fixed:** FedShop200 q02 and q11 (wrong in iri); 101 var-jou and 41 var-uoj queries that failed with an error;
  LargeRDFBench L2 (wrong) and 21 var-jou queries.
- **Still failing:**
  - FedShop200: q04 and q05 return duplicate rows under `SELECT DISTINCT` (wrong); q07 fails in every formulation;
    qe15b var-uoj ends with a `StackOverflowError`.
  - LargeRDFBench: C5, L5 and L6 (theta joins) time out; the 8 queries with an `OPTIONAL` (C1–C4, C7–C9, S14) fail in
    var-jou (a `SERVICE` clause with a variable as service node, inside the `OPTIONAL`) and in var-uoj (a `VALUES`
    variable mentioned outside its `SERVICE` clause), as in 0.0.14 for var-uoj.
- **Time:** on the queries that both versions answer correctly, HeFQUIN-serval's median ratio to 0.0.14 is 0.72–0.85.
