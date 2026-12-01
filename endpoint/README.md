# SERVAL Endpoints

A SERVAL federation is emulated by one SPARQL server that holds every member as a named graph, behind a proxy that exposes one SPARQL endpoint per member. All engines query the same endpoints, under the same conditions.

## Backend: QLever

- **Server:** QLever v0.6.0 (`adfreiburg/qlever@sha256:3a777f06…`, the latest release on 2026-12-01; git `a96c6ce` for the runs in `results/`), run with the result cache disabled (`--set-runtime-parameter disable-caching=true`, and `-c "0 B"`), a query timeout of 600 s (`-s 600s`), the memory of `endpoint.memory` in `config/config.yaml` (`-m`; 16 GB since 2026-11-30, 6 GB for the runs in `results/`), and 8 simultaneous queries (`-j 8`, see below). The cache is also cleared before every run with `?cmd=clear-cache`.
- **Result cache:** QLever caches the results of plan subtrees (index scans, joins, whole queries) across queries. A cache of size 0 (`-c "0 B"`) does not disable it: empty results, of size 0, are still stored and served (a repeated request with an empty answer took 3 ms instead of 17 ms), and every operation goes through the cache, on which concurrent queries contend: 8 simultaneous heavy queries took 6–8 s each instead of 0.2 s, burning 21 times the CPU they need. `disable-caching=true` bypasses the cache entirely (measured on 2026-10-28).
- **FedShop200 data:** the N-Quads of the FedShop benchmark (Zenodo record 12204740). The index holds 43,159,410 distinct quads in 200 named graphs (`http://www.vendorN.fr/`, `http://www.ratingsiteN.fr/`), about 1.2 GB.
- **Acceptance test:** 9 `owl:sameAs bsbm:Product136030` triples over the union of the graphs, and 1 in `http://www.vendor3.fr/`.
- **Idle status (2026-11-09):** `?cmd=serval-status` is answered by the proxy (not logged) with `{"in_progress", "queued", "backend_active"}`: requests sent to QLever and not finished, requests waiting for a slot, and queries QLever executes (its restricted `?cmd=dump-active-queries`; QLever is started with the access token `-a serval`, given to the proxy with `--backend-token`). The harness waits until all three are 0 before every run. A request whose client has gone while it waited for a slot is not sent to QLever (logged with status 499).
- **Scripts.** `scripts/index.py download|build FED` downloads the data from Zenodo (checked by MD5) and builds the index with the QLever image above (`adfreiburg/qlever@sha256:cdb1516d…`, git `a96c6ce`); `endpoint/build-index.sh fedshop200|largerdfbench [DATA]` does the same by hand. `scripts/endpoint.py start|stop|restart|status|check FED` starts QLever with these settings and the proxy in front of it, on the ports of `config/config.yaml` (FedShop200: QLever 7001, proxy 7003; LargeRDFBench: 7011, 7013).
- **LargeRDFBench data:** the Interoperable Edition (Zenodo record 22140177), each of the 13 datasets as the named graph `http://example.org/<dataset>`; 1,003,737,267 triples, an index of about 20 GB.
- **Literals: QLever stores numeric literals by value.** Two distinct numeric literals of the same value are one term (`xsd:float` and `xsd:double`, `xsd:decimal`, the integer types), lexical forms and datatypes are not kept, and two triples that differ only in such a literal are one triple. LargeRDFBench: DBPedia-Subset has 42,626,701 triples in the index, against 42,849,609 in the data as Virtuoso loads it and as the LargeRDFBench authors count it; 222,908 triples (0.02 % of the federation) are merged, none in the 12 other members; FedShop200 is not affected (`results/data-stats/README.md`). The engines and the reference answers read the same endpoint, so the judgement of a run is not affected, but the endpoint's answers can differ from the RDF data: C7 has 92 reference answers, against 112 in the expected results of the Interoperable Edition.
- **Result formats.** QLever's TSV results turn a tab inside a literal into a space (LargeRDFBench S9, C1). A query that reaches the time limit while its result is being written gets status 200, with an error message appended to the incomplete result (C5, 2026-11-30). In JSON, that message makes the result invalid, so the error is detected. The scripts read JSON results.

### Parallel access

The emulated federation must serve requests in parallel, as independent endpoints would, and it must never refuse them.

