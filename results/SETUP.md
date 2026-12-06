# The experiment of the paper: exact setup

The results in this directory come from one campaign on one server, the campaign of 2026-12: the latest release of
every engine and of the endpoint on 2026-12-01, and the 32 LargeRDFBench queries as written by its authors. This page
records it completely: the machine, the data, the images and the version of every engine, the command of every
component, and when each step ran. Every step ran at commit `2e9e338` of this repository. The benchmark has options
(`config/config.yaml`); the campaign used exactly the values below. The facts were read on the server (`docker image
inspect`, the index metadata, the logs of the runs).

## Machine

| | |
|---|---|
| Server | virtual machine, AMD EPYC 7513, 16 vCPUs (one thread per core), 62.8 GiB of memory (65,873,612 kB), no swap |
| System | Ubuntu 20.04.6 LTS, kernel 5.4.0-1133-kvm, ext4 |
| Software | Docker 28.1.1; Python 3.8.10 with PyYAML 5.4.1 and matplotlib 3.4.3; Snakemake 6.8.0 |
| Cores | endpoint (QLever and the proxy): 0–7; engines: 8–15 |

## Data

| Federation | Archive (Zenodo) | Size, MD5 | Index (QLever v0.6.0, git `6c5861a`, index format of 2024-10-22) |
|---|---|---|---|
| LargeRDFBench, Interoperable Edition | record 22140177, `rdf_datasets.zip` | 5,121,229,868 B, `d3b1dcedf94af4114d7a75f8f0fa141b` | 13 named graphs `http://example.org/<dataset>`, 1,003,737,267 triples; built 2026-12-01 07:40–08:10 UTC |
| FedShop200 | record 12204740, `fedshop_dataset.zip` | 2,091,181,165 B, `37848f6f38f0e24e13dfec4bc8820b05` | 200 named graphs (`http://www.vendorN.fr/`, `http://www.ratingsiteN.fr/`), 43,159,410 quads; built 2026-12-01 07:34–07:36 UTC |

## Images

| Image | Reference used | Image ID | Content |
|---|---|---|---|
| Client engines | `serval/engines:2026-12-01`, built 2026-12-01 07:28 UTC from `engines/Dockerfile`; archive `serval-data/images/serval-engines-2026-12-01.tar.gz` (845,723,763 B), SHA-256 `0bac382d27238a844520be8a19654e19340ad52c9b4129130d882816c490e533` | `sha256:9c657859137125c791e1c6728aa21d4c03524a71c48804e90ef3efddc51921f4` | Temurin JDK 25.0.5.1+2; Node.js 26.14.0; the engines of the next table |
| QLever: endpoint, index builder, QLever client | `adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8` (Docker tag `commit-6c5861a652`) | `sha256:58dd0b7b5fce9b505595ce1196338b758851c55622d95507be526ac1d4168b52` | QLever v0.6.0, git `6c5861a` (image of 2026-08-14) |
| Virtuoso client | `openlink/virtuoso-opensource-7@sha256:2a9914b95f8a52927a73947c87ec2727f78f87d38e41c38c379efb121f9cbed1` (tag `7.2.17-r25-g6eb68b6-ubuntu`) | `sha256:a6cbc2c869d23c04b131fa2c0e1663abc347747f12efe9bd62453eab1ea8575e` | Virtuoso Open Source 7.2.17.3243 (release of 2026-05-07; image of 2026-05-19) |

There is no image of our own for the endpoint: it runs the QLever image as published, with the options below.

## Engines

| Engine | Version | Note |
|---|---|---|
| Apache Jena | 6.3.0 | latest release |
| Eclipse RDF4J | 6.1.0 | latest release |
| FedX | 6.1.0 (RDF4J) | the members declared |
| HeFQUIN | 0.0.14 | latest release |
| Comunica | 5.5.1 | latest release; the members addressed by path (`engines/README.md`) |
| FeDivers-exec | `custom-fedx.jar` of the FeDivers experiments (a modified FedX), SHA-256 `cdddca5c3372f2f12bd5c2d84bf823388f7a53704de70688f0a02d8d2bc61b8a` | an adapted engine, without release |
| QLever (client) | v0.6.0 | a server without data (an index of one triple) |
| Virtuoso (client) | 7.2.17 | a server without data (an empty database) |

