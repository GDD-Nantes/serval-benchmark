# SERVAL: queries, containers, and measures

This page specifies the benchmark: the federations and their endpoint, the queries, the containers in which the
endpoint and the engines run, and the measures taken on every run. Links are relative to the root of an installation of
this repository. `serval-data/` (data, indexes, image archive) and `output/` (runs, logs, traces) are created by the
steps of the [main README](../README.md) and are not part of the repository; the settings below are those of
[`config/config.yaml`](../config/config.yaml).

Terms: each formulation of a query counts as a **query** of its own (636 in all); a **run** is the execution of a query by
an engine; a **repetition** runs every engine on every query once.

## 1. Federations and endpoint

| | LargeRDFBench (Interoperable Edition) | FedShop200 |
|---|---|---|
| Members | 13 named graphs ([`graphs-largerdfbench.txt`](../endpoint/graphs-largerdfbench.txt)) | 200 named graphs ([`graphs-fedshop200.txt`](../endpoint/graphs-fedshop200.txt)) |
| Size | 1,003,737,267 triples in the index (1,003,960,175 in the data, see below) | 43,159,410 quads |
| QLever index | [`serval-data/qlever/largerdfbench/`](../serval-data/qlever/largerdfbench/) | [`serval-data/qlever/fedshop200/`](../serval-data/qlever/fedshop200/) |
| QLever port (`qlever_port`) | 7011 | 7001 |
| Proxy port (`proxy_port`) | 7013 | 7003 |
| Repetitions | 3 | 3 |

Each federation is one QLever index in which every member is a named graph. The SERVAL proxy
([`endpoint/serval_proxy.py`](../endpoint/serval_proxy.py)) serves one SPARQL endpoint per member, in two forms:
`http://localhost:<proxy port>/?default-graph-uri=<graph>`, used in the queries, and
`http://localhost:<proxy port>/<name>/sparql`, used by Comunica, whose HTTP client drops the query string of endpoint
IRIs. The proxy forwards at most 8 requests at once to QLever (`endpoint.cap`); the others wait for a slot.

**QLever merges some triples of LargeRDFBench.** QLever stores numeric literals by value: two distinct literals of the
same numeric value (e.g., `xsd:float` and `xsd:double`) are one term, and two triples that differ only there are one
triple; lexical forms and datatypes are not kept. In LargeRDFBench, 222,908 triples of DBPedia-Subset (0.02 % of the
federation) are merged: the index has 42,626,701 triples in that member, against 42,849,609 in the data, as Virtuoso
loads it and as the LargeRDFBench authors count it; the 12 other members and FedShop200 are not affected
([`results/data-stats/README.md`](../results/data-stats/README.md)). The engines and the reference answers read the
same endpoint, so the judgement of a run is not affected; but an answer of the endpoint can differ from the RDF data:
C7 has 92 reference answers, against 112 in the expected results of the Interoperable Edition.

## 2. Queries

| Formulation | Code | LargeRDFBench | FedShop200 | Source assignment |
|---|---|---|---|---|
| iri | `svc` (LargeRDFBench), `pure` (FedShop200) | [`as-written/`](../queries/largerdfbench/as-written/) 32, the queries as written | [`service-iri/`](../queries/fedshop200/service-iri/) 180 | FedShop200: exact; LargeRDFBench: its authors'; constant `SERVICE` IRIs joined by `UNION` |
| var-jou | `jou` | [`gp-aware/`](../queries/largerdfbench/gp-aware/) 32 | [`gp-aware/`](../queries/fedshop200/gp-aware/) 180 | the same; `VALUES ?g {…} SERVICE ?g {…}`, one set of members per graph pattern |
| var-uoj | `uoj` | [`result-aware/`](../queries/largerdfbench/result-aware/) 32 | [`result-aware/`](../queries/fedshop200/result-aware/) 180 | the same; one `VALUES` row per combination of members |
| (none) | – | [`base/`](../queries/largerdfbench/base/) 32 | [`base/`](../queries/fedshop200/base/) 180 | the benchmark's query, not run |

