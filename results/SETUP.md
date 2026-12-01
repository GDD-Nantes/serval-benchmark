# The experiment of the paper: exact setup

The results in this directory come from one experiment on one server. This page records it completely: the machine,
the data, the images and the version of every engine, the command of every component, and which commit of this
repository ran each step, and when. The benchmark has options (`config/config.yaml`); the experiment used exactly the
values below. The facts were read on the server (`docker image inspect`, the index metadata, the logs of the runs).

## Machine

| | |
|---|---|
| Server | virtual machine, AMD EPYC 7513, 16 vCPUs (one thread per core), 62.8 GiB of memory (65,873,612 kB), no swap |
| System | Ubuntu 20.04.6 LTS, kernel 5.4.0-1133-kvm, ext4 |
| Software | Docker 28.1.1; Python 3.8.10 with PyYAML 5.4.1 and matplotlib 3.4.3; Snakemake 6.8.0 |
| Cores | endpoint (QLever and the proxy): 0–7; engines: 8–15 |

## Data

| Federation | Archive (Zenodo) | Size, MD5 | Index (QLever `a96c6ce`, index format of 2026-09-01) |
|---|---|---|---|
| LargeRDFBench, Interoperable Edition | record 22140177, `rdf_datasets.zip` | 5,121,229,868 B, `d3b1dcedf94af4114d7a75f8f0fa141b` | 13 named graphs `http://example.org/<dataset>`, 1,003,737,267 triples; built 2026-11-12 22:33 UTC |
| FedShop200 | record 12204740, `fedshop_dataset.zip` | 2,091,181,165 B, `37848f6f38f0e24e13dfec4bc8820b05` | 200 named graphs (`http://www.vendorN.fr/`, `http://www.ratingsiteN.fr/`), 43,159,410 quads; built 2026-11-12 22:36 UTC |

## Images

| Image | Reference used | Image ID | Content |
|---|---|---|---|
| Client engines | `serval/engines:2026-11-12`, built 2026-11-12 22:00 UTC by `engines/build.py` (`engines/Dockerfile`); archive `serval-data/images/serval-engines-2026-11-12.tar.gz`, SHA-256 `486dc39639c0d0c2554b0398b948b1f1634e8e168206bf8331dc5b6ac30444aa` | `sha256:35abdb111a38eb39dcafad035f2921ec175729fcf3336471521407857b4a142f` | the QLever image below as base; Temurin JDK 21.0.13+9; Node.js 22.23.2; the engines of the next table |
| QLever: endpoint, index builder, QLever client | `adfreiburg/qlever@sha256:cdb1516dae4d09ec40d07a22a6e16a8f56e582149d3ab9d2f6ebe9ca7b6bc796` (tagged `serval/qlever:a96c6ce`), unchanged | `sha256:2277d080f2c02383343fddac2737062d29520551e9acef6dd7a3575eabb08405` | QLever git `a96c6ce` (2026-09-27), a development version (the latest release was v0.6.0) |
| Virtuoso client | `openlink/virtuoso-opensource-7:7.2.7` = `openlink/virtuoso-opensource-7@sha256:8023ef4253a2ce9230dbe528acabf9db0ac3afd351f88d75cf8b4bee3cf631b4`, unchanged | `sha256:1f0ac6cffdb9c1b5cd0b04dec7c56632aa6cc20af16e15f3b34df8d62c1a26c2` | Virtuoso Open Source 7.2.7.3234 (2022-05-18) |

There is no image of our own for the endpoint: it runs the QLever image as published, with the options below.

## Engines

| Engine | Version | Note |
|---|---|---|
| Apache Jena | 6.2.0 | latest release |
| Eclipse RDF4J | 5.3.2 | the 6.x releases need Java 25 |
| FedX | 5.3.2 (RDF4J) | the members declared |
| HeFQUIN | 0.0.14 | latest release |
| Comunica | development version, `master` at `9b43a2cf9d` (2026-10-26; package version 5.4.1) | release 5.4.1 sends an endpoint the whole query instead of the body of a `SERVICE` clause with a variable endpoint |
| FedX, modified | `custom-fedx.jar` of the FeDivers experiments, SHA-256 `cdddca5c3372f2f12bd5c2d84bf823388f7a53704de70688f0a02d8d2bc61b8a` | an adapted engine |
| QLever (client) | git `a96c6ce` | a server without data (an index of one triple) |
| Virtuoso (client) | 7.2.7 | a server without data (an empty database) |

## The endpoint of a federation (`scripts/endpoint.py start FED`)

```
docker run -d -u UID:GID -p 127.0.0.1:QPORT:QPORT -v serval-data/qlever/FED:/data -w /data --cpuset-cpus 0-7 \
  --entrypoint /qlever/qlever-server adfreiburg/qlever@sha256:cdb1516d… \
  -i FED -p QPORT -m "6 GB" -c "0 B" -s 600s -j 8 -a TOKEN --set-runtime-parameter disable-caching=true
taskset -c 0-7 python3 endpoint/serval_proxy.py --port PPORT --upstream http://CONTAINER:QPORT \
  --log output/FED/endpoint/proxy.log --trace output/FED/endpoint/trace.jsonl --max-concurrent 8 \
  --graphs endpoint/graphs-FED.txt --backend-token TOKEN
```