## The endpoint of a federation (`scripts/endpoint.py start FED`)

```
docker run -d --name serval-qlever-FED -u UID:GID -p 127.0.0.1:QPORT:QPORT -v serval-data/qlever/FED:/data -w /data \
  --cpuset-cpus 0-7 --entrypoint /qlever/qlever-server adfreiburg/qlever@sha256:3a777f06… \
  -i FED -p QPORT -m "16 GB" -c "0 B" -s 600s -j 8 -a TOKEN --set-runtime-parameter disable-caching=true
taskset -c 0-7 python3 endpoint/serval_proxy.py --port PPORT --upstream http://CONTAINER_IP:QPORT \
  --log output-2026-12/FED/endpoint/proxy.log --trace output-2026-12/FED/endpoint/trace.jsonl --max-concurrent 8 \
  --graphs endpoint/graphs-FED.txt --backend-token TOKEN
```

QPORT and PPORT: 7011 and 7013 for LargeRDFBench, 7001 and 7003 for FedShop200. At each start, the endpoint reads its
index once and passes `endpoint/check_endpoint.py` (no added delay, no refused call). One federation is served at a
time.

QLever's query timeout (`-s 600s`) is longer than a run (120 s), and the proxy gives QLever up to 3,600 s, so no
request was stopped by the endpoint while its engine was running. The proxy logs hold 13,887,705 requests
(LargeRDFBench 5,095,582, FedShop200 8,792,123), the runs done again after the full disk included:

- **Statuses:** 200, 400, 429 and 500 only (no 499, 502 or 503). The proxy queues the requests beyond 8 instead of
  refusing them.
- **400:** 48 on LargeRDFBench, all during the Virtuoso runs; 417 on FedShop200.
- **500:** 270, all on LargeRDFBench. 246 came from FedX and FeDivers-exec (LinkedTCGA-M, DBPedia-Subset; about 41
  per run), 12 from HeFQUIN (LinkedTCGA-A) and 12 from Comunica (LinkedTCGA-M); the engines are told apart by the
  time of the request, since one run executes at a time.
- **Long requests:** no FedShop200 request lasted more than 5 s at the endpoint. 139 LargeRDFBench requests lasted
  more than 120 s. 19 of them reached QLever's limit of 600 s and were stopped with status 429: `COUNT` probes of
  HeFQUIN and requests of Comunica to LinkedTCGA-A, sent before their engine was stopped at its timeout. The next query
  waited until the endpoint was idle (the longest wait: 486 s), so they did not overlap a measured run.
- **Lines written on the full disk:** 10 lines of the logs (9 of LargeRDFBench, 2026-12-02 10:09–10:12 UTC, and 1 of
  FedShop200) are two lines run together. They belong to runs that were done again.

## A run (`scripts/run_engines.py`)

- A run executes every query of one repetition with one engine; one run at a time, in the order Snakemake chose (it
  interleaves the repetitions; the times of each run are in `runs/runs.csv` on the server). Three repetitions per
  federation. LargeRDFBench: the queries as written (its iri workload), var-jou and var-uoj, and the
  generated `service-iri` queries (below); FedShop200: iri, var-jou and var-uoj.
- Before each query, the harness waits until the endpoint is idle (no request queued or in progress at the proxy, no
  query active in QLever), at most 660 s, then restarts the endpoint once: never needed (the longest wait was 486 s,
  `runs/idle-waits.txt`); it clears the caches of the endpoint, of the QLever client and of HeFQUIN.

A client engine runs in a fresh container, its whole process under a timeout of 120 s:

```
docker run --rm --name serval-engine --network host --cpuset-cpus 8-15 --memory 16g --memory-swap 16g \
  -u UID:GID -v WORK:WORK -w WORK -e JAVA_TOOL_OPTIONS=-Xmx12g -e NODE_OPTIONS=--max-old-space-size=12288 \
  serval/engines:2026-12-01 timeout -k 10 120 bash -c CMD
```

