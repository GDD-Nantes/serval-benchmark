# SERVAL: Benchmarking the Execution of SPARQL SERVICE Queries

SERVAL measures how SPARQL engines execute federated queries whose source assignment is given: every query states, with
`SERVICE` clauses, which members of the federation answer which part of it. The source assignments are exact (computed on
the data), so that the measures are about execution, not source selection. SERVAL runs engines as they are, on two frozen
federations served by a single SPARQL endpoint behind a tracing proxy, and checks every answer against reference answers.

- **Federations:** LargeRDFBench (Interoperable Edition, 13 members, 1.0 billion triples) and FedShop200 (200 members,
  43 million quads), each loaded into one QLever index, every member a named graph.
- **Workloads** (`queries/README.md`): each query in three formulations of the same exact assignment, SERVICE-IRI
  (constant endpoints), GP-aware and result-aware Value/Service queries (`SERVICE ?g` bound by `VALUES`); for
  LargeRDFBench, also the queries as written by its authors. LargeRDFBench: 4 × 24 cases; FedShop200: 3 × 170 cases.
- **Engines** (`engines/README.md`): Jena, RDF4J, FedX, a modified FedX, HeFQUIN and a patched HeFQUIN, Comunica, and QLever
  and Virtuoso used as clients.
- **Measures:** outcome of every run (correct, wrong answers, error, timeout), execution time (from the engine's first
  request to its last answer, without start-up and exit), and every request the engine sends, with its full text, from
  the proxy's trace.

## Requirements

Linux with Docker, Python 3.8 or later with PyYAML and matplotlib, Snakemake 6.8 or later, unzip. The settings of
`config/config.yaml` assume 16 cores (the endpoint on cores 0–7, the engines on 8–15) and 62 GB of memory. Disk: about
30 GB for the data and indexes, a few GB for the results and traces. Duration: about 3 hours for the indexes, 16 hours for
LargeRDFBench (three repetitions), 10 hours for FedShop200.

## Reproducing the experiments, step by step

Every step writes to `serval-data/` (data, indexes, image archives) or `output/` (runs, results, logs and traces); both
paths are set in `config/config.yaml`.

**1. Images.** Load the image of the engines (from its archive, see `engines/README.md`), QLever and Virtuoso, and set up
the QLever and Virtuoso clients:

    python3 scripts/images.py
    python3 scripts/clients.py setup

**2. Data and indexes.** Download the federations from Zenodo (checked by MD5; behind an HTTP proxy, set `https_proxy`) and build their QLever indexes:

    snakemake -c1 index

**3. LargeRDFBench.** Start its endpoint (QLever and the SERVAL proxy; the start reads the index once and checks that
the endpoint adds no delay and refuses no call), then compute the reference answers and run every engine on every case
in each repetition; each repetition is evaluated (`REPORT.md`, `results.csv`, `exec-times.csv`) and its trace analysed
(`trace-runs.csv`). Stop the endpoint at the end.

    python3 scripts/endpoint.py start largerdfbench
    snakemake -c1 largerdfbench
    python3 scripts/endpoint.py stop largerdfbench

**4. FedShop200.** The same:

    python3 scripts/endpoint.py start fedshop200
    snakemake -c1 fedshop200
    python3 scripts/endpoint.py stop fedshop200

**5. Summary.** Outcome tables, the cactus plot and the trace metrics of both federations, in `output/summary/`:

    snakemake -c1 summary

**Optional: the queries.** `queries/` holds the workloads; they can be regenerated from their sources and compared
with it (the FeDivers queries are fetched with git; the LargeRDFBench authors' file, if given, adds the queries as
written):

    curl -sSL -o lrb-sparql11.txt "https://drive.google.com/uc?export=download&id=0BzemFAUFXpqON0tvZUoyVXNPdGM&resourcekey=0-YkSSfCzUECkgiZQ-QII9cA"
    snakemake -c1 check_queries --config lrb_file=lrb-sparql11.txt

(sha256 of the authors' file: `39a31b9a298615392bd627c2eca45f3e893fb2668b00ac384b2e3a547525063d`; all 800 queries are
regenerated identical.)

The runs resume where they stopped: run the same `snakemake` command again after an interruption (with the endpoint
started). `snakemake -c1 -n largerdfbench` lists what remains to be done.

## How a run is made

`scripts/run_engines.py` runs one engine at a time, each case once per repetition, with a timeout of 120 s. Before
every run it waits until the endpoint is idle (no request of an earlier run in progress, queued at the proxy, or
executed by QLever), restarting the endpoint once if it stays busy for 660 s, and clears the endpoint's cache. Each
client engine runs in a fresh container. The proxy (`endpoint/serval_proxy.py`) sends at most 8 requests at once to
QLever, as public endpoints bound their concurrency, and records every request in `output/<federation>/endpoint/`:
`proxy.log` (arrival, completion, wait for the cap, status, bytes) and `trace.jsonl` (with the full query text).

## Layout

| Path | Content |
|---|---|
| `config/config.yaml` | federations, workloads, engines, repetitions, timeout, cores, ports |
| `Snakefile` | the steps: index, workdir, truth, run, evaluate, traces, summary |
| `queries/` | the workloads (`queries/README.md`) |
| `endpoint/` | the SERVAL proxy, the endpoint check, the member lists |
| `engines/` | the engine image (`Dockerfile`, `build.py`), the HeFQUIN patch, `Rdf4jRun`, the Virtuoso client's configuration |
| `scripts/` | indexes, endpoint, clients, working directories, reference answers, runs, evaluation, execution times, traces, summary; the tools that generated the queries |

## Licence

To be decided.
