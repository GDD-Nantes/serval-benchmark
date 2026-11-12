# SERVAL engines

Every engine runs as it is, in its default configuration, on every query; the only setting changed is FedX's own query
timeout, raised to the timeout of the runs. Each engine is used in the best version available at the time of the
experiments, including a development build when it fixes a bug that affects `SERVICE` queries.

| Engine (`config/config.yaml`) | Version | How it runs |
|---|---|---|
| `jena` | Apache Jena 6.2.0 | `arq.query` |
| `rdf4j` | RDF4J 5.3.2 | `Rdf4jRun rdf4j` (`engines/runners`) |
| `fedx` | FedX 5.3.2 (RDF4J), the members declared | `Rdf4jRun fedx` |
| `fedx-modified` | the modified FedX of the FeDivers experiments (`custom-fedx.jar`): bound joins as `VALUES` blocks of 30, parallel union and join workers | its command line |
| `hefquin` | HeFQUIN 0.0.14 (release) | `bin/hefquin`, a federation description of the members |
| `hefquin-patched` | HeFQUIN 0.0.14 with the SERVAL patch (`engines/hefquin-patch`): `VALUES`/`SERVICE` pairs rewritten in every group and sub-query, service variables bound at the beginning of each branch, Jena's renamed variables (`?/x`) restored, duplicates under `DISTINCT` removed | `hefquin-patched` |
| `comunica-dev` | Comunica, development version (`master`, commit `9b43a2c` of 2026-10-26, which fixes `SERVICE` with a variable endpoint), with `--serviceAllowVariableTargets`; members addressed by path, since its HTTP client drops the query string of endpoint IRIs | `query-sparql` |
| `qlever` | QLever git `a96c6ce`, a server without data used as a client | HTTP, port 7051 (`scripts/clients.py`) |
| `virtuoso` | Virtuoso 7.2.7, a server without data used as a client | HTTP, port 7031 (`scripts/clients.py`) |

## Images

- `serval/engines:2026-11-12`: the client engines (`engines/Dockerfile`), with Temurin JDK 21.0.13+9 and Node.js 22.23.2.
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