with CMD, for the query file Q, the answer file A, the member list M and the HeFQUIN federation description F:

| Engine | CMD |
|---|---|
| Jena | `java -cp '/opt/serval/jena/lib/*' arq.query --results=json --query Q > A` |
| RDF4J | `java -cp '/opt/serval/rdf4j/lib/*:/opt/serval/runners/build' Rdf4jRun rdf4j Q A M` |
| FedX | `java -Dtimeout=120 -cp '/opt/serval/rdf4j/lib/*:/opt/serval/runners/build' Rdf4jRun fedx Q A M` |
| HeFQUIN | `/opt/serval/hefquin/HeFQUIN-0.0.14/bin/hefquin --query Q --federationDescription F --results=JSON > A` |
| Comunica | `node /opt/serval/comunica/engines/query-sparql/bin/query.js -f Q --serviceAllowVariableTargets -t application/sparql-results+json > A` (Q addresses the members by path, `/<member>/sparql`) |
| FeDivers-exec | `java -jar /opt/serval/fedx-custom/custom-fedx.jar --json --timeout 120000 --block-size 30 --union-workers 1000 --join-workers 1000 --lj-workers 1000 -o A -f Q --fm=MEMBER …` |

- The QLever and Virtuoso clients run as servers on cores 8–15 with 16 GB (`engines/clients.py`): QLever with
  `-p 7051 -m "12 GB" -c "0 B" -s 600s -j 8 --set-runtime-parameter disable-caching=true` on an index of one triple;
  Virtuoso with `engines/virtuoso-client.ini` (`MaxQueryMem = 9G` and 340,000 buffers of 8 KB), an empty database, and
  three grants that `SERVICE` needs. Each query is sent with `curl -s --noproxy '*' -m 125 -H 'Expect:' -H 'Accept:
  application/sparql-results+json' --data-urlencode query@Q`; both servers keep executing after a timeout, so they
  are restarted after each one.
- What each engine is given and what it keeps by default: `engines/defaults/README.md`.

## Measures and judgement

Outcome, requests and bytes (`scripts/evaluate.py`), execution time (`scripts/exec_times.py`, from the engine's first
request to its last write of the answers), reasons of failures (`scripts/failures.py`), trace metrics
(`scripts/trace_metrics.py`), median run of the three repetitions (`scripts/summarize.py`). Reference answers
(`scripts/ground_truth.py`): each iri query (LargeRDFBench: as written; FedShop200: SERVICE-IRI) with `SERVICE`
evaluated as `GRAPH`, sent to QLever directly with a limit of 1 h (`reference: graph`); for FedShop200 since 2026-12-04,
when its runs were judged again (below), until then the flat version of each query. Answers are compared with them as
multisets since 2026-12-04 (as sets before). Their definitions: `benchmark/README.md`. Their tests: `tests/README.md`.

## What ran, when, and at which commit

| Step (UTC) | Command | Commit |
|---|---|---|
| 2026-12-01 07:21–07:28: the two images pulled, the engine image built (`engines/Dockerfile`, every checksum checked) and its archive | `output/upgrade-2026-12-01/phase1.sh` | the working tree committed as `cb94f09` (08:05) |
| 2026-12-01 07:34–08:10: the indexes (archives downloaded on 2026-11-12, MD5 checked), the clients set up again | `output/upgrade-2026-12-01/phase2.sh` | the same |
| 2026-12-01 08:50–08:52: a first start, stopped by a Snakemake syntax error before any run (`output-2026-12/aborted-0850/`) | `campaign.sh` | `7e46f1f` |
| 2026-12-01 08:59 to 2026-12-02 10:14: LargeRDFBench, reference answers (until 11:49), three repetitions, the motivating example | `snakemake -c1 largerdfbench motivation` | `2e9e338` |
| 2026-12-02 10:15–15:27: FedShop200, reference answers and runs, until the disk was full (below) | `snakemake -c1 fedshop200` | `2e9e338` |
| 2026-12-02 17:02–23:11: LargeRDFBench, the runs hit by the full disk, again; evaluations and traces | `snakemake -c1 --rerun-incomplete largerdfbench motivation` | `2e9e338` |
| 2026-12-02 23:12 to 2026-12-03 20:11: FedShop200, the remaining runs; evaluations, traces, summary | `snakemake -c1 --rerun-incomplete fedshop200`, `snakemake -c1 summary` | `2e9e338` |
| 2026-12-04, ended 06:51: FedShop200 source assignments against the reference answers (`truth/assignment.md`) | `python3 scripts/check_assignment.py fedshop200` | `2e9e338` |
| 2026-12-06 10:05–12:12: LargeRDFBench L4, corrected, run again (below): its 96 runs (10:05–11:51), then the evaluations and traces of the three repetitions, and the summary | `prepare_rerun.sh` (below), `python3 scripts/endpoint.py start largerdfbench`, `snakemake -c1 -R run largerdfbench`, `python3 scripts/summarize.py`, `python3 scripts/explore.py` | `6b78173`, with the L4 queries of the working directories corrected as in `queries/`; the scripts of the runs are unchanged since |

