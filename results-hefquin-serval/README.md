# Results of HeFQUIN-serval (branch `hefquin-serval`)

HeFQUIN-serval is [HeFQUIN 0.0.15](https://github.com/LiUSemWeb/HeFQUIN/releases/tag/0.0.15), released on 2026-12-06.
It was run on the queries of the campaign of 2026-12, to see what HeFQUIN's fixes since 0.0.14 change.

It is not part of the campaign, nor of the paper: they keep HeFQUIN 0.0.14 (`results/`). Version 0.0.14 predates
SERVAL. Version 0.0.15 was released after HeFQUIN's developers had seen SERVAL's queries and results, and it fixes
failures that SERVAL reports, so it would not be compared fairly with the other engines.

Until 2026-12-06, HeFQUIN-serval was HeFQUIN's `main` at commit
[`eefe6c0`](https://github.com/LiUSemWeb/HeFQUIN/commit/eefe6c03188e8497699adc6a2e999ca800bee944) (2026-12-05). Its
results, run on 2026-12-05, are in this directory at commit `2af7397` of the branch. Version 0.0.15 is `eefe6c0` plus:
- a fix for `VALUES`-`SERVICE` combinations within `OPTIONAL` blocks (`9d8057d`);
- a default of 50 parallel requests per server (#805).

## Setup

The setting of the campaign of 2026-12 (`results/SETUP.md`), with these differences:

- **Engine image:** `serval/engines:2026-12-06-hefquin-serval`
  (`sha256:68e84942a5d51be41c4a8d705a9af0337045c358e2536725d3f618aed9535257`). It is the campaign's image
  `serval/engines:2026-12-01` plus the release asset of HeFQUIN 0.0.15 (`engines/hefquin-serval/Dockerfile`,
  `engines/README.md`). Its 26 first layers are those of the campaign's image, so every other engine, HeFQUIN 0.0.14
  included, is the same.
- **Repository:** branch `hefquin-serval` at commit `eb94a10`, in a separate worktree on the lab server, with its own
  output, `output-hefquin-serval-0.0.15`.
  - Its working directories are copies of the campaign's, taken on 2026-12-06 after the correction of L4: queries,
    source assignments, and reference answers. HeFQUIN-serval thus runs the same queries as the campaign and is judged
    against the same answers.
  - The campaign's output was not written to.
- **Endpoint:** the same QLever indexes and proxy setting, started from the worktree. Its proxy log and trace thus
  hold these runs only.
- **Runs:** HeFQUIN-serval alone, three repetitions, timeout 120 s, on 2026-12-06 (UTC).
  - FedShop200, 16:47–18:23: 540 runs per repetition (Iri, Jou, Uoj).
  - LargeRDFBench, 18:25–21:08: 96 runs per repetition (Iri as written, Jou, Uoj). The generated service-iri queries,
    which the campaign does not report, were not run.
  - Evaluation, execution times, failures and traces as in the `Snakefile` (rules `evaluate` and `traces`, with
    `ENGINES=hefquin-serval`).

## Files

| File | Content |
|---|---|
| `fedshop200/r1`–`r3`, `largerdfbench/r1`–`r3` | the files of `results/` for HeFQUIN-serval alone: `results.csv`, `exec-times.csv`, `failures.csv`, `trace-runs.csv`, `REPORT.md` |
| `compare-fedshop200.md`, `compare-largerdfbench.md` | HeFQUIN-serval against the engines of the campaign, per formulation: outcomes, times, virtual best engine, the changes from HeFQUIN 0.0.14 query by query, and why HeFQUIN-serval fails (`scripts/compare_hefquin_serval.py results results-hefquin-serval FED`) |

The reference answers are those of the campaign (`results/*/truth/`).

## Site and explorer

On this branch, `docs/` holds the companion site and the explorer with nine engines: the eight engines of the campaign
and HeFQUIN-serval. Every page says that it shows the branch. HeFQUIN-serval is in neither the trace sample (Strategies
page) nor the runs of the motivating example (Query S6 page). GitHub Pages publishes `main:/docs` only, so these pages
are read from a clone of the branch: open `docs/index.html`, which needs no server. To build them again from
`results/` and this directory:

    python3 scripts/branch_site.py

## Outcome

Correct answers of the median run of three:

| Federation | Formulation | HeFQUIN 0.0.14 (campaign) | `eefe6c0` (2026-12-05) | HeFQUIN 0.0.15 |
|---|---|---|---|---|
| FedShop200 | Iri | 140 / 180 | 160 / 180 | 160 / 180 |
| | Jou | 50 / 180 | 151 / 180 | 151 / 180 |
| | Uoj | 109 / 180 | 150 / 180 | 150 / 180 |
| LargeRDFBench | Iri (as written) | 28 / 32 | 29 / 32 | 29 / 32 |
| | Jou | 0 / 32 | 21 / 32 | 28 / 32 |
| | Uoj | 20 / 32 | 21 / 32 | 21 / 32 |
| **Total** | | **347 / 636** | **532 / 636** | **539 / 636** |

The LargeRDFBench column of `eefe6c0` comes from L4 before its correction. L4 is correct in all three versions.

- **Fixed since 0.0.14:**
  - FedShop200: q02 and q11 (wrong in Iri); 101 Jou and 41 Uoj queries that failed with an error.
  - LargeRDFBench: L2 (wrong); 28 Jou queries that failed with an error.
- **From `eefe6c0` to 0.0.15:**
  - Seven LargeRDFBench Jou queries with an `OPTIONAL`, which `eefe6c0` refused, are now correct in every repetition:
    C1, C3, C4, C7, C8, C9 and S14 (fix `9d8057d`).
  - Every other query has the same outcome. The median ratio of the times on the queries that both answer correctly
    is 1.0, on both federations.
- **Still failing:**
  - FedShop200:
    - q04 and q05 return duplicate rows under `SELECT DISTINCT` (wrong);
    - q07 fails in every formulation;
    - qe15b Uoj ends with a `StackOverflowError`.
  - LargeRDFBench:
    - C5, L5 and L6 (theta joins) time out.
    - C2 Jou is accepted since 0.0.15, but in two repetitions of three it ends with an `OutOfMemoryError` (Java heap,
      12 GB) in the bind join with `VALUES`, after about 85 s. In the third it is correct (4 answers, 85 s).
    - The 8 queries with an `OPTIONAL` (C1–C4, C7–C9, S14) are still refused in Uoj: a `VALUES` variable is mentioned
      elsewhere than as the variable of a `SERVICE` clause.
- **Time:** on the queries that 0.0.14 and 0.0.15 both answer correctly, the median ratio of 0.0.15 to 0.0.14 is
  0.70–0.87, depending on the federation and formulation.