- **QLever processes one query at a time by default.** Its option `-j` (`--num-simultaneous-queries`) defaults to 1, so a QLever started without it serializes every request of every member, and the parallelism of an engine only overlaps network latency. Under bursts of thousands of requests, the waiting queue grows until QLever closes connections without answering. The first campaigns of SERVAL ran in this setting (2026-10-27).
- **Settings for SERVAL.** Run QLever with `-j N`, and the proxy with the same cap of N concurrent requests to QLever. The proxy queues further requests, so that overload becomes waiting time, measured as part of the engine's run, instead of refused connections. N is a parameter of the benchmark, reported with the results.
  - **Value of N: 8**, on the server used for the campaigns since 2026-10-28 (16 cores, AMD EPYC 7513, 62 GB of RAM). Replaying, with K concurrent clients through the proxy (QLever `-j 16`, proxy cap 16, cache disabled), 2,000 light GET sub-queries logged from the engines, and a heavy sub-query (a `COUNT(*)` sent by Comunica on q02a):

    | K | 1 | 2 | 4 | 8 | 16 |
    |---|---|---|---|---|---|
    | light: requests/s | 69 | 136 | 250 | 421 | 458 |
    | light: median latency (ms) | 15.5 | 15.6 | 16.4 | 19.5 | 33.9 |
    | heavy: requests/s | 4.5 | 10.4 | 19.8 | 33.8 | 41.4 |
    | heavy: median latency (ms) | 231 | 193 | 202 | 231 | 377 |

    Both scale almost linearly up to K = 8, then level off. N = 8 is the knee of the curves, and it leaves half of the cores to the engines, which run on the same server. No request failed in any setting; the proxy costs about 4 % (measured with the cache enabled: 387 and 451 requests/s straight to QLever at K = 8 and 16, against 371 and 435 through the proxy).
  - **On a laptop** (8 cores, Docker VM with 7.7 GB), with the cache enabled, throughput peaked at 2 to 4 simultaneous queries; this measurement predates the cache finding and should be redone with `disable-caching=true`.
  - **Consequence:** the emulated federation has the capacity of one server, far below that of independent endpoints. Engines that send hundreds of requests at once gain less from parallelism than they would on a real federation; results must be read with N.
  - **Memory:** `-m` is the memory available for query processing, shared by the simultaneous queries. It must allow N queries at once, which the sub-queries of SERVAL allow, since they are small.
  - **Operating system:** the accept queue of the proxy's socket is capped by the operating system (see below), and Docker's CPU and memory limits apply to QLever.
- **Checking the setting.** Send N, then 2N, simultaneous queries through the proxy. No request may fail, and the throughput should grow up to N.
- **The cap is implemented:** `serval_proxy.py --max-concurrent N` sends at most N requests to QLever at once, and makes the others wait for a slot. The wait is logged (column 9), and it counts in the request's duration. Service descriptions and `clear-cache` commands do not take a slot. A unit test checks that the backend never sees more than N requests at once.
- A per-member cap is not used: with a global capacity of 8, it would change little.

## Backend: Virtuoso

The same federation can be served by Virtuoso instead of QLever, so that any query of the benchmark can be run on either backend. The two backends run one at a time, behind the same proxy port, so the queries need no change: `python3 scripts/endpoint.py start FED --backend virtuoso` stops QLever and starts Virtuoso, and `--backend qlever` does the reverse. The experiments of the paper use QLever.

