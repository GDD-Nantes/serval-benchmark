# Configuration

`config.yaml` holds every setting of the experiments; the `Snakefile` and the scripts read it (`scripts/common.py`).
The values are those of the experiments of the paper, on a server with 16 cores and 62 GB of memory.

## Keys

| Key | Value | Meaning |
|---|---|---|
| `data` | `serval-data` | downloads (`download/`), QLever indexes (`qlever/`), data of the QLever and Virtuoso clients (`clients/`), image archives (`images/`); about 30 GB |
| `output` | `output` | working directories, runs, results, logs and traces (`output/<federation>/…`), summary (`output/summary/`) |
| `timeout` | `120` | seconds after which a run is stopped (outcome timeout); FedX's own query timeout is raised to the same value |
| `endpoint.cpus` | `"0-7"` | cores of QLever and of the SERVAL proxy |
| `endpoint.cap` | `8` | requests that the proxy sends to QLever at once (`--max-concurrent`), and queries QLever runs in parallel (`-j`); further requests wait at the proxy |
| `endpoint.idle_max` | `660` | seconds to wait, before a run, for the endpoint to be idle (no request of an earlier run in progress, queued, or executed by QLever); above QLever's own limit of 600 s per query. After that, the endpoint is restarted once and the run waits again |
| `engines.image` | `serval/engines:2026-12-01` | Docker image of the client engines (`engines/README.md`): the latest releases on 2026-12-01; `serval/engines:2026-11-12` for the campaign of 2026-11 |
| `engines.archive` | `serval-data/images/serval-engines-2026-12-01.tar.gz` | where `scripts/images.py` loads the image from, and `engines/build.py` saves it to |
| `engines.cpus` | `"8-15"` | cores of the containers of the client engines and of the QLever and Virtuoso clients |
| `engines.memory` | `16g` | memory of these containers (no swap), the endpoint's memory; 24g for the campaign of 2026-11 |
| `engines.work_memory_gb` | `12` | each engine's own memory limit in GB, within its container and with room for its runtime (75 %): the JVM heap of the Java engines (`JAVA_TOOL_OPTIONS=-Xmx12g`), Node.js's heap for Comunica (`NODE_OPTIONS=--max-old-space-size=12288`), the QLever client's `-m`, and the Virtuoso client's `MaxQueryMem` plus its buffers (`engines/clients.py`). The campaign of 2026-11 had a JVM heap of 15.7 GB (`-Xmx16088m`, a quarter of the server's memory), Node.js's default of 4.1 GB, QLever 6 GB and Virtuoso 6 GB plus its buffers |
| `engines.list` | 8 engines | the engines run on every query, in this order; names in `engines/README.md` (`comunica`: the release; `comunica-dev`, the development version of the campaign of 2026-11) |
| `federations.<fed>.qlever_port` | 7011, 7001 | port of QLever (localhost only) |
| `federations.<fed>.proxy_port` | 7013, 7003 | port of the SERVAL proxy, the base of the member endpoints |
| `federations.<fed>.check_graph` | a member's graph | the member endpoint that `scripts/endpoint.py start` checks |
| `federations.<fed>.repetitions` | 3, 1 | runs of every query (`r1`, `r2`, `r3`); the summary keeps the median run |
| `federations.<fed>.workloads` | 4, 3 | directories of `queries/<fed>/` run for the federation (`queries/README.md`) |
| `setting` | text | description of the setting, copied into every `REPORT.md` |

`--config lrb_file=PATH` (on the command line, not in the file) gives `snakemake check_queries` the LargeRDFBench authors'
query file (main `README.md`).

## Adapting to another server

- **Cores and memory:** set `endpoint.cpus` and `engines.cpus` to two disjoint sets of cores, so that the engines cannot
  slow the endpoint down, and `engines.memory` and `engines.work_memory_gb` to the memory available (the engine's own limit below
  the container's, with room for its runtime).
- **Ports:** the queries of `queries/` name their member endpoints with the proxy ports 7013 (LargeRDFBench) and 7003
  (FedShop200). With other `proxy_port` values, regenerate them first: `python3 scripts/generate_queries.py --write`.
  The QLever and Virtuoso clients use the ports 7051 and 7031 (`engines/clients.py`).
- **Timeout and repetitions:** `timeout` and `repetitions` change the measurement; the results are comparable with the
  paper's only with the values above.
