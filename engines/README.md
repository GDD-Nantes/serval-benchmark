# SERVAL engines

Every engine runs as it is, in its default configuration, on every query; the only setting changed is FedX's own query
timeout, raised to the timeout of the runs. Each engine, runtime and image is the latest release on the freeze date of
the campaign, 2026-12-01: no development versions (rule of 2026-12-01). The only exception is FeDivers-exec, the modified FedX
of the FeDivers experiments, which has no release. The campaign of 2026-11 used earlier versions, given in parentheses below (`results/SETUP.md` at commit `2e9e338`).

| Engine | Version | How it runs |
|---|---|---|
| `jena` | [Apache Jena](https://jena.apache.org/) 6.3.0 (2026-11: 6.2.0) | `arq.query` |
| `rdf4j` | [Eclipse RDF4J](https://rdf4j.org/) 6.1.0 (2026-11: 5.3.2) | `Rdf4jRun rdf4j` (`engines/runners`) |
| `fedx` | [FedX](https://rdf4j.org/documentation/programming/federation/) 6.1.0 (RDF4J; 2026-11: 5.3.2), the members declared | `Rdf4jRun fedx` |
| `fedivers-exec` | FeDivers-exec, the modified FedX of the [FeDivers experiments](https://github.com/GDD-Nantes/fedivers-experiments) (`jars/custom-fedx.jar`): bound joins as `VALUES` blocks of 30, parallel union and join workers | its command line |
| `hefquin` | [HeFQUIN](https://github.com/LiUSemWeb/HeFQUIN) 0.0.14 (release) | `bin/hefquin`, a federation description of the members |
| `hefquin-serval` | HeFQUIN-serval, branch `hefquin-serval` only: [HeFQUIN 0.0.15](https://github.com/LiUSemWeb/HeFQUIN/releases/tag/0.0.15) (release of 2026-12-06), not in the campaign (see the image below) | `bin/hefquin` with `HEFQUIN_HOME` set, as `hefquin` |
| `comunica` | [Comunica](https://comunica.dev/) 5.5.1 (the git tag `v5.5.1` of the release), with `--serviceAllowVariableTargets`; members addressed by path, since its HTTP client drops the query string of endpoint IRIs. 2026-11: engine `comunica-dev`, the development version (`master`, commit [`9b43a2c`](https://github.com/comunica/comunica/commit/9b43a2c) of 2026-10-26, which fixed `SERVICE` with a variable endpoint before any release had the fix; 5.5.1 contains that commit) | `query-sparql` |
| `qlever` | [QLever](https://github.com/ad-freiburg/qlever) [v0.6.0](https://github.com/ad-freiburg/qlever/releases/tag/v0.6.0) (2026-11: git `a96c6ce`), a server without data used as a client | HTTP, port 7051 (`engines/clients.py`) |
| `virtuoso` | [Virtuoso](https://github.com/openlink/virtuoso-opensource/releases/tag/v7.2.17) 7.2.17 (2026-11: 7.2.7), a server without data used as a client | HTTP, port 7031 (`engines/clients.py`) |

FeDivers-exec has the key `fedx-modified` in `config/config.yaml` and in the results; the pages, the explorer, and
`scripts/rerun.py` call it `fedivers-exec` (`scripts/common.py`, `PUBLIC_KEYS`).

## Images

- `serval/engines:2026-12-01`: the client engines (`engines/Dockerfile`), with [Temurin](https://adoptium.net/) JDK 25.0.5.1+2 and [Node.js](https://nodejs.org/) 26.14.0, the latest LTS releases (RDF4J 6 requires Java 25).
  `python3 scripts/images.py` loads it from its archive (`config/config.yaml`, `engines.archive`; to be published with
  the release): the very image of the experiments. The campaign of 2026-11 used `serval/engines:2026-11-12` (JDK
  21.0.13+9, Node.js 22.23.2).

  `python3 engines/build.py` builds the image from `engines/Dockerfile` alone (`docker build engines/`). Each release
  is downloaded from its publisher at a fixed version and checked against the publisher's checksum:
  - the JDK and Node.js archives;
  - Jena and RDF4J, from Maven Central (`engines/maven/*/pom.xml`, `--strict-checksums`);
  - the HeFQUIN release asset;
  - FeDivers-exec, the Git LFS object of the FeDivers repository.

  Comunica is fetched at its git commit and built with the lock file of that commit. `Rdf4jRun` is compiled from this
  repository. The downloads use the proxy of the Docker client, if any.

  The image of the campaign of 2026-11 was built from local copies of the same files. Rebuilt from the Dockerfile on
  2026-11-22, that image has the same files, byte for byte, except for products of Comunica's build that SERVAL does not
  run (`results/engine-image-check.md`). `python3 engines/compare_images.py IMAGE_A IMAGE_B` repeats this comparison.
  `build.py` refuses to replace an existing image or archive: build under another tag (`--tag`) to compare.
- `serval/engines:2026-12-06-hefquin-serval` (branch `hefquin-serval`): `serval/engines:2026-12-01` plus
  HeFQUIN-serval, the release asset of HeFQUIN 0.0.15 checked against GitHub's digest, in
  `/opt/serval/hefquin-serval/HeFQUIN-0.0.15` (`engines/hefquin-serval/Dockerfile`). The image derives from the engine
  image, so every other engine, HeFQUIN 0.0.14 included, is unchanged by construction. Build it with
  `python3 engines/build.py --context engines/hefquin-serval --tag serval/engines:2026-12-06-hefquin-serval --archive
  serval-data/images/serval-engines-2026-12-06-hefquin-serval.tar.gz`. Without `--context`, `build.py` would build
  `engines/Dockerfile` under this tag.

  The campaign keeps HeFQUIN 0.0.14. Version 0.0.14 predates SERVAL. Version 0.0.15 was released after HeFQUIN's
  developers had seen SERVAL's queries and results, and it fixes failures that SERVAL reports, so it would not be
  compared fairly with the other engines. Until 2026-12-06, HeFQUIN-serval was HeFQUIN's `main` at commit
  [`eefe6c0`](https://github.com/LiUSemWeb/HeFQUIN/commit/eefe6c03188e8497699adc6a2e999ca800bee944), compiled from
  source in `serval/engines:2026-12-05-hefquin-serval`. Its Dockerfile and results are at commit `2af7397` of the
  branch. Version 0.0.15 is `eefe6c0` plus a fix for `VALUES`-`SERVICE` combinations within `OPTIONAL` blocks
  (`9d8057d`) and a default of 50 parallel requests per server (#805).

  To run it apart from the campaign, `config/config.yaml` on the branch sets `output: output-hefquin-serval-0.0.15`.
  That output holds copies of the campaign's working directories: `queries/`, `queries-paths/`, `queries.done`, the
  `reference` link, and `truth/`. The endpoint is restarted from the branch, so its proxy log and trace record these
  runs only. The runs use `python3 scripts/run_engines.py OUT/FED/rN FED hefquin-serval`. They are evaluated by the
  commands of the rule `evaluate` of the `Snakefile`, with `ENGINES=hefquin-serval`, then traced by the rule `traces`.
  These runs are compared with the campaign's runs case by case. The results are in
  [`results-hefquin-serval/`](../results-hefquin-serval/README.md).
- QLever v0.6.0 (`adfreiburg/qlever@sha256:3a777f06…`, Docker tag `commit-6c5861a652`): the endpoint and the QLever client (2026-11: git `a96c6ce`, `sha256:cdb1516d…`).
- Virtuoso 7.2.17 (`openlink/virtuoso-opensource-7@sha256:2a9914b9…`, tag `7.2.17-r25-g6eb68b6-ubuntu`; 2026-11: `7.2.7`): the Virtuoso client (`engines/virtuoso-client.ini`: an empty database, HTTP
  port 7031, the limits of the Virtuoso endpoint of FeDivers).

The QLever and Virtuoso clients are not in the engine image: they run from these official images, unchanged (pulled
by digest by `scripts/images.py`), so that the QLever client is the very binary of the endpoint. `python3
engines/clients.py setup` prepares them once (an index of one triple for QLever, an empty database and the grants that
Virtuoso needs to execute `SERVICE`), and `start` and `stop` run them.

Each run of a client engine starts a container of the engine image on the host network, limited to the engines' cores
and memory (`config/config.yaml`: `engines.cpus`, `engines.memory`, 16 GB, no swap). Every engine's own memory limit
is `engines.work_memory_gb` (12 GB): the JVM heap of the Java engines, Node.js's heap for Comunica, the QLever client's
`-m`, the Virtuoso client's `MaxQueryMem` plus its buffers. The QLever and Virtuoso clients run in their own containers
with the same limits. The campaign of 2026-11 had containers of 24 GB, a JVM heap of 15.7 GB (`-Xmx16088m`), Node.js's
default of 4.1 GB, and 6 GB for the two clients (`results/SETUP.md`).

The configuration of each engine (what the benchmark sets, the defaults that apply otherwise, and how to read them from
the image), and the result format and compression that each engine asks of the endpoint: `engines/defaults/README.md`.

Bibliographic references of the engines: `README.md`, section References.

## Adding an engine

An engine is added in four steps. The harness then runs it under the protocol of the others (`benchmark/README.md`:
an idle endpoint and cleared caches before each run, its own container on the engines' cores and memory, the timeout,
the same measures), and the evaluation, the summary, the explorer and the companion site include it.

1. **Install it.**
   - A *client engine*, a program that reads a query and executes its `SERVICE` clauses itself (as Jena, FedX or
     Comunica): put it in the engine image. In `engines/Dockerfile`, download it in the stage `download` (its URL and
     the checksum of its publisher, as for the others), or build it in a stage of its own, and copy it under
     `/opt/serval/` in the last stage. Then build the image under a new tag: `python3 engines/build.py --tag
     serval/engines:NEW --archive serval-data/images/serval-engines-NEW.tar.gz`. `python3 engines/compare_images.py
     serval/engines:2026-11-12 serval/engines:NEW` shows that the other engines are unchanged. Alternatively, derive a
     new image `FROM serval/engines:2026-11-12`, which keeps the other engines identical by construction. Set
     `engines.image` and `engines.archive` in `config/config.yaml` to the new image.
   - A *SPARQL server used as an engine*, which receives the query and executes its `SERVICE` clauses (as QLever and
     Virtuoso): start and stop it in `engines/clients.py` (host network, the engines' cores and memory), and add its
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
4. **Check it, then run it.** `python3 scripts/rerun.py FEDERATION FORM QUERY ENGINE -v` runs one query as the
   campaign would, without touching the results (`--keep` keeps its answers and the requests it sent). Then, with the
   endpoint of each federation started (README, steps 4 and 5):

       snakemake -c1 --forcerun evaluate largerdfbench
       snakemake -c1 --forcerun evaluate fedshop200

   run the new engine on every query of every repetition, and only it (the runs of the other engines are kept:
   `runs/<engine>.done`), then evaluate every repetition again, with every engine; without `--forcerun evaluate`,
   Snakemake would take the existing results as up to date. The reference answers and the working directories are not
   rebuilt (`config/config.yaml` is not an input of the working directories). With Snakemake 7.8 or later, add
   `--rerun-triggers mtime`, so that changes of the code alone do not rerun anything. `snakemake -c1 summary` and
   `python3 scripts/site.py` then refresh the summary, the explorer and the companion site.
