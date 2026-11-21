# Results of the paper

The results that the SERVAL paper reports come from a replay of the whole benchmark from this repository, on the lab
server, from the download of the data to the summary, with `snakemake` (README, steps 1 to 6): LargeRDFBench from
2026-11-13 00:05 to 16:13 UTC (three repetitions), FedShop200 r1 from 2026-11-13 17:59 to 2026-11-14 02:48 UTC,
at commit `f5b39fb`; then FedShop200 q07 at `9cf701f` (2026-11-14 10:13-10:54 UTC: its 270 runs added to
`fedshop200/r1`, the other runs unchanged), the motivating example at `7e0809b` (`snakemake -c1 motivation`,
10:55-11:21 UTC), and FedShop200 r2 and r3 at `9c6adba` (2026-11-20 15:14 to 2026-11-21 09:42 UTC, `repetitions: 3`;
r1 and the reference answers unchanged). Engine image `serval/engines:2026-11-12`; endpoint QLever `a96c6ce` with the SERVAL proxy (cap 8).
`failures.csv` was written afterwards by `scripts/failures.py` from the standard error of the runs (2026-11-16).

The answers of the engines, the proxy logs, and the traces stay on the server; this directory holds, per federation:

| Directory | Files |
|---|---|
| `largerdfbench/r1`, `r2`, `r3`, `fedshop200/r1`, `r2`, `r3` | `results.csv` (outcome, process time, answers, calls, bytes of every run), `exec-times.csv` (execution time: first request to last answer), `failures.csv` (why each failed run failed), `trace-runs.csv` (per run, from the proxy's trace), `REPORT.md` |
| `largerdfbench/truth`, `fedshop200/truth` | `ground-truth.log` (the reference answers), `assignment.md` (the source assignments against the reference answers) |
| `largerdfbench/motivation-r1`, `-r2`, `-r3`, `motivation-truth`, `motivation-queries` | the motivating example: S6 with the source assignment of its authors, as written, GP-aware, and result-aware |
| `summary` | the summary of the replay over all repetitions (`scripts/summarize.py`, 2026-11-21): outcome tables, cases, traces, cactus plot |
| `traces` | the strategies of the engines in the trace sample (the r1 runs of LargeRDFBench, instance a of FedShop200), inferred from their requests (`scripts/infer_strategy.py features`, 2026-11-15; `traces/README.md`) |
| `data-stats` | per member of each federation: triples, subjects, predicates, objects, classes (`scripts/data_stats.py`; LargeRDFBench from its published table; `data-stats/README.md`) |

Explore them in `docs/index.html` (built by `python3 scripts/explore.py --output results --to docs`). In these runs,
Comunica (`comunica-dev`) addresses the members by path. The patched HeFQUIN (`hefquin-patched`), a local test build
and not a released engine, is in these results but neither in the paper nor in the explorer (`explore.py --all` shows
it).
