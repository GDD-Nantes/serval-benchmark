# How each engine is configured

Every engine runs in its default configuration ([`../README.md`](../README.md)). This directory makes that
configuration available: for each engine, what the benchmark sets, the default configuration that applies otherwise
(copied here), how to read it from the engine image `serval/engines:2026-12-01`, and where it comes from upstream. It
also records the HTTP requests that each engine sends to a SPARQL endpoint: the result format and the compression it
asks for, which the measure "data received" depends on. Collected on 2026-12-01 with [`extract.py`](extract.py) and
[`check_qlever.py`](check_qlever.py), on the latest releases. The image of the runs in `results/`,
`serval/engines:2026-11-12` (Jena 6.2.0, RDF4J and FedX 5.3.2, Comunica at git `9b43a2c`, QLever `a96c6ce`, Virtuoso
7.2.7), was described by the files of commit `91a5cb9`. Changes since: FedX 6.1 has two new settings
(`isEnableGroupedSourceSelection = true`, `isEnableTripleRefSupport = false`); RDF4J and FedX no longer offer the
SPARQL-star result formats in their `Accept` header (SPARQL XML stays preferred); Comunica 5.5.1 sends one `COUNT` instead
of two before the pattern; QLever v0.6.0 has three runtime parameters fewer than `a96c6ce`.

The commands below read the image without network and change nothing:

    IMG=serval/engines:2026-12-01
    docker run --rm --network none $IMG <command>

## Configuration of each engine