The summary in `summary/` and the explorer were then made again from these files without the generated `service-iri`
queries of LargeRDFBench (`config/config.yaml`, below); the per-repetition files are those of the server.

## Deviations and notes

- **The disk of the server filled up twice on 2026-12-02.** A 47.5 GB file of another user was written to the same
  file system during the LargeRDFBench runs, and the logs of the endpoint grew by about 2 GB/h. The runs that ran
  during the writing of that file or on the full disk were moved out of the results, nothing deleted
  (`output-2026-12/diskfull-2026-12-02/` on the server), and done again in full: LargeRDFBench r2 HeFQUIN and Comunica,
  r3 FedX, the motivating example r3 QLever and Virtuoso and r2 FedX, and FedShop200 r1 FedX. The other runs are
  untouched. During the second part, QLever's Docker log (its standard output, which SERVAL does not read) was emptied
  every 30 min. Every engine has the same number of failures in the three repetitions of LargeRDFBench, and in those
  of FedShop200 but for one query with Comunica (214, 214, 215) and one with QLever (360, 361, 361).
- **LargeRDFBench: the queries as written are its iri workload.** The campaign ran four forms of the
  LargeRDFBench queries: as written (`svc`), and the `service-iri` (`pure`), var-jou and var-uoj queries
  generated from them with the authors' source assignment. The `service-iri` queries are the queries as written up to
  braces, dots and blanks, with the same `SERVICE` IRIs; they gave the same outcome and number of answers in all 256
  pairs of query and engine (median ratio of execution times 1.01). They stay in the per-repetition files but are left
  out of the summary, the explorer and the site, which show the queries as written as LargeRDFBench's iri
  workload (`config/config.yaml`: `workloads`).
- **The authors' source assignment is not exact.** C4 loses answers with it, and S6 also addresses SWDFood, whose
  blank nodes Jena and Virtuoso substitute into their requests to GeoNames and NYT (`queries/README.md`). The reference
  answers of LargeRDFBench are those of the queries as written, with `SERVICE` evaluated as `GRAPH`, so they follow
  that assignment.
- **FedShop200 judged again against the `GRAPH` references (2026-12-04).** In the queries that FeDivers published for
  q07, the `OPTIONAL` part on the offers is inside the `SERVICE` clause of each member. On q07i, the query with `SERVICE`
  evaluated as `GRAPH` has 14 distinct answers, the flat version 7 (`truth/assignment.md`: 7 answers more, none
  missing): the reviews of the product at the rating sites, without the offer that only Vendor0 holds. Every engine
  that answered q07i returned these 14 answers and was judged wrong against the flat reference. FedShop200 has no blank
  node, so the `GRAPH` version is the semantics of the query: like LargeRDFBench, FedShop200 now takes it as reference
  (`config/config.yaml`). The references were computed again (`truth/ground-truth.log`: the 180 iri queries as
  `GRAPH`, copied for the other formulations; the 780 flat references, identical to those of the campaign) and the three
  repetitions judged again with `scripts/evaluate.py`, `exec_times.py`, `failures.py` and `trace_metrics.py runs`,
  without running any engine again. In each repetition, 17 runs change, all on q07i, from wrong to correct (iri 7,
  var-jou 5, var-uoj 5); no other outcome and no measure changes. The 179 other FedShop200 queries have the same distinct
  answers either way.