- **Server:** Virtuoso 7.2.17 (`openlink/virtuoso-opensource-7@sha256:2a9914b9…`, the latest release on 2026-12-01; the observations below were made with 7.2.7, on 2026-11-30 and 2026-12-01), container `serval-virtuoso-<federation>`, on the endpoint's cores. Its HTTP port (`virtuoso_port` in `config/config.yaml`: LargeRDFBench 7041, FedShop200 7021) is published on 127.0.0.1 only, and the proxy reaches the container's address directly. isql (the next port) is used through `docker exec` only.
- **Settings** (`endpoint/virtuoso.ini`, derived from the Virtuoso client's `engines/virtuoso-client.ini`): those of the QLever endpoint. Queries at once: the cap (HTTP `ServerThreads`). Threads per query: `endpoint.virtuoso_threads_per_query` (`ThreadsPerQuery`; 8 since 2026-11-30, so that a query alone can use the endpoint's 8 cores; `AsyncQueueMaxThreads 8` bounds all queries together). the same memory for query processing (`MaxQueryMem` = `endpoint.memory`). A time limit of 600 s (`MaxQueryExecutionTime`). A query that reaches it either fails (status 500) or returns the answers found so far with status 200. The `X-SQL-State: S1TAT` header that the Virtuoso documentation announces for partial answers was not sent in our tests (2026-12-01: L5 of LargeRDFBench, JSON results, with the 600 s limit and with a `timeout` parameter of 5 s). A backend request that lasts 600 s must therefore be taken as possibly partial; the proxy logs its duration, and the header if one is sent. No result cache: the proxy answers `?cmd=clear-cache` itself (`--ignore-clear-cache`). No result-size or cost limit. Buffers: the preset of the Virtuoso distribution for 32 GB of memory (2,720,000 pages, `endpoint.virtuoso_buffers`). QLever's index stays in the OS page cache instead.
- **Data:** `python3 scripts/index.py build FED --backend virtuoso` builds the database in `DATA/virtuoso/<federation>/` (`scripts/virtuoso.py`):
  - from the same Zenodo archive as the QLever index, into the same named graphs;
  - each file compressed into `load/`, then loaded by 8 parallel bulk loaders, then a checkpoint;
  - the load list checked: every file loaded, none with an error;
  - the number of triples of every member compared with that of the QLever endpoint (`results/data-stats/<federation>.csv`). The build fails if any differs.
  - FedShop200: 200 of 200 members equal (43,159,410 triples), 2 min, 2.1 GB (2026-11-30).
  - LargeRDFBench: 13 files loaded without error, 27 min, 32.5 GB (2026-11-30, Virtuoso 7.2.7; both databases were deleted on 2026-12-01 and are to be rebuilt with 7.2.17); 12 of 13 members equal; DBPedia-Subset has 42,849,609 triples, 222,908 more than QLever, which merges numeric literals (above). The check therefore requires at least QLever's number of triples in every member (QLever can merge triples, never add any), and reports a member with more.
- **Idle status:** the proxy sees only the requests it forwards. Like QLever, Virtuoso keeps executing a query whose client has gone. The harness (`run_engines.py`, `rerun.py`) therefore also reads Virtuoso's running threads (`status('')`: "Currently N threads running", of which one is the isql session that asks) and waits until none executes a query.
- **Stop:** a shutdown, if Virtuoso can take one within two minutes; otherwise the container is removed. The endpoint only reads, so nothing is lost.
- **Results:** `rerun.py` prints the recorded runs of the QLever backend next to the replay. A whole campaign on the Virtuoso backend needs its own output directory (`output` in `config/config.yaml`), since a federation's proxy log and results belong to one backend.
- **Differences from QLever** observed on LargeRDFBench (2026-12-01, the reference answers of the queries as written, `scripts/check_lrb_formulations.py`):
  - Virtuoso compares a string with a number by casting the string. In C1, `FILTER (?molecularWeightAverage > 114)` keeps 168 of DrugBank's weights, which are `xsd:string` literals; under SPARQL the comparison is a type error, as on QLever, and the OPTIONAL stays unbound.
  - `SELECT DISTINCT` returns duplicate rows in the GP-aware and result-aware forms of C4 evaluated with `GRAPH ?g` (71,227 and 71,277 rows for 70,819 distinct answers); the two other forms return 70,819 rows.
  - Numeric literals keep their lexical forms and datatypes (C7: 85 distinct answers, 82 on QLever, which merges equal values).
  - Its TSV results are not standard: variable names and IRIs are written as quoted strings, datatypes and language tags are dropped, and line breaks in literals are not escaped. The scripts read JSON results.

## Proxy: `serval_proxy.py`

The proxy needs only the Python standard library (3.9 or later).

```bash
python3 endpoint/serval_proxy.py --port 7003 --upstream http://localhost:7001 --log proxy.log --max-concurrent 8
```

- **Member endpoints.** A member's endpoint is the proxy URL with the member's graph as `default-graph-uri`, e.g., `http://localhost:7003/?default-graph-uri=http://www.vendor3.fr/`. Without the parameter, queries run over the union of all graphs.
- **Member endpoints by path** (`--graphs FILE`, graph IRIs one per line, e.g., `endpoint/graphs-fedshop200.txt`). Each member is also served at a URL without a query string, `/<name>/sparql`, e.g., `http://localhost:7003/vendor3/sparql`; the name is the last path segment of the graph IRI, else its first host label (`http://example.org/DBPedia-Subset` → `/DBPedia-Subset/sparql`). The proxy adds the member's graph as `default-graph-uri` before forwarding. Any other path than `/` then gets 404, because QLever ignores the path and would silently query the union of all graphs. This form exists for engines that cannot handle endpoint IRIs with a query string (the HTTP client of Comunica drops it from its GET requests); `scripts/workdir.py` writes these IRIs into `queries-paths/`.
- **Protocol normalization.** Every engine must see a standard endpoint:
  - a `GET` or `HEAD` without `query` returns a SPARQL 1.1 Service Description of the member endpoint (Turtle), which some engines fetch to identify the source;
  - a form `POST` keeps its URL parameters: they are moved into the form body, where QLever expects them;
  - everything else is forwarded unchanged, and responses are streamed without size limit;
  - `?cmd=clear-cache` is forwarded to QLever, or answered by the proxy with `--ignore-clear-cache` (Virtuoso has no result cache);
  - a backend whose endpoint is not at the root receives the requests to `/` at its endpoint path (Virtuoso: `--upstream http://localhost:8890/sparql`).
