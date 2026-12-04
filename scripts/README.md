# Scripts

Python 3.8 or later; the settings and paths come from `config/config.yaml` (through `common.py`). The `Snakefile` calls
the scripts of each step; they can also be run by hand, in the order of the main `README.md`. Each script prints its usage
with `-h` or without arguments.

## The steps, in order

| Step (README) | Script | Snakemake rule | What it does | Writes |
|---|---|---|---|---|
| 1 | `images.py` | – | loads the engine image from its archive, and the QLever and Virtuoso images | Docker images |
| 1 | `../engines/clients.py setup\|start\|stop` | `run` (start, for `qlever` and `virtuoso`) | QLever and Virtuoso as SPARQL engines without data: a one-triple index, an empty database, the grants that Virtuoso needs to execute `SERVICE` | `serval-data/clients/` |
| 2 | `index.py download FED` | `download` | downloads the archive of a federation from Zenodo, checked by MD5 | `serval-data/download/` |
| 3 | `index.py build FED` | `index` | builds the QLever index from the archive, every member a named graph | `serval-data/qlever/FED/` |
| – | `index.py build FED --backend virtuoso` | – | builds a Virtuoso 7.2.17 database of the same archive and graphs (`virtuoso.py`), every member's triples checked against the QLever endpoint (`results/data-stats/`) | `serval-data/virtuoso/FED/` |
| 4, 5 | `endpoint.py start\|stop\|restart\|status\|check FED [--backend qlever\|virtuoso]` | – (`check` before each step that needs the endpoint) | the backend (QLever by default, or Virtuoso: one at a time, `endpoint/README.md`) and the SERVAL proxy (`endpoint/serval_proxy.py`) on the endpoint's cores; `start` also reads the index once and runs `endpoint/check_endpoint.py` (no added delay, no refused call) | `output/FED/endpoint/proxy.log`, `trace.jsonl` |
| 4, 5 | `workdir.py FED NAME` | `workdir` | a working directory: the queries of the federation's workloads as `<query>-<form>.rq` (forms `svc`, `pure`, `jou`, `uoj`), their copy with the members addressed by path for Comunica, and a link to the reference answers; NAME `motivation-…`: the queries of `queries/FED/motivation/` (rules `motivation_truth`, `motivation`) | `output/FED/{truth,r1,r2,…}/queries/`, `queries-paths/`, `reference` |
| 4, 5 | `ground_truth.py` | `truth` | the reference answers: the flat version of every query (no `SERVICE`, no `VALUES` binding a service variable, no `GRAPH`) evaluated by the endpoint over the union of the members, with and without `LIMIT`; for an iri query, a copy of the files of the var-jou query it is unfolded from | `output/FED/truth/reference/` |
| 4, 5 | `check_assignment.py FED` | `check_assignment` (optional) | each iri query and each query as written, with `SERVICE` replaced by `GRAPH` on the same members, against the reference answers: the source assignment loses no answer | `output/FED/truth/assignment.md` |
| 4, 5 | `run_engines.py WORKDIR FED ENGINE…` | `run` | the runs: one engine at a time, each query once, each client engine in a fresh container, after the endpoint is idle (restarted once if it stays busy), with a timeout | `output/FED/rN/runs/` (`runs.csv`, answers, standard error) |
| 4, 5 | `evaluate.py` | `evaluate` | the outcome of every run (correct, wrong, error, timeout) against the reference answers, and its requests and bytes from the proxy log | `output/FED/rN/REPORT.md`, `results.csv` |
| 4, 5 | `exec_times.py LOGDIR WORKDIR…` | `evaluate` | the execution time of every run, from the engine's first request to its last answer (without start-up and exit) | `output/FED/rN/exec-times.csv` |
| 4, 5 | `failures.py WORKDIR…` | `evaluate` | why each failed run failed: the engine's message (from its standard error, without runtime noise and local paths) and, for wrong answers, how they differ from the reference answers (with the functions of `evaluate.py`) | `output/FED/rN/failures.csv` |
| 4, 5 | `trace_metrics.py runs\|summary` | `traces` | per run, from the proxy's trace: data requests, probes, repeated requests, the endpoint's work, waits for the proxy's cap, bytes per answer | `output/FED/rN/trace-runs.csv` |
| 6 | `summarize.py` | `summary` | the median run of the repetitions of each query, outcome tables, the cactus plot, the trace metrics of both federations | `output/summary/` |
| 6 | `explore.py [--output DIR] [--to DIR] [--exclude ENGINE] [--all] [--site HREF]` | `summary` | the interactive explorer of the results (with `explore.js`, `explore.css`): every query of every engine (the patched HeFQUIN, a local test build, only with `--all`), its failures and its query; `--output results --to docs` builds that of the paper | `output/summary/explore/` |
| 6 | `site.py [--results DIR] [--to DIR]` | – | the companion site of the results, from `results/`: outcome tables, per-query and per-instance tables with their CSV files, cactus plots of time, calls and data, the strategies of the engines, query S6, the exact setup of the experiment (`results/SETUP.md`), and the protocol; the eight released engines; checks its pages against `results/summary/` and every link | `docs/site/` |

