# Results of the paper

The results that the SERVAL paper reports come from the campaign of 2026-12: the whole benchmark run from this
repository, at commit `2e9e338`, on the lab server, between 2026-12-01 and 2026-12-03, with `snakemake` (README, steps
1 to 6), with the latest release of every engine and of the endpoint on 2026-12-01. **[`SETUP.md`](SETUP.md) records
the exact setup of this campaign**: the machine, the data and image digests, the version of every engine, the command
of every component, when each step ran, and the deviations (the disk of the server filled up on 2026-12-02; the runs
hit were done again; L4 of LargeRDFBench, corrected, was run again on 2026-12-06).

The answers of the engines, the proxy logs, and the traces stay on the server; this directory holds, per federation:

| Directory | Files |
|---|---|
| `largerdfbench/r1`, `r2`, `r3`, `fedshop200/r1`, `r2`, `r3` | `results.csv` (outcome, process time, answers, calls, bytes of every run), `exec-times.csv` (execution time: first request to last answer), `failures.csv` (why each failed run failed), `trace-runs.csv` (per run, from the proxy's trace), `REPORT.md` |
| `largerdfbench/truth`, `fedshop200/truth` | `reference.tar.xz` (the reference answers, one file per query: its iri query with `SERVICE` as `GRAPH`, in the SPARQL JSON results format; [README](../README.md#reference-answers)); `ground-truth.log` (their number of rows; FedShop200 since 2026-12-04, also the flat versions); `blank-nodes.md`; `assignment.md` (whether the federated queries have the answers of the original ones: `SERVICE` as `GRAPH` against the flat versions; FedShop200: the campaign's check; LargeRDFBench: the check of 2026-11-30, `formulations-qlever.md` and `formulations-virtuoso.md`) |
| `largerdfbench/motivation-r1`, `-r2`, `-r3`, `motivation-truth` | the motivating example: S6 with the source assignment of its authors as var-jou and var-uoj queries (`queries/largerdfbench/motivation/`); `motivation-truth/reference.tar.xz`: its reference answers (S6 as written with `SERVICE` as `GRAPH`, 11 rows) |
| `summary` | the summary over the three repetitions (`scripts/summarize.py`): outcome tables, the median run of every query and engine (`cases.csv`), traces, cactus plot |
| `traces` | the strategies of the engines in the trace sample, inferred from their requests (`scripts/infer_strategy.py features`, 2026-12-04, campaign of 2026-12; `traces/README.md`) |
| `data-stats` | per member of each federation: triples, subjects, predicates, objects, classes (`scripts/data_stats.py`; LargeRDFBench from its published table; `data-stats/README.md`) |

In the `engine` column of these files, FeDivers-exec has its key in `config/config.yaml`, `fedx-modified`; the pages,
the explorer, and `scripts/rerun.py` call it `fedivers-exec`.

**Workloads.** LargeRDFBench: its 32 queries as written by its authors (form `svc`), which are its iri
workload, and the var-jou and var-uoj queries generated from them; FedShop200: iri, var-jou and
var-uoj. The per-repetition files of LargeRDFBench also hold the runs of its generated `service-iri` queries
(form `pure`), the queries as written up to braces and blanks, with the same outcomes; the summary, the explorer and
the site leave them out (`config/config.yaml`, `SETUP.md`).

Explore them in `docs/index.html` (built by `python3 scripts/explore.py --output results --to docs --site
site/index.html`) and in the companion site `docs/site/` (`python3 scripts/site.py`).

**The campaign of 2026-11** (earlier releases, LargeRDFBench as the 24 queries of FeDivers with their exact source
assignment, Comunica's development version, and a patched HeFQUIN) is in the history of this repository: `results/`
at commit `2e9e338`.
