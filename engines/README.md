# SERVAL engines

Every engine runs as it is, in its default configuration, on every query; the only setting changed is FedX's own query
timeout, raised to the timeout of the runs. Each engine is used in the best version available at the time of the
experiments, including a development build when it fixes a bug that affects `SERVICE` queries.

| Engine (`config/config.yaml`) | Version | How it runs |
|---|---|---|
| `jena` | [Apache Jena](https://jena.apache.org/) 6.2.0 | `arq.query` |
| `rdf4j` | [Eclipse RDF4J](https://rdf4j.org/) 5.3.2 | `Rdf4jRun rdf4j` (`engines/runners`) |
| `fedx` | [FedX](https://rdf4j.org/documentation/programming/federation/) 5.3.2 (RDF4J), the members declared | `Rdf4jRun fedx` |
| `fedx-modified` | the modified FedX of the [FeDivers experiments](https://github.com/GDD-Nantes/fedivers-experiments) (`jars/custom-fedx.jar`): bound joins as `VALUES` blocks of 30, parallel union and join workers | its command line |
| `hefquin` | [HeFQUIN](https://github.com/LiUSemWeb/HeFQUIN) 0.0.14 (release) | `bin/hefquin`, a federation description of the members |
| `hefquin-patched` | HeFQUIN 0.0.14 with the SERVAL patch (`engines/hefquin-patch`): `VALUES`/`SERVICE` pairs rewritten in every group and sub-query, service variables bound at the beginning of each branch, Jena's renamed variables (`?/x`) restored, duplicates under `DISTINCT` removed | `hefquin-patched` |
| `comunica-dev` | [Comunica](https://comunica.dev/), development version (`master`, commit [`9b43a2c`](https://github.com/comunica/comunica/commit/9b43a2c) of 2026-10-26, which fixes `SERVICE` with a variable endpoint), with `--serviceAllowVariableTargets`; members addressed by path, since its HTTP client drops the query string of endpoint IRIs | `query-sparql` |
| `qlever` | [QLever](https://github.com/ad-freiburg/qlever) git [`a96c6ce`](https://github.com/ad-freiburg/qlever/commit/a96c6ce), a server without data used as a client | HTTP, port 7051 (`scripts/clients.py`) |
| `virtuoso` | [Virtuoso](https://github.com/openlink/virtuoso-opensource/releases/tag/v7.2.7) 7.2.7, a server without data used as a client | HTTP, port 7031 (`scripts/clients.py`) |

## Images

- `serval/engines:2026-11-12`: the client engines (`engines/Dockerfile`), with [Temurin](https://adoptium.net/) JDK 21.0.13+9 and [Node.js](https://nodejs.org/) 22.23.2.
  `python3 scripts/images.py` loads it from its archive (`config/config.yaml`, `engines.archive`; to be published with
  the release). `python3 engines/build.py SOURCES` builds it and writes the archive: it compiles the HeFQUIN patch and
  `Rdf4jRun` from this repository and takes the releases above from `SOURCES`.
- QLever git `a96c6ce` (`adfreiburg/qlever@sha256:cdb1516d…`): the endpoint and the QLever client.
- `openlink/virtuoso-opensource-7:7.2.7`: the Virtuoso client (`engines/virtuoso-client.ini`: an empty database, HTTP
  port 7031, the limits of the Virtuoso endpoint of FeDivers).

Each run of a client engine starts a container of the engine image on the host network, limited to the engines' cores
and memory (`config/config.yaml`: `engines.cpus`, `engines.memory`, no swap), with the JVM heap that the Java engines
would get on the server without a container (`engines.java`); the QLever and Virtuoso clients run in their own
containers with the same limits.

The configuration of each engine (what the benchmark sets, the defaults that apply otherwise, and how to read them from
the image), and the result format and compression that each engine asks of the endpoint: `engines/defaults/README.md`.

Bibliographic references of the engines: `README.md`, section References.

## Adding an engine

An engine is added in four steps. The harness then runs it under the protocol of the others (`benchmark/README.md`:
an idle endpoint and cleared caches before each run, its own container on the engines' cores and memory, the timeout,
the same measures), and the evaluation, the summary, the explorer and the companion site include it.

1. **Install it.**
   - A *client engine*, a program that reads a query and executes its `SERVICE` clauses itself (as Jena, FedX or
     Comunica): put it in the engine image. Either add it to `engines/Dockerfile` (under `/opt/serval/`) and to
     `engines/build.py` (its release in `SOURCES`) and rebuild the image, or derive a new image from
     `serval/engines:2026-11-12`, which keeps the other engines identical. Set `engines.image` (and `engines.archive`)
     in `config/config.yaml` to the new image.
   - A *SPARQL server used as an engine*, which receives the query and executes its `SERVICE` clauses (as QLever and
     Virtuoso): start and stop it in `scripts/clients.py` (host network, the engines' cores and memory), and add its
     query URL to `SERVERS` in `scripts/run_engines.py` and its name to `SERVERS` in the `Snakefile`. The harness sends
     each query with curl (`Accept: application/sparql-results+json`), keeps the response as the answers, counts a
     status other than 200 as an error, and restarts the servers after a timeout, since they keep executing.
2. **Give its command** (client engine). In `command()` of `scripts/run_engines.py`, the shell command that runs it in
   its container, from the working directory. It receives:
   - the query file, `queries/<query>-<form>.rq`, whose members are addressed as
     `http://localhost:PORT/?default-graph-uri=<graph>`; the same queries with the members addressed by path
     (`http://localhost:PORT/<member>/sparql`) are in `queries-paths/`, for an engine whose HTTP client drops the
     query string of an IRI (the harness gives them to `comunica-dev`; extend that test in `Harness.run`);
   - the answer file, where it must write SPARQL 1.1 JSON results (`evaluate.py` judges them);
   - the member list, `runs/members.txt` (one endpoint per line), and the same federation in HeFQUIN's format,
     `runs/federation.ttl`, for an engine that needs its federation declared;
   - the timeout, for an engine with a query timeout of its own (FedX: `-Dtimeout`).

   Its standard error is kept (`runs/<query>-<form>-<engine>.err`; `failures.py` writes the reason of each failure),
   an exit code other than 0 is an error, and 124 means that the timeout stopped it.
3. **Name it.** Add its name to `engines.list` in `config/config.yaml` (the order of the runs), its label, colour and
   line style to `ENGINES` in `scripts/explore.py` (the explorer and the companion site show the engines of that
   list), and its label to `NAMES` in `scripts/summarize.py` and `scripts/infer_strategy.py`.
4. **Check it, then run it.** `python3 scripts/rerun.py FEDERATION FORM QUERY ENGINE -v` runs one case as the
   campaign would, without touching the results (`--keep` keeps its answers and the requests it sent). Then, with the
   endpoint of each federation started (README, steps 4 and 5):

       snakemake -c1 --forcerun evaluate largerdfbench
       snakemake -c1 --forcerun evaluate fedshop200

   run the new engine on every case of every repetition, and only it (the runs of the other engines are kept:
   `runs/<engine>.done`), then evaluate every repetition again, with every engine; without `--forcerun evaluate`,
   Snakemake would take the existing results as up to date. The reference answers and the working directories are not
   rebuilt (`config/config.yaml` is not an input of the working directories). With Snakemake 7.8 or later, add
   `--rerun-triggers mtime`, so that changes of the code alone do not rerun anything. `snakemake -c1 summary` and
   `python3 scripts/site.py` then refresh the summary, the explorer and the companion site.