- **Connections: no added delay.** The endpoint must not add delays of its own.
  - Towards the engines, Nagle's algorithm is disabled (`TCP_NODELAY`). With it on, the last small write of a response waited for the acknowledgment of the previous one. A client on a persistent connection delays that acknowledgment by up to 40 ms (Linux delayed ACK), so about a quarter of the calls took 40 ms more.
  - Towards the backend, the proxy opens one connection per request and closes it with a reset (`SO_LINGER` 0).
    - A persistent backend connection has the same 40 ms stalls, since QLever leaves Nagle's algorithm on; a new connection does not.
    - A normal close leaves the port in `TIME_WAIT` for 60 s. An engine that sends tens of thousands of requests within a minute then exhausts the ephemeral ports (Linux: 28,232), and connections are refused (status 502).
    - QLever logs each reset as an error ("Connection reset by peer"), which is harmless.
  - The proxy must reach the backend directly, not through Docker's userland proxy (`docker-proxy`, behind `docker run -p`), which closes its own connections normally. `scripts/endpoint.py` therefore gives the container's address as `--upstream`.
  - Idle persistent connections from the engines are never closed (no keep-alive timeout). An engine that stops reading a response without cancelling it keeps its connection, and may not terminate: Comunica on LargeRDFBench C1 GP-aware writes its 1,000 answers 1.4 s after its first request, then hangs until the timeout.
  - **Acceptance test, before each campaign:** `python3 endpoint/check_endpoint.py PROXY_PORT GRAPH` (e.g., `7013 http://example.org/GeoNames`) sends 300 small calls on one persistent connection, none of which may take more than 35 ms, then 40,000 calls from 100 concurrent clients, all of which must return status 200. On the campaign server, the fixed proxy passes it (LargeRDFBench: median 2.0 ms, maximum 10.3 ms; 40,000 × 200 in 64 s). The proxies of the campaigns before 2026-11-06 failed the first check (stalls of 40 ms), and the first of them also the second (status 502).
- **Log.** Each request is logged as one tab-separated line, written when the response is complete. Times are in UTC.

  | Column | Content |
  |---|---|
  | 1 | time the response completed (ISO 8601, ms) |
  | 2 | HTTP method |
  | 3 | request target (path and query string) |
  | 4 | status |
  | 5 | response bytes (body) |
  | 6 | duration (ms) |
  | 7 | request bytes (request target plus body) |
  | 8 | 1 if the query contains a `VALUES` clause, else 0 |
  | 9 | time spent waiting for a slot (ms, included in column 6) |
  | 10 | the backend's `X-SQL-State` header, if any: the state `S1TAT` that the Virtuoso documentation announces for partial answers (Virtuoso 7.2.7 may also return them without it, see "Backend: Virtuoso") |

  The harness (`scripts/evaluate.py`, `scripts/exec_times.py`) reads columns 1–6, and column 7 when present. A request's start time is its completion time minus its duration, which gives the number of requests in flight.
  The execution time of a run, the time that SERVAL reports, also comes from this log: from the arrival of the run's first request (completion time minus duration, waiting included) to the last write of the engine's answer file, without the start-up and the exit of the engine's process (`scripts/exec_times.py`, which checks its request counts against `results.csv`).
- **Tests.** `python3 -m unittest endpoint/test_serval_proxy.py` runs the proxy against a fake backend: service description, the forwarding of each request form, chunked responses, concurrency, the concurrency cap, one backend connection per request closed with a reset, and no delayed-ACK stall on a persistent client connection (this check only fails on Linux, whose delayed ACK causes the stall).
- **Operating-system limit.** The accept queue of a listening socket is capped by the operating system: 128 connections on macOS (`kern.ipc.somaxconn`). Bursts of more simultaneous new connections are reset by the kernel. The proxy accepts connections in a tight loop to drain the queue quickly; on Linux, raise `net.core.somaxconn` for larger bursts.