## Queries

| Script | What it does |
|---|---|
| `generate_queries.py [--fedivers DIR] [--lrb-file FILE] [--write]` | regenerates `queries/` from its sources (the FeDivers experiments at commit d3bca618, fetched with git; the LargeRDFBench authors' file) and compares the result with `queries/` (rule `check_queries`) |
| `normalize_queries.py` | `SERVICE SILENT` → `SERVICE` (used by `generate_queries.py`) |
| `unfold_values.py` | a var-jou query unfolded into an iri query: each `VALUES ?g { … } SERVICE ?g { P }` becomes the `UNION` of `SERVICE <m> { P }` over its members (used by `generate_queries.py`) |
| `extract_lrb_service.py FILE OUT` | the `SERVICE` queries of the LargeRDFBench authors' SPARQL 1.1 file, their endpoints replaced by the members of the Interoperable Edition (used by `generate_queries.py`) |

## Helpers and tools

| Script | What it does |
|---|---|
| `rerun.py FED FORM QUERY [ENGINE…] [-v] [--port P] [--keep]` | replays a query as `run_engines.py` runs it (same container, limits, timeout, idle endpoint, cleared caches), in a temporary directory and through a second proxy (the federation's proxy port + 100) whose log stays there, so nothing is written to `output/`; prints its checks first (no campaign running; the federation's QLever endpoint, with its container; the campaign's proxy, reported only; the second proxy's port; the qlever and virtuoso clients, with their containers; the engine image), then the commands it runs (the second proxy; each engine's `docker run` or, for QLever and Virtuoso, `curl`), then each engine's outcome (judged by `evaluate.py` when the reference answers are computed), answers, execution and process times, calls, data, why it failed (`failures.py`), and the recorded run; `-v` adds the waits before each run, the requests each engine sent (from the second proxy's trace), and the end of its standard error; refuses to run during a campaign |
| `common.py` | the configuration, paths, Docker images (QLever and Virtuoso by name or digest), the forms of the workloads, small helpers |
| `make_federation.py` | the federation description that HeFQUIN reads (`run_engines.py` writes it into `runs/federation.ttl`) |
| `infer_strategy.py features\|summary` | per run, the strategy of the engine inferred from its requests: binding mechanism (none, one binding per request, `VALUES` blocks), probes, repeated requests, parallelism, pushed-down operators (used by `trace_metrics.py`, and on its own for the strategy table) |
| `void_estimator.py` | statistics of every member, their VoID descriptions, and the estimated cardinality of each `SERVICE` clause at each member (VoID, with the formulas of SPLENDID), compared with the exact counts |
| `characterize.py [--queries DIR] [--latex OUT.tex]` | what an engine receives, per federation: triple patterns, shape and SPARQL features of the base queries; `SERVICE` clauses, endpoints per clause, combinations of the var-uoj queries, and the size of each formulation (from `queries/`) |
| `data_stats_endpoint.py FED OUT.csv [URL]` | per member of a federation, on the backend server of its endpoint (QLever or Virtuoso, queried directly, not through the proxy): the same columns as `data_stats.py`, for a dump too large for it (LargeRDFBench; `results/data-stats/`) |
| `data_duplicates.py FED [SOURCE]` | duplicate triples in the dump of a federation (riot, numpy): lines repeated inside a member, and triples shared by several members, with their predicates (`results/data-stats/<fed>-duplicates*.csv`) |
| `data_stats.py OUT.csv FILE…` | per member of a federation, from its N-Quads or N-Triples dump: distinct triples, subjects, predicates, objects, classes, `owl:sameAs` triples (`results/data-stats/`) |
| `verify_lessons.py TRACE WORKDIR… [-- TRACE WORKDIR…]` | from the request texts of a trace: the `COUNT` probes of each engine (service time, triple patterns, bindings) and its repeated data requests by binding mechanism |
| `audit_wrong.py WORKDIR… [-o audit.csv]` | every run judged wrong, against the reference it was judged on: duplicates, `LIMIT`, numeric forms, blank nodes, missing or extra answers, so that a verdict that is an artefact of the check shows (files only) |