- **Both federations judged again as multisets (2026-12-04).** The `GRAPH` references keep the multiplicities of the
  queries, so `scripts/evaluate.py` now compares the answers with them as multisets (each answer as often as in the
  reference; the flat references stay sets). It also skips the prologue (`PREFIX`, `BASE`) of the query received before
  looking for `SELECT DISTINCT`: until then, duplicates under `DISTINCT` went undetected in the LargeRDFBench queries as
  written, which have a prologue. The six repetitions were judged again with `evaluate.py`, `exec_times.py` and
  `failures.py`, without running any engine again (the LargeRDFBench endpoint was started for C5, whose answers are
  checked on it), and the outcome of the changed runs set in `trace-runs.csv`. FedShop200 does not change.
  LargeRDFBench changes on L2 with HeFQUIN only, from correct to wrong (`svc`, `pure` and var-uoj; 3 runs per
  repetition): it returns 365,775 rows, 152,899 distinct, for a `SELECT DISTINCT` query. No measure changes.
- **The motivating example judged against the `GRAPH` reference (2026-12-04).** Its references were the flat versions
  of S6-jou and S6-uoj; `scripts/ground_truth.py` now takes S6 as written as their iri query
  (`motivation-truth/ground-truth.log`: 11 rows, as the flat versions). The three repetitions judged again: no outcome
  and no measure changes (`REPORT.md`: the text of the correctness rule, and FeDivers-exec for the modified FedX).
- **C5 judged against its `GRAPH` form (2026-12-04).** C5's reference without `LIMIT` could not be computed (QLever
  stopped it after 1 h: `.graph-nolimit.invalid`). The inclusion of a run's answers was checked in the answers of the
  base query, restricted to them by `VALUES`, which reads the union of the graphs; it is now checked, as a multiset, in
  those of C5 as written with `SERVICE` as `GRAPH`, restricted in the same way (`answers_of_graph`). The three
  repetitions judged again: the 12 runs with answers (QLever and RDF4J, `svc` and `pure`; 500 rows, 488 or 500
  distinct) stay correct, and nothing else changes.
- **Blank nodes (2026-12-04).** `scripts/check_assignment.py --blank-nodes` checks that `SERVICE` as `GRAPH` has the
  semantics of `SERVICE` (`truth/blank-nodes.md`): in every form of every query, at most one `SERVICE` clause may
  address a member with blank nodes, and no reference answer holds one. It holds for both federations. FedShop200: none
  of the 196 members addressed by the queries has a blank node. LargeRDFBench: only SWDFood has some (9,380 triples
  with a blank node); C7, C8 and S6 have one clause on it, which binds a blank node in 0 of 77, 0 of 612 and 511 of
  3,187 of its solutions; none of the 140 `GRAPH` reference files holds a blank node.
- **`REPORT.md` without the section "Ground Truth and Base Query" (2026-12-04).** It compared the flat version with
  the base query, a check of the former reference that no query uses any more (every query has its `GRAPH`
  reference); on LargeRDFBench it read "Not compared" for every query. Removed from `scripts/evaluate.py` and from
  the nine reports (`fedshop200/rK`, `largerdfbench/rK`, `largerdfbench/motivation-rK`); the reports regenerated on
  wan from `results.csv` with the new code are identical to them. Nothing else changes. Then their line "Queries"
  corrected: q07 is no longer said to be missing from FeDivers, and the provenance is given per federation
  (FedShop200: the JoU and UoJ queries of FeDivers, the SERVICE-IRI ones unfolded from the JoU ones; LargeRDFBench:
  the other forms generated from the queries as written; the motivating example: written by hand from S6); the nine
  reports regenerated on wan from `results.csv` (`write_report` only, no judging).
