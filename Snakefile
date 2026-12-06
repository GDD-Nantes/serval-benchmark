# SERVAL: the experiments, step by step (README.md). Snakemake 6.8 or later; run with one core (-c1): the runs
# must not overlap, one engine at a time against the endpoint.
#
#   snakemake -c1 download         the archives of the federations from Zenodo, checked by MD5 (scripts/index.py)
#   snakemake -c1 index            the QLever indexes, built from the archives
#   snakemake -c1 largerdfbench    with its endpoint started (scripts/endpoint.py start largerdfbench): reference
#                                  answers, every engine on every case and repetition, evaluation, execution times,
#                                  trace metrics
#   snakemake -c1 fedshop200       the same for FedShop200
#   snakemake -c1 summary          outcome tables, figures, and the explorer over both federations (output/summary/)
#   snakemake -c1 motivation       with the LargeRDFBench endpoint started: LargeRDFBench S6 with the source assignment
#                                  of its authors as Value/Service queries (Fig. 1 of the paper), in its own working
#                                  directories (motivation-truth, motivation-r1, ...)
#   snakemake -c1 check_queries    regenerate queries/ from its sources and compare (queries/README.md)
configfile: "config/config.yaml"

OUT = config["output"]
DATA = config["data"]
FEDS = list(config["federations"])
ENGINES = config["engines"]["list"]
SERVERS = ["qlever", "virtuoso"]  # SPARQL servers used as engines (engines/clients.py)


def reps(fed):
    return [f"r{i}" for i in range(1, config["federations"][fed]["repetitions"] + 1)]


def base(fed):
    return f"http://localhost:{config['federations'][fed]['proxy_port']}/"


localrules: download, index, summary, largerdfbench, fedshop200, motivation, check_queries


ARCHIVES = {"largerdfbench": "rdf_datasets.zip", "fedshop200": "fedshop_dataset.zip"}


rule download:
    input: [f"{DATA}/download/{ARCHIVES[fed]}" for fed in FEDS]


rule download_archive:
    output: DATA + "/download/{archive}"
    params: fed=lambda w: {v: k for k, v in ARCHIVES.items()}[w.archive]
    shell: "python3 scripts/index.py download {params.fed}"


rule index:
    input: expand(DATA + "/qlever/{fed}/{fed}.meta-data.json", fed=FEDS)


rule build_index:
    input: lambda w: f"{DATA}/download/{ARCHIVES[w.fed]}"
    output: DATA + "/qlever/{fed}/{fed}.meta-data.json"
    shell: "python3 scripts/index.py build {wildcards.fed}"


def lrb_args(wildcards):
    """--lrb-file and --lrb-queries for scripts/generate_queries.py, from --config lrb_file=... lrb_queries=..."""
    if config.get("lrb_file") and config.get("lrb_queries"):
        return f"--lrb-file {config['lrb_file']} --lrb-queries {config['lrb_queries']}"
    return ""


rule check_queries:
    """Regenerate the workloads from their sources and compare them with queries/ (scripts/generate_queries.py):
    FedShop200 from FeDivers; LargeRDFBench from its authors' file and the edition's queries.zip, if given as
    --config lrb_file=... lrb_queries=..."""
    params: lrb=lrb_args
    shell: "python3 scripts/generate_queries.py {params.lrb}"


rule workdir:
    """The queries of a working directory (repetition r1, r2, ..., or truth). config/config.yaml is not an input:
    adding an engine or a repetition must not rebuild the working directories, which would compute the reference answers
    and evaluate every repetition again. After a change of the workloads of a federation in config/config.yaml, delete
    the working directories of that federation (or their queries.done) to rebuild them."""
    input: "queries/README.md"
    output: touch(OUT + "/{fed}/{name}/queries.done")
    shell: "python3 scripts/workdir.py {wildcards.fed} {wildcards.name}"


rule truth:
    """Reference answers, evaluated by the endpoint (scripts/ground_truth.py): for a federation with reference: graph
    (both since 2026-12-04), its iri form with SERVICE evaluated as GRAPH; with reference: flat, the flat version of
    every query. The flat versions are not computed for reference: graph (since 2026-12-06; rule check_assignment)."""
    input: OUT + "/{fed}/truth/queries.done"
    output: touch(OUT + "/{fed}/truth/reference/truth.done")
    log: OUT + "/{fed}/truth/ground-truth.log"
    params: base=lambda w: base(w.fed)
    shell:
        "python3 scripts/endpoint.py check {wildcards.fed} && "
        "WORK={OUT}/{wildcards.fed}/truth python3 scripts/ground_truth.py {params.base} > {log} 2>&1"


rule motivation_truth:
    """Reference answers of the motivation queries: as for the other queries, the query as written (S6) with SERVICE
    evaluated as GRAPH, copied for S6-jou and S6-uoj (since 2026-12-04; their flat versions before)."""
    input: OUT + "/largerdfbench/motivation-truth/queries.done"
    output: touch(OUT + "/largerdfbench/motivation-truth/reference/truth.done")
    log: OUT + "/largerdfbench/motivation-truth/ground-truth.log"
    params: base=base("largerdfbench")
    shell:
        "python3 scripts/endpoint.py check largerdfbench && "
        "WORK={OUT}/largerdfbench/motivation-truth python3 scripts/ground_truth.py {params.base} > {log} 2>&1"