| Engine | Set by the benchmark | Default configuration (copy here) | Read it from the image | Upstream |
|---|---|---|---|---|
| Jena 6.3.0 | nothing (`arq.query`); JVM heap (below) | none: ARQ's built-in defaults | – | Apache Jena 6.3.0 |
| RDF4J 6.1.0 | an empty in-memory repository ([`Rdf4jRun.java`](../runners/Rdf4jRun.java)); JVM heap | none: RDF4J's built-in defaults; `SERVICE` through its SPARQL client (Apache HttpClient) | – | Eclipse RDF4J 6.1.0 |
| FedX 6.1.0 | the members (`runs/members.txt`), `enforceMaxQueryTime` 120 instead of 30 ([`Rdf4jRun.java`](../runners/Rdf4jRun.java)); JVM heap | [`fedx/FedXConfig-defaults.txt`](fedx/FedXConfig-defaults.txt): every getter of a new `FedXConfig`, e.g. bound-join blocks of 25 bindings, 20 join and 20 union worker threads, 10 left-join threads, `SERVICE` as bound join, grouped source selection | `docker run --rm --network none -v $PWD/engines/defaults/fedx:/d -w /d $IMG java -cp '/opt/serval/rdf4j/lib/*' FedXDefaults.java` ([`FedXDefaults.java`](fedx/FedXDefaults.java)) | class `org.eclipse.rdf4j.federated.FedXConfig`, RDF4J 6.1.0 |
| FedX, modified | every option but `--stats`, `-m`, `-l`: `--timeout 120000 --block-size 30 --union-workers 1000 --join-workers 1000 --lj-workers 1000`, one `--fm` per member ([`scripts/run_engines.py`](../../scripts/run_engines.py)); JVM heap | [`fedx-modified/help.txt`](fedx-modified/help.txt): its options | `java -jar /opt/serval/fedx-custom/custom-fedx.jar --help` | `jars/custom-fedx.jar` of the [FeDivers experiments](https://github.com/GDD-Nantes/fedivers-experiments) |
| HeFQUIN 0.0.14 | the federation description `runs/federation.ttl` ([`scripts/make_federation.py`](../../scripts/make_federation.py)); JVM heap | [`hefquin/config/DefaultConfDescr.ttl`](hefquin/config/DefaultConfDescr.ttl): the engine configuration that HeFQUIN loads when `--confDescr` is not given (its class `HeFQUINEngineBuilder` refers to it). The jar also holds `DefaultConfDescrExtended.ttl`, which no HeFQUIN class names, and `DefaultFedConf.ttl`, used only by HeFQUIN's server; both are copied here | `unzip -p /opt/serval/hefquin/HeFQUIN-0.0.14/libs/hefquin-cli-0.0.14.jar config/DefaultConfDescr.ttl` | `hefquin-cli-0.0.14.jar` of the [HeFQUIN 0.0.14](https://github.com/LiUSemWeb/HeFQUIN) release |
| Comunica 5.5.1 | `--serviceAllowVariableTargets`; members addressed by path | [`comunica/config-default.json`](comunica/config-default.json), which imports `config/config-default-v5-4-1.json` of `@comunica/config-query-sparql`; [`comunica/config-query-sparql/config/`](comunica/config-query-sparql/config/): that file and the files it imports, transitively (218 files) | `cat /opt/serval/comunica/engines/query-sparql/config/config-default.json`; the imported files are under `/opt/serval/comunica/engines/config-query-sparql/config/` | [comunica/comunica](https://github.com/comunica/comunica) at the tag `v5.5.1`, `engines/query-sparql/config/` and `engines/config-query-sparql/config/` |
| QLever (client) | the options of [`engines/clients.py`](../clients.py): `-m "12 GB" -c "0 B" -s 600s -j 8` (6 GB for the runs in `results/`), `disable-caching=true`; an index of one triple | [`qlever/client-settings.json`](qlever/client-settings.json): every runtime parameter, as the running server reports it | `curl 'http://127.0.0.1:7051/?cmd=get-settings'` (the client running) | QLever v0.6.0 |
| Virtuoso (client) | the whole configuration file, [`../virtuoso-client.ini`](../virtuoso-client.ini), with `MaxQueryMem` written at each start (9G; 6G for the runs in `results/`), and three grants for `SERVICE` ([`engines/clients.py`](../clients.py)) | the same file | `docker exec serval-virtuoso-client cat /serval-db/virtuoso.ini` (the client running) | Virtuoso 7.2.17 |

The endpoint itself (QLever, port 7011 or 7001) has the same runtime parameters as the QLever client:
[`qlever/endpoint-settings.json`](qlever/endpoint-settings.json) (`curl 'http://127.0.0.1:7011/?cmd=get-settings'`).
Every engine runs on cores 8–15 in a container of 16 GB, with an own memory limit of 12 GB
([`config/config.yaml`](../../config/config.yaml): `engines.memory`, `engines.work_memory_gb`): the JVM heap `-Xmx12g` is
passed as `JAVA_TOOL_OPTIONS` to the Java engines (Jena, RDF4J, FedX, the modified FedX, HeFQUIN), and
`--max-old-space-size=12288` as `NODE_OPTIONS` to Comunica; the files of this directory were extracted with these settings.
The runs in `results/` had 24 GB, `-Xmx16088m` (15.7 GB), and Node.js's default heap (4.1 GB).

## Requests to the endpoint: result format and compression

Each engine sent the query `SELECT ?s ?o WHERE { SERVICE <http://localhost:7190/sparql> { ?s <http://example.org/p> ?o } }`
([`requests/q.rq`](requests/q.rq)) to a dummy endpoint on `localhost:7190`, which recorded the requests
([`requests/requests.jsonl`](requests/requests.jsonl): method, target, all headers, query) and answered empty results in
the format negotiated. Then one `SELECT` of 2,000 rows was sent directly to the QLever endpoint of LargeRDFBench (port
7011, not through the proxy) with the `Accept` and `Accept-Encoding` headers of each engine
([`requests/qlever-answers.txt`](requests/qlever-answers.txt)):

| Engine | Requests for one `SERVICE` clause | `Accept` (preferred type) | `Accept-Encoding` | QLever answers | Bytes for the 2,000 rows |
|---|---|---|---|---|---|
| Jena 6.3.0 | 1 `GET` | SPARQL JSON (then XML 0.9, TSV 0.7, CSV 0.5) | – | JSON | 301,250 |
| RDF4J 6.1.0 | 1 `GET` | SPARQL XML (all others 0.8) | `gzip,deflate` | XML, deflate | 7,963 |
| FedX 6.1.0 | 1 `GET` | SPARQL XML (all others 0.8) | `gzip,deflate` | XML, deflate | 7,963 |
| FedX, modified | 1 `GET` | SPARQL XML (all others 0.8) | `gzip,deflate` | XML, deflate | 7,963 |
| HeFQUIN 0.0.14 | 2 `GET`: a `COUNT`, then the pattern | SPARQL JSON (Jena's header) | – | JSON | 301,250 |
| Comunica 5.5.1 | 3 `GET`: the service description (no query; RDF formats), a `COUNT`, then the pattern | SPARQL JSON (then XML 0.7) | `br,gzip,deflate` | JSON, deflate | 7,887 |
| QLever (client) | 1 `POST` (`application/sparql-query`) | SPARQL JSON | – | JSON | 301,250 |
| Virtuoso (client) | 1 `GET` | SPARQL XML (then RDF formats) | – | XML | 399,314 |

The proxy forwards these headers and the response unchanged, and counts the bytes of the response body as it sends
them. "Data received" (`results.csv`, `mb`) is therefore measured in the format and the content encoding that each
engine negotiates: compressed for RDF4J, FedX, the modified FedX, and Comunica; XML for Virtuoso. The proxy logs neither
the media type nor the encoding. On the runs, the same requests give the same ratio: on LargeRDFBench S1 (SERVICE-IRI),
Jena and QLever (client) receive 17.1 kB for their 2 requests, RDF4J and FedX 3.0 kB for the same 2 requests, Virtuoso
21.7 kB; on C8, 613 identical requests bring 1.66 MB to Jena and 0.24 MB to RDF4J.