- **Reference answers published (2026-12-05).** `fedshop200/truth/reference.tar.xz` (260 files, 25,203 rows),
  `largerdfbench/truth/reference.tar.xz` (35 files, 1,598,471 rows, with `L6.reference-source.txt`; since 2026-12-06,
  36 files, below) and
  `largerdfbench/motivation-truth/reference.tar.xz` (S6, 11 rows): the `GRAPH` references of the campaign as they are
  in `output-2026-12/<federation>/truth/reference/` on wan, one file per query (its iri form; the files of the other
  formulations are byte-identical copies, checked by MD5 for every query), without the flat references and without
  `C5-*.graph-nolimit.invalid` (the 14.7 MB that QLever streamed before its time limit). The number of rows of every
  file equals that of `ground-truth.log` (L6: 282,154, from Virtuoso, as `L6.reference-source.txt` says).
- **`scripts/check_values_before.py` (2026-12-05).** Every service variable of every Value/Service query is bound by a
  `VALUES` clause placed before its `SERVICE` clause, in the same group or an enclosing one, with no `UNDEF`: 0
  violations over the 722 `SERVICE` clauses with a variable (FedShop200 var-jou 280, var-uoj 280; LargeRDFBench var-jou
  79, var-uoj 79, motivating example 4); the iri forms have none. Under this condition both readings of `SERVICE` with
  a variable give the answers of the unfolded query, those of the iri query.
- **Rewritten reference queries for L5, L6 and C5 (2026-12-06).** These three LargeRDFBench queries join two graph
  patterns only through a `FILTER`. With `SERVICE` as `GRAPH`, QLever takes 46 min on L5 and does not finish L6 or C5
  without its `LIMIT` within 1 h; a replay on a slower machine got no reference for L5 either. Their references are now
  computed with rewritten `GRAPH` queries (`queries/largerdfbench/reference/`, `scripts/ground_truth.py`):
  - L6 (`L6.rq`): the gene side first, as its distinct chromosomes; exact on any data, since L6 is `SELECT DISTINCT`
    over the records' variables. 282,154 rows.
  - L5 (`L5.rq`): the same, then a join of LinkedTCGA-M on `BIND(STR(?lookupChromosome) AS ?chromosome)`, the band
    `FILTER` unchanged, and a join with the gene side that restores the multiplicities. Exact when every chromosome of
    LinkedTCGA-M is a string literal (24 values, checked). 190,575 rows.
  - C5 without `LIMIT` (`C5-nolimit.rq`): LMDB joined on `BIND(STR(?actor_name_en) AS ?actor_name)`. Exact when every
    `linkedmdb:actor_name` is a string literal (48,737 values, checked). 39,437 rows.
  - **Checks.** The references were computed on wan apart from the campaign (`/GDD/serval/tmp/truth-rewrite`; 6 min for
    C5, L5 and L6, most of it for C5 with its `LIMIT 500`). They equal, as bags, the campaign's references (L5 from
    QLever in 46 min, L6 from Virtuoso, C5 with `LIMIT`), the expected results of the Interoperable Edition (B5, B6),
    and Virtuoso 7.2.7's answer to C5 as written without `LIMIT` (2026-11-30). The three repetitions of LargeRDFBench,
    judged again with them (`evaluate.py`; no engine run), give the campaign's `results.csv` and `REPORT.md`, byte for
    byte: 3,072 runs, no change. C5, which had no reference without `LIMIT`, is now judged against one instead of on
    the endpoint (`answers_of_graph`), with the same outcomes.
  - **Published references.** `largerdfbench/truth/reference.tar.xz` holds L6 from `L6.rq` (QLever) in place of
    Virtuoso's answer, and C5 without `LIMIT` from `C5-nolimit.rq`; `L6.reference-source.txt` is removed. 36 files,
    1,637,908 rows (35 files and 1,598,471 rows before, + 39,437). L5 and C5 with `LIMIT` keep the campaign's files,
    equal as bags to the new ones. The archive is built by the same command as before, which rebuilds the former one
    byte for byte. `largerdfbench/truth/ground-truth.log` ends with the lines of the new computation. The campaign's
    directory on wan, `output-2026-12`, keeps its references of C5, L5 and L6.