- **Queries:** LargeRDFBench 3 × 32 = 96 (S1–S14, C1–C10, L1–L8), FedShop200 3 × 180 = 540 (18 templates × 10 instances
  `a`–`j`), 636 in all. LargeRDFBench's generated [`service-iri/`](../queries/largerdfbench/service-iri/) queries are
  its queries as written up to braces and blanks, and are not run (`queries/README.md`). LargeRDFBench L4 is
  corrected (since 2026-12-06): `REGEX(STR(?country), …)` in place of `REGEX(?country, …)`, an IRI
  (`queries/README.md`).
- **Files:** one file per query, `<query>.rq` (base queries: `<query>.sparql`), members written as proxy endpoints.
  Before a repetition, [`scripts/workdir.py`](../scripts/workdir.py) copies them into its working directory
  `output/<federation>/r<k>/` as `queries/<query>-<code>.rq` (the text sent to the engines) and
  `queries-paths/<query>-<code>.rq` (the same, members addressed by path, for Comunica).
- **Provenance and generation:** [`queries/README.md`](../queries/README.md). **Reference answers** (the iri query
  with `SERVICE` evaluated as `GRAPH`, evaluated by the endpoint; the flat version only for an optional check):
  [main README](../README.md#reference-answers).
- [`queries/largerdfbench/motivation/`](../queries/largerdfbench/motivation/) holds the motivating example of the paper
  (S6 with the source assignment of its authors), outside the workloads.

## 3. Containers

All containers run on one server: the endpoint on cores 0–7, the engines on cores 8–15 (`endpoint.cpus`,
`engines.cpus`).

| Container | Image | Role | Network, port | Cores, memory | Started by |
|---|---|---|---|---|---|
| `serval-qlever-largerdfbench`, `serval-qlever-fedshop200` | QLever | the endpoint of a federation | published on `127.0.0.1:7011`, `127.0.0.1:7001` | 0–7; QLever limits itself to 16 GB (`endpoint.memory`; 6 GB for the campaign of 2026-11) | `python3 scripts/endpoint.py start <federation>` |
| (none: a process on the host) | – | the SERVAL proxy in front of the endpoint | 7013, 7003 | 0–7 (`taskset`) | the same command |
| `serval-engine` | `serval/engines:2026-12-01` | one run of a client engine; removed after the run | host network | 8–15; 16 GB, no swap (24 GB for the campaign of 2026-11) | [`scripts/run_engines.py`](../scripts/run_engines.py), for every run |
| `serval-qlever-client` | QLever | QLever as an engine: a SPARQL server without data | host network, 7051 | 8–15; 16 GB, no swap (24 GB for the campaign of 2026-11) | `python3 engines/clients.py start` |
| `serval-virtuoso-client` | Virtuoso 7.2.17 | Virtuoso as an engine: a SPARQL server without data | host network, 7031 (isql 7032) | 8–15; 16 GB, no swap (24 GB for the campaign of 2026-11) | `python3 engines/clients.py start` |

### Images

| Image | Identifier | Source |
|---|---|---|
| `serval/engines:2026-12-01` | built from [`engines/Dockerfile`](../engines/Dockerfile) by [`engines/build.py`](../engines/build.py); archive `serval-data/images/serval-engines-2026-12-01.tar.gz`, loaded by `python3 scripts/images.py` | every engine and runtime at its latest release on 2026-12-01 ([`engines/README.md`](../engines/README.md)) |
| QLever v0.6.0 | `adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8` (Docker tag `commit-6c5861a652`, git `6c5861a`, the release v0.6.0), also the base of the engine image | Docker Hub, pulled by `scripts/images.py` |
| Virtuoso 7.2.17 | `openlink/virtuoso-opensource-7@sha256:2a9914b95f8a52927a73947c87ec2727f78f87d38e41c38c379efb121f9cbed1` (tag `7.2.17-r25-g6eb68b6-ubuntu`, the release binary 7.2.17.3243; the floating tag `7.2.17` holds a 7.2.18-dev build) | Docker Hub, pulled by `scripts/images.py` |

The campaign of 2026-11 used `serval/engines:2026-11-12` (image ID `sha256:35abdb111a38…`; rebuilt from the publishers'
releases, it has the same files: [`results/engine-image-check.md`](../results/engine-image-check.md)), QLever git
`a96c6ce` (`adfreiburg/qlever@sha256:cdb1516d…`) and Virtuoso 7.2.7 (`results/SETUP.md`).

The engine image holds Temurin JDK 25.0.5.1+2, Node.js 26.14.0, and the client engines under `/opt/serval/`
([`engines/README.md`](../engines/README.md) gives their versions). Its environment empties `HTTP_PROXY`,
`HTTPS_PROXY` and their lower-case forms, so that the engines reach the endpoint directly; the clients' containers do
the same with `-e`.

### Commands

The exact commands, as the scripts issue them (`$PWD` is the root of the installation).

**Endpoint** ([`scripts/endpoint.py`](../scripts/endpoint.py); `FED=largerdfbench QPORT=7011 PPORT=7013`, or
`FED=fedshop200 QPORT=7001 PPORT=7003`). QLever: memory 16 GB (`-m`, `endpoint.memory`; 6 GB for the runs in
`results/`), result cache disabled (`-c "0 B"`,
`disable-caching=true`), query timeout 600 s (`-s`), 8 queries at once (`-j`), access token `serval` (`-a`, which the
proxy uses to read QLever's active queries):

    docker run -d --name serval-qlever-$FED -u $(id -u):$(id -g) -p 127.0.0.1:$QPORT:$QPORT \
      -v $PWD/serval-data/qlever/$FED:/data -w /data --cpuset-cpus 0-7 --entrypoint /qlever/qlever-server \
      adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8 \
      -i $FED -p $QPORT -m "16 GB" -c "0 B" -s 600s -j 8 -a serval --set-runtime-parameter disable-caching=true

The proxy reaches QLever at the container's own address (`docker inspect -f '{{range
.NetworkSettings.Networks}}{{.IPAddress}}{{end}}' serval-qlever-$FED`), not through Docker's port forwarding:

    taskset -c 0-7 python3 endpoint/serval_proxy.py --port $PPORT --upstream http://<container address>:$QPORT \
      --log output/$FED/endpoint/proxy.log --trace output/$FED/endpoint/trace.jsonl --max-concurrent 8 \
      --graphs endpoint/graphs-$FED.txt --backend-token serval

`endpoint.py start` then reads the index files once (page cache) and checks that a member endpoint answers without
added delay or refused calls ([`endpoint/check_endpoint.py`](../endpoint/check_endpoint.py)).

**A client engine** ([`scripts/run_engines.py`](../scripts/run_engines.py), `boxed_args`), in the working directory
`WORK=$PWD/output/<federation>/r<k>`. The timeout runs inside the container: `timeout` sends SIGTERM after 120 s, and
SIGKILL 10 s later. Every engine has a container of 16 GB (`engines.memory`) and an own memory limit of 12 GB
(`engines.work_memory_gb`), with room for its runtime: the JVM heap of the Java engines (`JAVA_TOOL_OPTIONS`) and
Node.js's heap for Comunica (`NODE_OPTIONS`). The campaign of 2026-11 had a container of 24 GB, a JVM heap of 15.7 GB
(`-Xmx16088m`, what the JVM takes on the server without a container) and Node.js's default heap of 4.1 GB.

    docker run --rm --name serval-engine --network host --cpuset-cpus 8-15 --memory 16g --memory-swap 16g \
      -u $(id -u):$(id -g) -v $WORK:$WORK -w $WORK -e JAVA_TOOL_OPTIONS=-Xmx12g \
      -e NODE_OPTIONS=--max-old-space-size=12288 serval/engines:2026-12-01 timeout -k 10 120 bash -c "$COMMAND"

where `$COMMAND` is, for the query `Q=queries/<query>-<code>.rq` and the answer file `R=runs/<query>-<code>-<engine>.json`:

| Engine | `$COMMAND` |
|---|---|
| Jena 6.3.0 | `java -cp '/opt/serval/jena/lib/*' arq.query --results=json --query $Q > $R` |
| RDF4J 6.1.0 | `java -cp '/opt/serval/rdf4j/lib/*:/opt/serval/runners/build' Rdf4jRun rdf4j $Q $R runs/members.txt` |
| FedX 6.1.0 | `java -Dtimeout=120 -cp '/opt/serval/rdf4j/lib/*:/opt/serval/runners/build' Rdf4jRun fedx $Q $R runs/members.txt` |
| FeDivers-exec | `java -jar /opt/serval/fedx-custom/custom-fedx.jar --json --timeout 120000 --block-size 30 --union-workers 1000 --join-workers 1000 --lj-workers 1000 -o $R -f $Q --fm=<member> …` (one `--fm` per line of `runs/members.txt`) |
| HeFQUIN 0.0.14 | `/opt/serval/hefquin/HeFQUIN-0.0.14/bin/hefquin --query $Q --federationDescription runs/federation.ttl --results=JSON > $R` |
| Comunica 5.5.1 | `node /opt/serval/comunica/engines/query-sparql/bin/query.js -f queries-paths/<query>-<code>.rq --serviceAllowVariableTargets -t application/sparql-results+json > $R` |

`runs/members.txt` lists the member endpoints, one per line, and `runs/federation.ttl` describes them for HeFQUIN
([`scripts/make_federation.py`](../scripts/make_federation.py)); `run_engines.py` writes both. `Rdf4jRun` is
[`engines/runners/Rdf4jRun.java`](../engines/runners/Rdf4jRun.java). FedX's own query timeout (30 s by default) is raised
to that of the runs; every other engine keeps its default configuration. That configuration, for each engine, and how
to read it from the image: [`engines/defaults/README.md`](../engines/defaults/README.md).

**The clients** ([`engines/clients.py`](../engines/clients.py)), started once, not per run; `NOPROXY` stands for
`-e HTTP_PROXY= -e http_proxy= -e HTTPS_PROXY= -e https_proxy= -e NO_PROXY=localhost,127.0.0.1
-e no_proxy=localhost,127.0.0.1`. The QLever client has an index of one triple
([`serval-data/clients/qlever/`](../serval-data/clients/qlever/), built by `clients.py setup`) and the settings of the
endpoint, except its memory: 12 GB, as every engine (6 GB for the campaign of 2026-11):

    docker run -d --name serval-qlever-client --network host NOPROXY --cpuset-cpus 8-15 --memory 16g --memory-swap 16g \
      -u $(id -u):$(id -g) -v $PWD/serval-data/clients/qlever:/data -w /data --entrypoint /qlever/qlever-server \
      adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8 \
      -i engine -p 7051 -m "12 GB" -c "0 B" -s 600s -j 8 --set-runtime-parameter disable-caching=true

The Virtuoso client has an empty database ([`serval-data/clients/virtuoso/`](../serval-data/clients/virtuoso/)) and the
configuration [`engines/virtuoso-client.ini`](../engines/virtuoso-client.ini), written at each start with
`MaxQueryMem = 9G`: with its 340,000 buffers of 8 KB (2.6 GB), the 12 GB of an engine (6G for the campaign of 2026-11);
its SPARQL user is then granted
`SPARQL_LOAD_SERVICE_DATA`, `select` on `DB.DBA.SPARQL_SINV_2` and `execute` on `DB.DBA.SPARQL_SINV_IMP`, which Virtuoso
requires to execute `SERVICE` clauses:

    docker run -d --name serval-virtuoso-client --network host NOPROXY --cpuset-cpus 8-15 --memory 16g \
      --memory-swap 16g -u $(id -u):$(id -g) -v $PWD/serval-data/clients/virtuoso:/serval-db -w /serval-db \
      --entrypoint /opt/virtuoso-opensource/bin/virtuoso-t openlink/virtuoso-opensource-7@sha256:2a9914b9… \
      +foreground +configfile /serval-db/virtuoso.ini

A run of a client sends the query over HTTP, from the host (`run_engines.py`, `server_args`); the harness stops `curl`
after 120 s, and a status other than 200 is an error:

    curl -s --noproxy '*' -m 125 -o $R -w '%{http_code}' -H 'Expect:' -H 'Accept: application/sparql-results+json' \
      --data-urlencode query@$Q http://127.0.0.1:7051/      # Virtuoso: http://127.0.0.1:7031/sparql

## 4. A run

[`scripts/run_engines.py`](../scripts/run_engines.py) runs one engine at a time, in the order Jena, RDF4J, FedX,
FeDivers-exec, HeFQUIN, Comunica, QLever (client), Virtuoso (client) for each query. Before every run:

1. it waits until the endpoint is idle: no request in progress or queued at the proxy, and no query executed by QLever
   (`?cmd=serval-status` of the proxy). If the endpoint is still busy after 660 s (`endpoint.idle_max`), it restarts the
   endpoint once and waits again. Requests of an earlier run are thus never executed or counted during this one;
2. it clears the endpoint's cache (`?cmd=clear-cache`; also that of the QLever client before a QLever run) and deletes
   HeFQUIN's persistent cache (`cache/`).

It then records the start `s` (UTC epoch seconds), runs the engine, and records the end `t`. The answers go to
`runs/<query>-<code>-<engine>.json` (SPARQL JSON results), the standard error to `.err`, and `query, form, engine, exit
code, s, t` to `runs/runs.csv`. Exit codes: those of the engine; 124 when the timeout stopped it, 137 when it had to be
killed. After a timeout of QLever or Virtuoso, which keep executing the query, both clients are restarted. The harness
then pauses 1 s.

## 5. Measures

### Per run

| Measure | Definition | File, column |
|---|---|---|
| **Outcome** | **correct**: the answers equal the reference answers of the query, as multisets (details below); **wrong**: other answers; **error**: a non-zero exit code, or answers that cannot be parsed; **timeout**: exit code 124, or 137 after at least 120 s | `results.csv`, `outcome` |
| **Answers** | rows of the engine's SPARQL JSON results, duplicates included | `results.csv`, `answers` |
| **Process time** | `t − s`: from the call of `docker run` (clients: `curl`) to its return. For the client engines, it includes the start of the container and of the runtime (JVM, Node.js), the loading of the engine, the planning, the execution, the writing of the answers, and the exit; for QLever and Virtuoso, already running, only the HTTP exchange | `results.csv`, `seconds`; `exec-times.csv`, `wall` |
| **Execution time** | `answered − first`, where `first` is the earliest arrival at the proxy among the run's HTTP calls (the completion time of a log line minus its duration), and `answered` the last modification time of the answer file, both from `s`. It leaves out the start-up and the exit, which depend on the engine's runtime, not on how it executes `SERVICE` queries. Undefined for a run without requests or without answer file | `exec-times.csv`, `exec` (with `first`, `last`: completion of the last request, `answered`) |
| **HTTP calls** | the requests logged by the proxy whose completion lies in `[s, t + 1 s]`, except `?cmd=clear-cache`: data requests, probes, service descriptions (`GET` without query), and failed requests alike | `results.csv`, `requests` |
| **Failed calls** | those of the HTTP calls with a status other than 200 | `results.csv`, `non200` |
| **Data received** | the sum of the response body sizes of the HTTP calls (bytes the proxy sent to the engine, headers excluded), in MB (10⁶ bytes). The body is in the result format and the content encoding that the engine negotiates with the endpoint: deflate-compressed for RDF4J, FedX, FeDivers-exec, and Comunica, XML for Virtuoso, JSON otherwise ([`engines/defaults/README.md`](../engines/defaults/README.md#requests-to-the-endpoint-result-format-and-compression)) | `results.csv`, `mb` |
| **Data sent** | the sum, over the HTTP calls, of the length of the request target plus the request body, in MB | `results.csv`, `req_mb` |

The files are those of a repetition, `output/<federation>/r<k>/`, written by
[`scripts/evaluate.py`](../scripts/evaluate.py) (`results.csv`, and `REPORT.md`) and
[`scripts/exec_times.py`](../scripts/exec_times.py) (`exec-times.csv`), both from the proxy log; the paper's are in
[`results/<federation>/r<k>/`](../results/). Times are in seconds. Because each run starts on an idle endpoint, the
requests in its window are its own. These measures are checked end to end against a fake engine whose instants and
transfers are known ([`tests/README.md`](../tests/README.md)).

**Correct answers.** The reference answers of a query are those of its iri query (LargeRDFBench: the query as written
by its authors; FedShop200: the SERVICE-IRI query) with every `SERVICE` evaluated as `GRAPH` on its member, the same for
all its formulations (`scripts/ground_truth.py`; time limit `reference_timeout`, 1 h per query;
[main README](../README.md#reference-answers)). LargeRDFBench L5, L6 and C5 without its `LIMIT`, which join two graph
patterns only through a `FILTER`, are evaluated with rewritten `GRAPH` queries with the same answers
(`queries/largerdfbench/reference/`, since 2026-12-06). In every query of both federations, at most one `SERVICE` clause may
address a member with blank nodes, and no reference answer holds one (`truth/blank-nodes.md`), so these are the answers
of the query; and every service variable is bound by a `VALUES` clause placed before its `SERVICE` clause
(`scripts/check_values_before.py`), so both readings of `SERVICE` with a variable give them for the Value/Service
queries too. They are published in `results/<federation>/truth/reference.tar.xz`, one file per query. The flat version of a query is the query with
its `SERVICE` clauses and the `VALUES` clauses binding service variables removed, evaluated over the union of the
members. It is not needed to judge the runs, and is computed only by the optional check of `scripts/check_assignment.py`
(rule `check_assignment`, since 2026-12-06). That check tells whether the federated query, with its source assignment
and decomposition, has the answers of the original query: it differs on LargeRDFBench C4 (4,117 answers lost by the
authors' assignment) and FedShop200 q07i (an `OPTIONAL` inside `SERVICE`; `results/*/truth/assignment.md`). Answers are compared as multisets, the service variables (`?__g…`)
ignored: each solution must occur as often as in the reference answers (since 2026-12-04; as sets before, when the flat
version, which counts a triple once even when several members hold it, was the reference of FedShop200).
Duplicates are therefore wrong whenever the reference has none, in particular under `SELECT DISTINCT`. Numeric literals are compared by value (`32` and `32.0` as
`xsd:decimal` are equal), the parts of a `GROUP_CONCAT` value with an explicit separator are compared sorted, and the
order of the answers is never compared. For a query whose last clause is `LIMIT n`, the answers must be included in the
reference answers without `LIMIT` (no solution more often than there), number at most `n`, and either number `n` or be all of them, since ties in
`ORDER BY` make the exact prefix engine-dependent. The rules for a `LIMIT` inside the query, and for a reference without
`LIMIT` that the endpoint could not compute (LargeRDFBench C5), are in the header of
[`scripts/evaluate.py`](../scripts/evaluate.py). Why each failed run failed, from its standard error or from the
difference of its answers: `failures.csv` ([`scripts/failures.py`](../scripts/failures.py)).

### Per query

An engine has one run of a query per repetition, three in both federations. Its result on the query is its **median run**
([`scripts/summarize.py`](../scripts/summarize.py), `combine`):

- if more than half of its runs are correct, the correct runs are sorted by execution time and the run of rank
  ⌊n/2⌋ (from 0) is taken, n being the number of runs: a failed run counts as infinitely slow;
- otherwise, the engine's result on the query takes the most frequent failure (ties: wrong, then error, then timeout), and among its runs the
  one of median number of HTTP calls.

The outcomes of all runs and the repetition of the median run are kept: [`results/summary/cases.csv`](../results/summary/cases.csv)
(`outcomes`, `rep`).

### Per engine and formulation

Over the queries of a federation and a formulation ([`results/summary/outcomes.md`](../results/summary/outcomes.md), the
explorer in [`docs/`](../docs/index.html)):

- **correct, W, E, T:** the number of queries of each outcome;
- **median and total execution time** of the correct answers;
- **virtual best engine (VBE):** for each query, the smallest execution time among the engines that answer it
  correctly; the VBE answers correctly every query that at least one engine answers correctly;
- **ratio to the VBE** ("median × best" in the explorer): the median, over the correct answers of an engine, of its
  measure divided by that of the VBE; **best on:** the number of queries on which the engine's measure equals the VBE's;
- **cactus plot:** the execution times of the correct answers of each engine, in increasing order (times below 0.01 s
  drawn at 0.01 s). The explorer draws the same for the process time, the HTTP calls (from 1), and the data received
  (from 100 bytes), and shows the process time of a failed query.

### From the trace

The proxy's trace (`output/<federation>/endpoint/trace.jsonl`) has one record per request: arrival and completion
(epoch seconds), member, status, response bytes, wait for a slot (ms), and the full query text.
[`scripts/trace_metrics.py`](../scripts/trace_metrics.py) assigns each request to the run during which it arrived and
classifies it ([`scripts/infer_strategy.py`](../scripts/infer_strategy.py)): a **data** request; a **probe**, which is
a `SELECT (COUNT(…) AS ?x)` query when the query has no aggregate, an `ASK` with no constant outside the query, or a
query ending in `LIMIT 1` with at most three variables and no constant of the query; a service **description**. A data
request is **repeated** when the same text was sent to the same member earlier in the run. For each run
(`trace-runs.csv`):

| Column | Definition |
|---|---|
| `exec` | the execution window: the execution time when defined, else from the first request to the end of the process |
| `data`, `probes`, `repeated` | the number of data requests, of probes, and of repeated data requests |
| `busy`, `busy_share` | the time, within the window, during which at least one request of the run is at the endpoint (queued or served); `busy / exec`: the rest is time spent in the engine alone |
| `work_s`, `probe_work`, `repeated_work` | the endpoint work: the sum over requests of their service time (completion − arrival − wait); the part of it spent on probes, and on repeated requests |
| `wait` | the sum of the waits for a slot (beyond 8 requests in flight) |
| `after`, `after_requests` | endpoint work done after the engine's process ended, and the number of such requests (requests abandoned by a stopped engine) |
| `bytes`, `answers` | response bytes; the answers of the run |

[`results/summary/traces.md`](../results/summary/traces.md) summarizes them per engine and formulation.

## 6. Where the files are

| Path | Content |
|---|---|
| [`config/config.yaml`](../config/config.yaml) | timeout, cores, memory, ports, repetitions, workloads, engines |
| [`queries/`](../queries/) | the queries (Sect. 2) |
| [`endpoint/`](../endpoint/) | the proxy, the endpoint check, the member lists |
| [`engines/`](../engines/) | the engine image (`Dockerfile`, which fetches every engine from its publisher; `build.py`; `compare_images.py`), `Rdf4jRun`, the Virtuoso client's configuration, the default configuration of every engine ([`engines/defaults/`](../engines/defaults/)) |
| [`serval-data/download/`](../serval-data/download/) | the Zenodo archives of the federations |
| [`serval-data/qlever/`](../serval-data/qlever/) | the QLever indexes |
| [`serval-data/images/`](../serval-data/images/) | the archive of the engine image |
| [`serval-data/clients/`](../serval-data/clients/) | the data directories of the QLever and Virtuoso clients |
| `output/<federation>/r<k>/` | a repetition: `queries/`, `queries-paths/`, `runs/` (answers, standard errors, `runs.csv`), `results.csv`, `exec-times.csv`, `failures.csv`, `trace-runs.csv`, `REPORT.md` |
| `output/<federation>/truth/` | the reference answers (`reference/`; published in `results/<federation>/truth/reference.tar.xz`) |
| `output/<federation>/endpoint/` | `proxy.log` (one line per request) and `trace.jsonl` (with the query text) |
| [`results/`](../results/) | the results of the paper, in the same layout ([`results/README.md`](../results/README.md)) |
| [`tests/`](../tests/) | the end-to-end tests of the measures: stub endpoint, fake engine, checks, mutation tests |