QPORT and PPORT: 7011 and 7013 for LargeRDFBench, 7001 and 7003 for FedShop200. At its start, the endpoint reads its
index once and passes `endpoint/check_endpoint.py` (no added delay, no refused call). It was started for each step of
the table below, and never restarted during a step (no restart in the `runs/idle-waits.txt` of any repetition).

QLever's query timeout (`-s 600s`) is longer than a run (120 s), and the proxy gives QLever up to 3,600 s, so no
request of a run was stopped by the endpoint. In the proxy logs of both federations (13,580,183 requests), no request of
a run reached 600 s; 103 LargeRDFBench requests lasted more than 120 s (at most 129.8 s), all still in progress when
their engine was stopped at its timeout; no FedShop200 request lasted more than 120 s. During the runs, the endpoint
rejected 747 requests with status 400 (Virtuoso and HeFQUIN) and 12 with status 500 (both FedX on S9, its memory
limit). No request was refused for overload: the proxy queues requests beyond 8 instead of refusing them, and the
statuses in the logs are 200, 400 and 500 only (no 429, 499, 502 or 503). Only the reference answers met the limit: the flat versions of LargeRDFBench C5 (4 requests stopped at 600 s),
whose reference answers cannot be computed.

## A run (`scripts/run_engines.py`)

- One engine at a time, in the order of `engines.list` of `config/config.yaml`; every case once per repetition; three
  repetitions per federation. LargeRDFBench: the queries as written, SERVICE-IRI, GP-aware and result-aware;
  FedShop200: SERVICE-IRI, GP-aware and result-aware.
- Before each run, the harness waits until the endpoint is idle (no request queued or in progress at the proxy, no query
  active in QLever), at most 660 s, then restarts the endpoint once (never needed); it clears the caches of the endpoint,
  of the QLever client and of HeFQUIN.

A client engine runs in a fresh container, its whole process under a timeout of 120 s:

```
docker run --rm --name serval-engine --network host --cpuset-cpus 8-15 --memory 24g --memory-swap 24g \
  -u UID:GID -v WORK:WORK -w WORK -e JAVA_TOOL_OPTIONS=-Xmx16088m serval/engines:2026-11-12 \
  timeout -k 10 120 bash -c CMD
```

with CMD, for the query file Q, the answer file A, the member list M and the HeFQUIN federation description F:

| Engine | CMD |
|---|---|
| Jena | `java -cp '/opt/serval/jena/lib/*' arq.query --results=json --query Q > A` |
| RDF4J | `java -cp '/opt/serval/rdf4j/lib/*:/opt/serval/runners/build' Rdf4jRun rdf4j Q A M` |
| FedX | `java -Dtimeout=120 -cp '/opt/serval/rdf4j/lib/*:/opt/serval/runners/build' Rdf4jRun fedx Q A M` |
| HeFQUIN | `/opt/serval/hefquin/HeFQUIN-0.0.14/bin/hefquin --query Q --federationDescription F --results=JSON > A` |
| Comunica | `node /opt/serval/comunica-dev/engines/query-sparql/bin/query.js -f Q --serviceAllowVariableTargets -t application/sparql-results+json > A` (Q addresses the members by path, `/<member>/sparql`) |
| FedX, modified | `java -jar /opt/serval/fedx-custom/custom-fedx.jar --json --timeout 120000 --block-size 30 --union-workers 1000 --join-workers 1000 --lj-workers 1000 -o A -f Q --fm=MEMBER …` |

- The QLever and Virtuoso clients run as servers on cores 8–15 with 24 GB (`scripts/clients.py`): QLever with
  `-p 7051 -m "6 GB" -c "0 B" -s 600s -j 8 --set-runtime-parameter disable-caching=true` on an index of one triple;
  Virtuoso with `engines/virtuoso-client.ini`, an empty database, and three grants that `SERVICE` needs. Each query is
  sent with `curl -s --noproxy '*' -m 125 -H 'Expect:' -H 'Accept: application/sparql-results+json'
  --data-urlencode query@Q`; both servers keep executing after a timeout, so they are restarted after each one.
- What each engine is given and what it keeps by default: `engines/defaults/README.md`.

## Measures and judgement

Outcome, requests and bytes (`scripts/evaluate.py`), execution time (`scripts/exec_times.py`, from the engine's first
request to its last write of the answers), reasons of failures (`scripts/failures.py`), trace metrics
(`scripts/trace_metrics.py`), median run of the three repetitions (`scripts/summarize.py`); reference answers: the
flat version of each query evaluated by the endpoint (`scripts/ground_truth.py`). Their definitions:
`benchmark/README.md`. Their tests: `tests/README.md`.

## What ran, when, and at which commit