- **LargeRDFBench L4 corrected and run again (2026-12-06).** L4 applies `REGEX` to `?country`, the object of
  `dbpedia:country`, whose 15 values in LinkedTCGA-A are IRIs: a type error in SPARQL 1.1, so the query as written had
  no answer (reference: 0 rows), and every engine that sends the `FILTER` with its pattern was correct with 0 rows.
  Virtuoso casts the IRI to a string, which gives the expected result of the Interoperable Edition (B4, 397,204 rows).
  L4 is corrected with `REGEX(STR(?country), …)` (`queries/README.md`, `scripts/generate_queries.py`) and was run again
  in the campaign.
  - **Checks before the runs.** With the documented sources, the generator changes the 5 files of L4 only, by `STR`
    only; the 875 other queries are identical. The reference of the corrected query (`ground_truth.py`, 397,204 rows)
    is the same for the four forms and their flat versions, and equals B4 as bags.
  - **The rerun.** Everything it changed was first copied to `/GDD/serval/tmp/l4-fix/backup` on the server. The script
    `prepare_rerun.sh` corrected the 32 L4 queries of the working directories (`truth`, `r1`–`r3`; `queries/` and
    `queries-paths/`) as in `queries/` and replaced the L4 references. It removed the 32 L4 rows of each
    `runs/runs.csv`, moving their run files to the backup, and removed the `runs/<engine>.done` markers. The endpoint
    was started again from the campaign's directory, since its proxy had been started for another experiment and
    logged elsewhere. `snakemake -c1 -R run largerdfbench` then ran the 96 L4 runs: `run_engines.py` skips the runs
    in `runs.csv`, which leaves 4 forms × 8 engines × 3 repetitions. The `service-iri` form is included, so that no L4
    row comes from the former query. Snakemake then judged the three repetitions again and computed their traces,
    and the summary was made again.
  - **Outcome.** Outside L4, `results.csv`, `exec-times.csv`, `failures.csv` and `trace-runs.csv` of the three
    repetitions are unchanged (992 runs each), and so is `summary/cases.csv` (the 23 rows that change are L4's). In L4,
    one outcome changes, the same in the three repetitions: the Virtuoso client on `svc` and `pure` was correct with
    0 rows and now times out. The 15 correct runs of each repetition return the 397,204 rows of the reference, in 3 to
    16 s instead of 1 to 4 s.
  - **Published references.** `largerdfbench/truth/reference.tar.xz` holds the reference of the corrected L4: 36 files,
    2,035,112 rows. `ground-truth.log` ends with its lines.
- **The flat versions are no longer computed with the reference answers (2026-12-06).** They are not reference
  answers: every query of the campaign has its `GRAPH` reference (LargeRDFBench 128, FedShop200 540, the motivating
  example 2), and LargeRDFBench was judged in the campaign without any flat file. `scripts/ground_truth.py` computes them
  only with `--flat`, for the forms that `scripts/check_assignment.py` reads (rule `check_assignment`). `scripts/evaluate.py`
  no longer falls back on a flat reference in a working directory with `GRAPH` references: a missing one stops the
  evaluation. No outcome of the campaign changes. The check of the source assignments is kept:
  `fedshop200/truth/assignment.md` (q07i) and `largerdfbench/truth/assignment.md` (C4, from the check of 2026-11-30 on
  QLever and Virtuoso 7.2.7, `formulations-qlever.md` and `formulations-virtuoso.md`).
- **The motivating example** (`largerdfbench/motivation-*`): S6 as var-jou and var-uoj queries written by hand
  from S6 as written (`queries/largerdfbench/motivation/`); the generated var-jou and var-uoj S6 are the same
  queries up to layout.
- **QLever merges numeric literals (LargeRDFBench, DBPedia-Subset).** QLever stores numeric literals by value, so
  the index has 1,003,737,267 triples, 222,908 fewer than the data (all in DBPedia-Subset). The engines and the
  reference answers read the same endpoint, so the judgement is not affected (`data-stats/README.md`). FedShop200 is
  not affected.
- The answers of the engines, the proxy logs and the traces stay on the server; this directory holds the per-run
  results (`README.md`).
