# SERVAL: Benchmarking the Execution of SPARQL SERVICE Queries

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25101167.svg)](https://doi.org/10.5281/zenodo.25101167)

SERVAL measures how SPARQL engines execute federated queries whose source assignment is given: every query states, with
`SERVICE` clauses, which members of the federation answer which part of it. The source assignments are exact (computed on
the data), so that the measures are about execution, not source selection. SERVAL runs engines as they are, on two frozen
federations served by a single SPARQL endpoint behind a tracing proxy, and checks every answer against reference answers.

- **Federations:** [LargeRDFBench](https://github.com/dice-group/LargeRDFBench) [1] in its Interoperable Edition [2]
  (13 members, 1.0 billion triples) and [FedShop200](https://github.com/GDD-Nantes/FedShop) [3] (200 members, 43 million
  quads), each loaded into one [QLever](https://github.com/ad-freiburg/qlever) [4] index, every member a named graph.
- **Workloads** (`queries/README.md`): each query in three formulations of the same source assignment: iri
  (constant endpoints, the case that the
  [SPARQL 1.1 Federated Query](https://www.w3.org/TR/sparql11-federated-query/) recommendation [7] specifies
  normatively), var-jou and var-uoj Value/Service queries (`SERVICE ?g` bound by `VALUES`). FedShop200: the exact
  source assignment computed by [FeDivers](https://hal.science/hal-05784639) [5, 6]; LargeRDFBench: its 32 queries as
  written by its authors, which are its iri queries, with their own source assignment. LargeRDFBench: 3 × 32
  queries; FedShop200: 3 × 180 queries; 636 queries in all, each formulation counted as one query.
- **Engines** (`engines/README.md`): [Apache Jena](https://jena.apache.org/) [8], [Eclipse RDF4J](https://rdf4j.org/)
  [9], [FedX](https://rdf4j.org/documentation/programming/federation/) [10] and FeDivers-exec, the modified FedX of the
  FeDivers experiments [6], [HeFQUIN](https://github.com/LiUSemWeb/HeFQUIN) [11],
  [Comunica](https://comunica.dev/) [12], and QLever [4] and [Virtuoso](https://github.com/openlink/virtuoso-opensource)
  [13] used as clients.
- **Measures:** outcome of every run (correct, wrong answers, error, timeout), execution time (from the engine's first
  request to its last answer, without start-up and exit), and every request the engine sends, with its full text, from
  the proxy's trace. `benchmark/README.md` defines every measure, and lists the queries and the containers with their
  exact commands.
- **Results** (`results/README.md`; the exact setup of the experiment: `results/SETUP.md`): the results of the paper, and an [interactive explorer](docs/index.html) of them
  (`docs/`; built by `scripts/explore.py`, which the summary step also runs on your own results): cactus plots for any
  federation, formulation, measure, and set of engines, two engines compared query by query, and every query as a table or as bars; a click on a
  query shows every engine on it with its answers, the reference answers, why the failed runs failed, the query, and the
  command that replays the query (`scripts/rerun.py`). Open `docs/index.html` in a browser (no server needed).
- **Companion site** (`docs/site/`, built by `scripts/site.py` from `results/`; linked from the explorer): the outcome
  tables, the per-query and per-instance results with their CSV files, cactus plots of execution time, calls, and data
  received with the virtual best engine, the strategies of the engines inferred from their requests and what they cost
  the endpoint, LargeRDFBench S6 in three formulations, the exact setup of the experiment (`results/SETUP.md`), and
  the protocol. Open `docs/site/index.html` in a browser.

## Requirements

Linux with [Docker](https://www.docker.com/), Python 3.8 or later with PyYAML and matplotlib,
[Snakemake](https://snakemake.github.io/) [14] 6.8 or later, unzip. The settings of
`config/config.yaml` assume 16 cores (the endpoint on cores 0–7, the engines on 8–15) and 62 GB of memory. Disk: about
30 GB for the data and indexes, a few GB for the results and traces. Duration: about 40 minutes to download and index the data, 16 hours
for LargeRDFBench, 30 hours for FedShop200 (three repetitions each).

## Reproducing the experiments, step by step

Every step writes to `serval-data/` (data, indexes, image archives) or `output/` (runs, results, logs and traces); both
paths are set in `config/config.yaml`.

**1. Images.** Three images, whose exact versions and digests are in `results/SETUP.md`: the client engines,
`serval/engines:2026-12-01`, built from `engines/Dockerfile` and loaded from its archive (`engines/README.md`); the
endpoint, the official QLever image of release v0.6.0, `adfreiburg/qlever@sha256:3a777f06…`, unchanged, also the
QLever client; and Virtuoso 7.2.17 (`openlink/virtuoso-opensource-7@sha256:2a9914b9…`), the Virtuoso client. Every
version is the latest release on 2026-12-01; the campaign of 2026-11 used `serval/engines:2026-11-12`, QLever git
`a96c6ce` and Virtuoso 7.2.7. The last two come from Docker Hub. Load them,
and set up the QLever and Virtuoso clients:

    python3 scripts/images.py
    python3 engines/clients.py setup

**2. Download the data.** The two federations are downloaded from Zenodo into `serval-data/download/`, and each archive
is checked by its MD5 (behind an HTTP proxy, set `https_proxy` first):

| Federation | Zenodo record | Archive | Size | MD5 |
|---|---|---|---|---|
| LargeRDFBench, Interoperable Edition | [22140177](https://zenodo.org/records/22140177) | `rdf_datasets.zip`: 13 datasets | 5.1 GB | `d3b1dcedf94af4114d7a75f8f0fa141b` |
| FedShop200 | [12204740](https://zenodo.org/records/12204740) | `fedshop_dataset.zip`: 200 N-Quads files | 2.1 GB | `37848f6f38f0e24e13dfec4bc8820b05` |

    snakemake -c1 download

(the same as `python3 scripts/index.py download largerdfbench` and `python3 scripts/index.py download fedshop200`).

**3. Build the indexes.** Each archive is loaded into one QLever index in `serval-data/qlever/<federation>/`, every member
a named graph: LargeRDFBench's datasets as `http://example.org/<dataset>` (20 GB, about 25 min on 16 cores, 1,003,737,267
triples), FedShop200's files with their own graphs `http://www.vendorN.fr/`, `http://www.ratingsiteN.fr/` (1.1 GB, about
2 min, 43,159,410 quads). The archives are read directly, without being extracted.

    snakemake -c1 index

**4. LargeRDFBench.** Start its endpoint (QLever and the SERVAL proxy; the start reads the index once and checks that
the endpoint adds no delay and refuses no call), then compute the reference answers and run every engine on every query
in each repetition; each repetition is evaluated (`REPORT.md`, `results.csv`, `exec-times.csv`, and in `failures.csv`
why each failed run failed) and its trace analysed (`trace-runs.csv`). Stop the endpoint at the end.

    python3 scripts/endpoint.py start largerdfbench
    snakemake -c1 largerdfbench
    python3 scripts/endpoint.py stop largerdfbench

**5. FedShop200.** The same:

    python3 scripts/endpoint.py start fedshop200
    snakemake -c1 fedshop200
    python3 scripts/endpoint.py stop fedshop200

**6. Summary.** Outcome tables, the cactus plot, the trace metrics, and the interactive explorer
(`output/summary/explore/index.html`) of both federations, in `output/summary/`:

    snakemake -c1 summary

**Optional: replay a query.** One query, run again by some engines as the campaign runs it, and
printed next to the recorded runs, without writing to the results: the runs go to a temporary directory, through a
second proxy on another port whose log stays there. The endpoint of the federation must be running, and no campaign
(the explorer gives the command of each query):

    python3 scripts/endpoint.py start largerdfbench
    python3 scripts/rerun.py largerdfbench jou S6 fedx hefquin

**Optional: Virtuoso as the data backend.** The same data in Virtuoso 7.2.17 instead of QLever: the same Zenodo
archive, the same named graphs, and the number of triples of every member checked against the QLever endpoint
(`results/data-stats/`). The two backends run one at a time, behind the same proxy port, so that every query of the
benchmark runs unchanged on either; `start` stops the other backend of the federation. Settings:
`endpoint/virtuoso.ini` (the limits of the QLever endpoint), `endpoint.backend` and `virtuoso_port` in
`config/config.yaml`:

    python3 scripts/index.py build largerdfbench --backend virtuoso      # FedShop200: 2 min, 2.1 GB
    python3 scripts/endpoint.py start largerdfbench --backend virtuoso
    python3 scripts/rerun.py largerdfbench svc S6 jena
    python3 scripts/endpoint.py start largerdfbench --backend qlever     # back to the backend of the experiments

The recorded runs that `rerun.py` prints are those of the QLever backend. A whole campaign on the Virtuoso backend
needs its own output directory (`output` in `config/config.yaml`), since the proxy log of a federation and its results
are those of one backend.

**Optional: the motivating example.** LargeRDFBench S6 with the source assignment of its authors (Jamendo and SWDFood
for the artists, GeoNames and NYT for the places) as a var-jou and a var-uoj Value/Service query (Fig. 1 of the
paper; `queries/largerdfbench/motivation/`), in its own working directories, with the LargeRDFBench endpoint started; S6
as written is part of step 4:

    python3 scripts/endpoint.py start largerdfbench
    snakemake -c1 motivation
    python3 scripts/endpoint.py stop largerdfbench

**Optional: the queries.** `queries/` holds the workloads; they can be regenerated from their sources and compared
with it (the FeDivers queries are fetched with git; the LargeRDFBench authors' file, if given, adds the queries as
written):

    curl -sSL -o lrb-sparql11.txt "https://drive.google.com/uc?export=download&id=0BzemFAUFXpqON0tvZUoyVXNPdGM&resourcekey=0-YkSSfCzUECkgiZQ-QII9cA"
    snakemake -c1 check_queries --config lrb_file=lrb-sparql11.txt

(sha256 of the authors' file: `39a31b9a298615392bd627c2eca45f3e893fb2668b00ac384b2e3a547525063d`; all 840 queries are
regenerated identical.)

The runs resume where they stopped: run the same `snakemake` command again after an interruption (with the endpoint
started). `snakemake -c1 -n largerdfbench` lists what remains to be done.

## Reference answers

The reference answers of a query (`scripts/ground_truth.py`, rule `truth`) are those of the query itself: its **iri
query with every `SERVICE <member>` evaluated as `GRAPH <graph of the member>`**, as bags (`reference: graph` in
`config/config.yaml`; LargeRDFBench since 2026-12-01, FedShop200 since 2026-12-04). Each endpoint of the proxy serves one
graph, so this is the semantics of `SERVICE`, unless a blank node that comes through two different responses is
compared (in a join, a `FILTER`, `DISTINCT` or `GROUP BY`): the scope of a blank node is the response of one endpoint,
whereas `GRAPH` reads the node of the store. `scripts/check_assignment.py --blank-nodes` checks a sufficient condition:
in every form of a query, at most one `SERVICE` clause may address a member with blank nodes, and no reference answer
holds a blank node (`output/<federation>/truth/blank-nodes.md`; `snakemake -c1 output/largerdfbench/truth/blank-nodes.md`
with the endpoint started). It holds for every query of both federations: FedShop200 has no blank node; in
LargeRDFBench only SWDFood has some, and C7, C8 and S6 have one clause on it (`results/*/truth/blank-nodes.md`). The iri query is the query as written for LargeRDFBench and the SERVICE-IRI query for FedShop200; it is
sent to QLever directly with a time limit of 1 h (`reference_timeout`), written as `<query>-<form>.graph.json` (and
`.graph-nolimit.json`), and copied for the other formulations, which have the same answers. Three LargeRDFBench queries
join two graph patterns only through a `FILTER` (a theta join), which QLever evaluates as a product: L5 takes 46 min,
L6 and C5 without its `LIMIT` more than 1 h. Since 2026-12-06 their references are computed with rewritten `GRAPH`
queries, `queries/largerdfbench/reference/` (`L5.rq`, `L6.rq`, `C5-nolimit.rq`; `queries/README.md`), which evaluate the
small side first and, for L5 and C5, join on a key bound by `BIND(STR(…))`. With them, the references of C5, L5 and L6
take 6 min in all, most of it for C5 with its `LIMIT 500`, which is evaluated as written.
Each file states why it has the same answers; L5 and C5 hold on a condition on the data (string literals), which
`ground_truth.py` checks before using them, and `ground-truth.log` names the query used. Their answers equal the
campaign's references as bags (L5, L6, C5 with `LIMIT`), the edition's expected results (L5, L6) and Virtuoso's answer
to C5 without `LIMIT` (39,437 rows). In the campaign of 2026-12, L6's reference was the answer of Virtuoso and C5 had
none without its `LIMIT`; judged again with the new references, the three repetitions of LargeRDFBench give the same
`results.csv`, byte for byte, and the published references are the new ones (`results/SETUP.md`). The iri
query uses `SERVICE` only with constant IRIs, the case that the SPARQL 1.1 recommendation defines normatively [7]. In
every Value/Service query, each service variable is bound by a `VALUES` clause placed before its `SERVICE` clause, in
the same group or an enclosing one, with no `UNDEF`; so both readings of `SERVICE` with a variable (evaluated at every
endpoint then joined, or invoked once per binding) give the answers of the query with every `VALUES` clause unfolded
into a `UNION` over its rows, those of the iri query (`scripts/check_values_before.py`: 0 violations over the 722
`SERVICE` clauses with a variable). Since this reference keeps the multiplicities of the query, the answers of the
engines are compared with it as multisets (since 2026-12-04; as sets before).

**Published reference answers.** `results/<federation>/truth/reference.tar.xz` holds the reference answers of every
query of the campaign of 2026-12, one file per query, that of its iri form (`<query>-pure.graph.json` for FedShop200,
`<query>-svc.graph.json` for LargeRDFBench, and `.graph-nolimit.json` without the `LIMIT`), in the SPARQL JSON results
format as the endpoint returned them; the files of the other formulations are copies of it. FedShop200: 260 files,
25,203 rows; LargeRDFBench: 36 files, 2,035,112 rows (since 2026-12-06: L6 and C5 without its `LIMIT` from the
rewritten queries above, and L4 corrected, `queries/README.md`); the motivating example: `results/largerdfbench/motivation-truth/reference.tar.xz` (S6, 11 rows).
The number of rows of each is in `ground-truth.log`. Extract with `tar -xJf reference.tar.xz`; the archives are
reproducible (`tar --sort=name --mtime="2026-12-01 00:00:00Z" --owner=0 --group=0 --numeric-owner`, `xz -6 -T1`).

The **flat version** of a query is the query that the engine receives with its source assignment removed, evaluated
by the endpoint as if the federation were one dataset. It was the reference of FedShop200 until 2026-12-04, and it was
computed with the references from 2026-12-04 to 2026-12-06. It is not a reference answer: since 2026-12-06 it is computed
only for the check of the source assignment below (`scripts/ground_truth.py --flat`, rule `check_assignment`):

1. Every `SERVICE <member> { P }` and every `SERVICE ?g { P }` is replaced by its group `{ P }`, and every `VALUES`
   clause that binds a service variable (`?__g…`) is removed. Groups left bare are then flattened where this keeps the
   meaning, so that QLever plans the joins as for the original query.
2. The flat query is sent to the endpoint without `default-graph-uri`: QLever's default graph is then the union of all
   the members (a triple held by several members counts once).
3. A query with `LIMIT` is also evaluated without it, for the inclusion checks of the evaluation. If the endpoint stops
   it (LargeRDFBench C5 in the campaign of 2026-12, as `GRAPH` and flat; its `GRAPH` reference without `LIMIT` is computed
   with `queries/largerdfbench/reference/C5-nolimit.rq` since 2026-12-06), the answers of an engine are checked for
   inclusion, as a multiset, in those of the iri query as `GRAPH` restricted to them by `VALUES`, on the endpoint (since
   2026-12-04; in those of the base query before, which reads the union of the graphs).

The flat versions are written to `output/<federation>/truth/reference/` (`<query>-<form>.flat.json`, and
`.flat-nolimit.json` or `.flat-nolimit.invalid`). `scripts/evaluate.py` never judges a run against one in a working
directory with `GRAPH` references: a missing `GRAPH` reference stops the evaluation.
The LargeRDFBench formulations, generated from the queries as written, have the same answers (checked on QLever and
Virtuoso by `scripts/check_lrb_formulations.py`).

An iri query is unfolded from the var-jou query, so its flat version only repeats the flat var-jou query as
`UNION` branches, once per member. Its reference files are copies of the var-jou ones. Evaluated as such, the repeated
branches exhaust QLever's memory on some FedShop200 queries, and with `LIMIT` they fill the `LIMIT` with duplicates.

**What the assignment and the decomposition change.** `scripts/check_assignment.py` tells whether each federated
query has the answers of the original query over the union of the members, given its source assignment and its
decomposition into `SERVICE` clauses. Each iri query and each LargeRDFBench query as written, with its `SERVICE` clauses
replaced by `GRAPH` clauses on the same members, is compared with its flat version (as sets, without `LIMIT`; written as
`<query>-<form>.graph-check.json`). This does not judge the engines, whose reference answers are those of the query.
The rule computes the flat versions it needs first. Run it with the endpoint started, not while engines run:

    snakemake -c1 output/largerdfbench/truth/assignment.md

In the campaign of the paper (2026-12), 179 of the 180 FedShop200 iri queries have the answers of their flat version.
On q07i, whose `OPTIONAL` part on the offers is inside the `SERVICE` clause of each member, the query has 7 more distinct
answers than the flat version: the reviews of the product at the rating sites, without the offer that only a vendor
holds (`results/fedshop200/truth/assignment.md`, `results/SETUP.md`). On LargeRDFBench (`results/largerdfbench/truth/assignment.md`,
from the check of 2026-11-30 on QLever and Virtuoso), the assignment of the authors loses 4,117 of the 74,936 answers of
C4 without `LIMIT`; its `LIMIT 50` makes this harmless, since any 50 of the answers are accepted. The queries as written
have the answers of their flat version wherever QLever computed both, except C4.

## How a run is judged

`scripts/evaluate.py` compares the answers of every run with the reference answers of its query:

- **correct**: the same solutions, each as often as in the reference answers, i.e., the same multiset (the service
  variables `?__g…` ignored; since 2026-12-04, when the reference answers keep the multiplicities of the query; against
  a flat reference, which counts a triple once even when several members hold it, the same set of distinct solutions).
  Duplicates are wrong under `SELECT DISTINCT`, after the prologue of the query. Numeric literals are compared by value
  (`32` and `32.0` as `xsd:decimal` are the same); the order of the answers is never compared; the parts of a
  `GROUP_CONCAT` value are compared sorted. With a final `LIMIT`, the answers must be included in those without
  `LIMIT` (no solution more often than there), and either fill the `LIMIT` or be all of them (ties in `ORDER BY` make
  the exact prefix engine-dependent).
- **wrong**: other answers; **error**: a non-zero exit code or answers that cannot be parsed; **timeout**: stopped
  after 120 s.

## How a run is made

`scripts/run_engines.py` runs one engine at a time, each query once per repetition, with a timeout of 120 s. Before
every run it waits until the endpoint is idle (no request of an earlier run in progress, queued at the proxy, or
executed by QLever), restarting the endpoint once if it stays busy for 660 s, and clears the endpoint's cache. Each
client engine runs in a fresh container. The proxy (`endpoint/serval_proxy.py`) sends at most 8 requests at once to
QLever, as public endpoints bound their concurrency, and records every request in `output/<federation>/endpoint/`:
`proxy.log` (arrival, completion, wait for the cap, status, bytes) and `trace.jsonl` (with the full query text).

## Layout

| Path | Content |
|---|---|
| `benchmark/README.md` | the specification of the benchmark: federations, queries, containers and their commands, measures |
| `config/config.yaml` | federations, workloads, engines, repetitions, timeout, cores, ports (`config/README.md`) |
| `Snakefile` | the steps: download, index, workdir, truth, run, evaluate, traces, summary, check_queries |
| `results/` | the results of the paper: outcomes, times, calls, data, and failures of every run, per federation and repetition (`results/README.md`) |
| `tests/` | the end-to-end tests of the measures, against a fake engine whose instants and transfers are known, and their mutation tests (`tests/README.md`) |
| `docs/` | the interactive explorer of `results/` (`python3 scripts/explore.py --output results --to docs --site site/index.html`), with the GRAPH query and the first 1,000 reference answers of each query (`docs/reference/`, from `results/*/truth/reference.tar.xz`) and the companion site, `docs/site/` (`python3 scripts/site.py`) |
| `queries/` | the workloads (`queries/README.md`) |
| `endpoint/` | the SERVAL proxy, the endpoint check, the member lists, the settings of the Virtuoso backend (`virtuoso.ini`); how the endpoint emulates a federation (`endpoint/README.md`) |
| `engines/` | the engine image (`Dockerfile`, which fetches every engine from its publisher; `build.py`; `compare_images.py`), `Rdf4jRun`, the QLever and Virtuoso clients (`clients.py`, `virtuoso-client.ini`); how to add an engine (`engines/README.md`) |
| `scripts/` | every step in Python: indexes, endpoint, working directories, reference answers, runs, evaluation, failures, execution times, traces, summary, the explorer, and the generation of the queries (`scripts/README.md`) |

## Citing

SERVAL: Benchmarking the Execution of SPARQL SERVICE Queries. Pascal Molli, Erwan Boisteau-Desdevises, Gabriela Montoya,
Hala Skaf-Molli, Olaf Hartig. Paper in preparation.

The resource is archived on Zenodo: release v1.0 is <https://doi.org/10.5281/zenodo.25101167>, and
<https://doi.org/10.5281/zenodo.25101166> always resolves to the latest version. The record holds this repository at tag
`v1.0`, the raw results of the campaign of December 2026 and its three Docker images. It also holds the runs of HeFQUIN
0.0.15 (tag `v1.0-hefquin-0.0.15`, branch `hefquin-serval`): that release was made after its developers had seen SERVAL,
so it is not part of the campaign, which keeps HeFQUIN 0.0.14.

## References

1. M. Saleem, A. Hasnain, A.-C. Ngonga Ngomo. LargeRDFBench: A billion triples benchmark for SPARQL endpoint federation.
   *Journal of Web Semantics* 48:85–125, 2018. <https://github.com/dice-group/LargeRDFBench>
2. B.-E. Tam, M. Saleem, R. Taelman. Strengthening LargeRDFBench for Interoperable Federated SPARQL Evaluation. DMKG 2026
   Workshop, co-located with ISWC 2026. arXiv:2608.30465. Data: <https://doi.org/10.5281/zenodo.22140177>
3. M.-H. Dang, J. Aimonier-Davat, P. Molli, O. Hartig, H. Skaf-Molli, Y. Le Crom. FedShop: A Benchmark for Testing the
   Scalability of SPARQL Federation Engines. *The Semantic Web – ISWC 2023*, LNCS 14266, Springer, 2023.
   <https://github.com/GDD-Nantes/FedShop>; data: <https://zenodo.org/records/12204740>
4. H. Bast, B. Buchhold. QLever: A Query Engine for Efficient SPARQL+Text Search. *CIKM 2017*, pp. 647–656, ACM, 2017.
   <https://github.com/ad-freiburg/qlever>
5. E. Boisteau-Desdevises, G. Montoya, B. Nédelec, H. Skaf, P. Molli, S. Tasan. FeDivers: Graph-Pattern-Aware Source
   Selection for Scalable SPARQL Federations. *The Semantic Web – ISWC 2026, Part II*, LNCS 17127, 2026.
   <https://hal.science/hal-05784639>
6. GDD team, LS2N. FeDivers experiments. <https://github.com/GDD-Nantes/fedivers-experiments>, commit d3bca61.
7. E. Prud'hommeaux, C. Buil-Aranda. SPARQL 1.1 Federated Query. W3C Recommendation, March 2013.
   <https://www.w3.org/TR/sparql11-federated-query/>
8. Apache Software Foundation. Apache Jena. <https://jena.apache.org/>
9. Eclipse Foundation. Eclipse RDF4J. <https://rdf4j.org/>
10. A. Schwarte, P. Haase, K. Hose, R. Schenkel, M. Schmidt. FedX: Optimization Techniques for Federated Query Processing
    on Linked Data. *The Semantic Web – ISWC 2011*, LNCS 7031, pp. 601–616, Springer, 2011.
11. LiU Semantic Web group. HeFQUIN: A Query Federation Engine for Heterogeneous Federations of Graph Data Sources.
    <https://github.com/LiUSemWeb/HeFQUIN>
12. R. Taelman, J. Van Herwegen, M. Vander Sande, R. Verborgh. Comunica: A Modular SPARQL Query Engine for the Web.
    *The Semantic Web – ISWC 2018*, LNCS 11137, pp. 239–255, Springer, 2018. <https://comunica.dev/>
13. O. Erling, I. Mikhailov. RDF Support in the Virtuoso DBMS. *Networked Knowledge – Networked Media*, Studies in
    Computational Intelligence 221, pp. 7–24, Springer, 2009. <https://github.com/openlink/virtuoso-opensource>
14. F. Mölder, K. P. Jablonski, B. Letcher, M. B. Hall, C. H. Tomkins-Tinch, V. Sochat, J. Forster, S. Lee, S. O. Twardziok,
    A. Kanitz, A. Wilm, M. Holtgrewe, S. Rahmann, S. Nahnsen, J. Köster. Sustainable data analysis with Snakemake.
    *F1000Research* 10:33, 2021. <https://snakemake.github.io/>

## Licence

| Part | Licence |
|---|---|
| The code: `scripts/`, `endpoint/`, `engines/`, `tests/`, `Snakefile`, `config/`, and the code of the explorer and of the site in `docs/` | GNU General Public License, version 3 ([`LICENSE`](LICENSE)) |
| The queries derived from LargeRDFBench: `queries/largerdfbench/` and their copies in `docs/` | GNU Affero General Public License, version 3 ([`queries/largerdfbench/LICENSE`](queries/largerdfbench/LICENSE)), the licence of LargeRDFBench [1]; origin and changes in [`queries/largerdfbench/NOTICE.md`](queries/largerdfbench/NOTICE.md) |
| The other queries (`queries/fedshop200/`), the reference answers, the results (`results/`) and the documentation | Creative Commons Attribution 4.0 International ([`LICENSES/CC-BY-4.0.txt`](LICENSES/CC-BY-4.0.txt)) |

The default configuration files of the engines copied in `engines/defaults/` keep the licence of their engine
(`engines/defaults/README.md`). The data are not in this repository: FedShop200 [3] is under CC BY 4.0 on Zenodo.

Copyright 2026, the authors of SERVAL (see Citing).