rule check_assignment:
    """Whether the federated queries, with their source assignment and decomposition, have the answers of the original
    queries over the union of the members: their flat versions (scripts/ground_truth.py --flat, log
    truth/ground-truth-flat.log), then each query as written or SERVICE-IRI query with SERVICE as GRAPH against its flat
    version (scripts/check_assignment.py). Not needed to judge the runs. With the endpoint started, not while engines
    run: snakemake -c1 output/<fed>/truth/assignment.md"""
    input: OUT + "/{fed}/truth/reference/truth.done"
    output: OUT + "/{fed}/truth/assignment.md"
    log: OUT + "/{fed}/truth/check-assignment.log"
    params: base=lambda w: base(w.fed)
    shell:
        "python3 scripts/endpoint.py check {wildcards.fed} && "
        "WORK={OUT}/{wildcards.fed}/truth python3 scripts/ground_truth.py {params.base} --flat "
        "> {OUT}/{wildcards.fed}/truth/ground-truth-flat.log 2>&1 && "
        "python3 scripts/check_assignment.py {wildcards.fed} > {log} 2>&1"


rule blank_nodes:
    """SERVICE as GRAPH, the query of the reference answers, has the semantics of SERVICE: a sufficient condition on the
    blank nodes of the members, the queries and the references (scripts/check_assignment.py --blank-nodes). With the
    endpoint started, not while engines run: snakemake -c1 output/<fed>/truth/blank-nodes.md"""
    input: OUT + "/{fed}/truth/reference/truth.done"
    output: OUT + "/{fed}/truth/blank-nodes.md"
    log: OUT + "/{fed}/truth/blank-nodes.log"
    shell:
        "python3 scripts/endpoint.py check {wildcards.fed} && "
        "python3 scripts/check_assignment.py {wildcards.fed} --blank-nodes > {log} 2>&1"


rule run:
    """Every case of a repetition with one engine (scripts/run_engines.py); resumes where it stopped."""
    input:
        queries=OUT + "/{fed}/{rep}/queries.done",
        truth=lambda w: f"{OUT}/{w.fed}/{'motivation-truth' if w.rep.startswith('motivation') else 'truth'}"
                        "/reference/truth.done",
    output: touch(OUT + "/{fed}/{rep}/runs/{engine}.done")
    log: OUT + "/{fed}/{rep}/runs-{engine}.log"
    params: clients=lambda w: "python3 engines/clients.py start && " if w.engine in SERVERS else ""
    shell:
        "python3 scripts/endpoint.py check {wildcards.fed} && {params.clients}"
        "python3 scripts/run_engines.py {OUT}/{wildcards.fed}/{wildcards.rep} {wildcards.fed} {wildcards.engine} > {log} 2>&1"


rule evaluate:
    """Outcomes (REPORT.md, results.csv), execution times (exec-times.csv), and why the failed runs failed
    (failures.csv) of a repetition."""
    input: lambda w: expand(OUT + "/{fed}/{rep}/runs/{engine}.done", fed=w.fed, rep=w.rep, engine=ENGINES)
    output: OUT + "/{fed}/{rep}/results.csv", OUT + "/{fed}/{rep}/exec-times.csv", OUT + "/{fed}/{rep}/failures.csv"
    log: OUT + "/{fed}/{rep}/evaluate.log"
    params:
        engines=" ".join(ENGINES),
        timeout=config["timeout"],
    shell:
        "python3 scripts/endpoint.py check {wildcards.fed} && "
        "WORK={OUT}/{wildcards.fed}/{wildcards.rep} FED={wildcards.fed} T={params.timeout} ENGINES=\"{params.engines}\" "
        "python3 scripts/evaluate.py {OUT}/{wildcards.fed}/endpoint/proxy.log > {log} 2>&1 && "
        "python3 scripts/exec_times.py {OUT}/{wildcards.fed}/endpoint {OUT}/{wildcards.fed}/{wildcards.rep} >> {log} 2>&1 && "
        "python3 scripts/failures.py {OUT}/{wildcards.fed}/{wildcards.rep} >> {log} 2>&1"


rule traces:
    """Per run, what the endpoint did: requests, probes, repeated requests, endpoint work (scripts/trace_metrics.py)."""
    input: OUT + "/{fed}/{rep}/results.csv"
    output: OUT + "/{fed}/{rep}/trace-runs.csv"
    shell:
        "python3 scripts/trace_metrics.py runs {OUT}/{wildcards.fed}/endpoint/trace.jsonl {OUT}/{wildcards.fed}/{wildcards.rep} -o {output}"


rule largerdfbench:
    input: expand(OUT + "/largerdfbench/{rep}/trace-runs.csv", rep=reps("largerdfbench"))


rule fedshop200:
    input: expand(OUT + "/fedshop200/{rep}/trace-runs.csv", rep=reps("fedshop200"))


rule motivation:
    input: expand(OUT + "/largerdfbench/motivation-{rep}/trace-runs.csv", rep=reps("largerdfbench"))


rule summary:
    input:
        [OUT + f"/{fed}/{rep}/trace-runs.csv" for fed in FEDS for rep in reps(fed)]
    output: OUT + "/summary/outcomes.md", OUT + "/summary/explore/index.html"
    shell: "python3 scripts/summarize.py && python3 scripts/explore.py"