| Step (UTC) | Command | Commit |
|---|---|---|
| 2026-11-12 21:59–22:02: the engine image and its archive | `python3 engines/build.py SOURCES` | `24a4e73` |
| 2026-11-12 22:06–22:36: download (MD5 checked) and indexes | `snakemake -c1 download`, `snakemake -c1 index` | `24a4e73` or `f7fe682` (identical for this step) |
| 2026-11-13 00:05–16:13: LargeRDFBench, reference answers and three repetitions | `snakemake -c1 largerdfbench` | `f7fe682` |
| 2026-11-13 16:19–16:39: LargeRDFBench source assignments against the reference answers (`truth/assignment.md`) | `python3 scripts/check_assignment.py largerdfbench` | `9dd0ecf` |
| 2026-11-13 16:41 to 2026-11-14 02:09: FedShop200, reference answers and r1 | `snakemake -c1 fedshop200` | `9dd0ecf` |
| 2026-11-14 02:23–02:48: FedShop200 reference answers again, evaluation of r1, its source assignments (`truth/assignment.md`), summary | `snakemake -c1 fedshop200`, `python3 scripts/check_assignment.py fedshop200`, `snakemake -c1 summary` | `f5b39fb` |
| 2026-11-14 10:13–10:54: FedShop200 q07 (270 runs added to r1) | `snakemake -c1 fedshop200` | `9cf701f` |
| 2026-11-14 10:55–11:21: the motivating example (S6) | `snakemake -c1 motivation` | `7e0809b` |
| 2026-11-16 13:38: `failures.csv` of the repetitions run before (from the standard error of the runs) | `python3 scripts/failures.py` | the script committed in `16b634d` (15:08) |
| 2026-11-20 15:14 to 2026-11-21 09:42: FedShop200 r2 and r3, with their `failures.csv` | `snakemake -c1 fedshop200` (`repetitions: 3`) | `9c6adba` |
| 2026-11-21 10:04: summary over the three repetitions | `snakemake -c1 summary` | `9c6adba` |

Between these commits, the code that runs, measures and judges did not change, except as noted below: the commits in
between changed documentation, the download and index step, the query generation, the explorer, and the scripts were
refactored for `scripts/rerun.py` (the docker and curl commands of the runs are identical at `7e0809b` and `9c6adba`).

## Deviations and notes

- **QLever merges numeric literals (LargeRDFBench, DBPedia-Subset).** QLever stores numeric literals by value, so
  the index has 1,003,737,267 triples, 222,908 fewer than the data (all in DBPedia-Subset: 42,626,701 against
  42,849,609 in Virtuoso and in the authors' table). The engines and the reference answers read the same endpoint, so
  the judgement is not affected; C7 has 92 reference answers, against 112 in the edition's expected results
  (`data-stats/README.md`). FedShop200 is not affected.
- **FedShop200 reference answers (`f5b39fb`).** At `9dd0ecf`, 21 reference files of SERVICE-IRI queries were memory
  errors of QLever (the flat SERVICE-IRI query repeats the flat GP-aware query once per member). From `f5b39fb` on,
  the reference answers of a SERVICE-IRI query are those of the GP-aware query it is unfolded from. The reference
  answers were recomputed and r1 evaluated again; its runs were not repeated. The other reference files have the same
  answers as before.
- **FedShop200 q07 (`9cf701f`)** was added to r1 later: its 270 runs were appended, the other runs untouched.
- **FedShop200 r2 and r3 (`9c6adba`).** `config/config.yaml` changed from `repetitions: 1` to `3` for FedShop200.
  So that Snakemake would not run r1 and the reference answers again, the modification times of `config/config.yaml`
  and `queries/README.md` (inputs of the working directories, whose content for r1 did not change) were set back to
  2026-11-12 23:00 +01:00. The queries and reference answers of r2 and r3 are identical to those of r1.
- **Engine image: built from local copies, checked against the publishers' releases (2026-11-22).** The image of
  the experiments was built by the `engines/build.py` of `24a4e73`, which copied the releases from a directory of
  the server (`SOURCES`). The current `engines/Dockerfile` downloads each of them from its publisher and checks its
  checksum; rebuilt from it on the server, the image has the same JDK, Node.js, Jena, RDF4J, FedX, HeFQUIN, modified
  FedX and Rdf4jRun files, byte for byte, and Comunica differs only in build products that SERVAL does not run
  (`engine-image-check.md`). The replay uses the image of the experiments, from its archive.
- **Order of the engines.** The fixed order of `engines.list` was tested for an effect on the times: none on
  LargeRDFBench (27 blocks of the three repetitions) or on FedShop200 (41 cases run again in reverse order).
- **Logs.** On 2026-11-21, after the runs, the proxy logs and traces were compressed (`pigz`, each file tested); to
  evaluate a repetition again, decompress `proxy.log.gz` and `trace.jsonl.gz` first.
- The answers of the engines, the proxy logs and the traces stay on the server; this directory holds the per-run
  results (`README.md`).
