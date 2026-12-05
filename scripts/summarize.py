#!/usr/bin/env python3
"""Summary of the experiments over both federations (rule summary), in OUTPUT/summary/:

  cases.csv     one row per federation, workload, query and engine (the workloads of config/config.yaml): the median run of the repetitions (a failed run
                counting as infinitely slow; when most runs fail, the most frequent failure), with the outcomes of all
                runs and the repetition of the median run (rep); answers is the number of answers it returned; time is the
                execution time (exec-times.csv: from the
                engine's first request to its last answer), process the time of the engine's process (results.csv)
  explore/      the interactive explorer of these results (scripts/explore.py)
  outcomes.md   per federation and workload: queries answered correctly, wrong answers (W), errors (E) and timeouts (T)
                of each engine, the median and total execution time of its correct answers, and the virtual best engine
                (the fastest correct engine of each query)
  cactus.pdf    per federation and workload, the execution times of each engine's correct answers in increasing order
  traces.md     per engine and workload, what the engine cost the endpoint (scripts/trace_metrics.py summary)

Usage: python3 scripts/summarize.py
"""
import csv
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from common import CONFIG, FORMS, ROOT, WORKLOAD_LABELS, path, reported_forms, step

FAILURES = ["wrong", "error", "timeout"]
LABELS = {code: workload for workload, code in FORMS.items()}
NAMES = {"jena": "Jena 6.3.0", "rdf4j": "RDF4J 6.1.0", "fedx": "FedX 6.1.0", "fedx-modified": "FeDivers-exec",
         "hefquin": "HeFQUIN 0.0.14", "hefquin-serval": "HeFQUIN-serval (main eefe6c0)", "hefquin-patched": "HeFQUIN (patched)", "comunica-dev": "Comunica (dev.)", "comunica": "Comunica 5.5.1",
         "qlever": "QLever 0.6.0 (client)", "virtuoso": "Virtuoso 7.2.17 (client)"}


def load(work):
    times = {(r["query"], r["form"], r["engine"]): r["exec"] for r in csv.DictReader(open(work / "exec-times.csv"))}
    rows = []
    for r in csv.DictReader(open(work / "results.csv")):
        exec_ = times.get((r["query"], r["form"], r["engine"]))
        r["time"] = max(float(exec_), 0.0) if exec_ else None
        if r["outcome"] == "correct" and r["time"] is None:
            sys.exit(f"{work}: no execution time for the correct run {r['query']}-{r['form']}-{r['engine']}")
        rows.append(r)
    return rows


def combine(repetitions):
    by = defaultdict(list)
    for rows in repetitions:
        for r in rows:
            by[(r["query"], r["form"], r["engine"])].append(r)
    out = []
    for (q, f, e), rs in by.items():
        ok = sorted((r for r in rs if r["outcome"] == "correct"), key=lambda r: r["time"])
        if 2 * len(ok) > len(rs):
            chosen = ok[len(rs) // 2]
        else:
            count = Counter(r["outcome"] for r in rs if r["outcome"] != "correct")
            failure = min(count, key=lambda o: (-count[o], FAILURES.index(o)))
            same = sorted((r for r in rs if r["outcome"] == failure), key=lambda r: int(r["requests"] or 0))
            chosen = same[(len(same) - 1) // 2]
        out.append({"query": q, "form": f, "engine": e, "outcome": chosen["outcome"], "time": chosen["time"],
                    "process": float(chosen["seconds"]), "answers": chosen["answers"], "requests": chosen["requests"],
                    "mb": chosen["mb"],
                    "outcomes": " ".join(r["outcome"] for r in rs), "rep": rs.index(chosen) + 1})
    return out


def main():
    out = path("output") / "summary"
    out.mkdir(exist_ok=True)
    engines = CONFIG["engines"]["list"]
    cases, lines = [], ["# SERVAL: Outcomes", "",
                        "Per engine: queries answered correctly (W wrong answers, E errors, T timeouts), median and total "
                        "execution time (s) of the correct answers. Each formulation of a query counts as one query; an "
                        "engine's result on a query is its median run.", "",
                        "LargeRDFBench's queries as written (as-written) are its iri workload "
                        "(config/config.yaml).", ""]
    for fed, f in CONFIG["federations"].items():
        reps = [path("output") / fed / f"r{i}" for i in range(1, f["repetitions"] + 1)]
        forms = reported_forms(fed)  # LargeRDFBench: not the service-iri queries, the same as those as written
        rows = [r for r in combine([load(w) for w in reps]) if r["form"] in forms]
        for r in rows:
            cases.append({"federation": fed, "workload": LABELS[r["form"]], **r})
        for workload in f["workloads"]:
            form = FORMS[workload]
            rs = [r for r in rows if r["form"] == form]
            n = len({r["query"] for r in rs})
            lines += [f"## {fed}, {workload} ({n} queries, {len(reps)} repetition{'s' if len(reps) > 1 else ''})", "",
                      "| Engine | correct | W | E | T | median (s) | total (s) |", "|---|---|---|---|---|---|---|"]
            best = {}
            for e in engines:
                mine = [r for r in rs if r["engine"] == e]
                c = Counter(r["outcome"] for r in mine)
                t = [r["time"] for r in mine if r["outcome"] == "correct"]
                for r in mine:
                    if r["outcome"] == "correct" and (r["query"] not in best or r["time"] < best[r["query"]][0]):
                        best[r["query"]] = (r["time"], e)
                lines.append(f"| {NAMES.get(e, e)} | {c['correct']} | {c['wrong']} | {c['error']} | {c['timeout']} | "
                             f"{statistics.median(t) if t else float('nan'):.2f} | {sum(t):.0f} |")
            vbe = [t for t, _ in best.values()]
            lines += [f"| Virtual best engine | {len(best)} | | | | {statistics.median(vbe) if vbe else float('nan'):.2f} "
                      f"| {sum(vbe):.0f} |", ""]
    with open(out / "cases.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["federation", "workload", "query", "form", "engine", "outcome", "time",
                                           "process", "answers", "requests", "mb", "outcomes", "rep"])
        w.writeheader()
        w.writerows(cases)
    (out / "outcomes.md").write_text("\n".join(lines) + "\n")
    cactus(cases, engines, out / "cactus.pdf")
    traces = [str(path("output") / fed / f"r{i}" / "trace-runs.csv") for fed, f in CONFIG["federations"].items()
              for i in range(1, f["repetitions"] + 1)]
    keep = ["%s=%s" % (t, ",".join(sorted(reported_forms(Path(t).parent.parent.name)))) for t in traces]
    subprocess.run([sys.executable, str(ROOT / "scripts" / "trace_metrics.py"), "summary", *keep,
                    "--markdown", str(out / "traces.md")], stdout=subprocess.DEVNULL, check=True)
    step(f"summary in {out}")


def cactus(cases, engines, file):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    panels = [(fed, w) for fed, f in CONFIG["federations"].items() for w in f["workloads"]]
    fig, axes = plt.subplots(1, len(panels), figsize=(3.2 * len(panels), 3.2), squeeze=False)
    for ax, (fed, workload) in zip(axes[0], panels):
        rs = [c for c in cases if c["federation"] == fed and c["workload"] == workload]
        for e in engines:
            t = sorted(c["time"] for c in rs if c["engine"] == e and c["outcome"] == "correct")
            if t:
                ax.step(range(1, len(t) + 1), t, where="post", label=NAMES.get(e, e), linewidth=1.2)
        ax.set_yscale("log")
        ax.set_title(f"{fed}, {WORKLOAD_LABELS.get(workload, workload)}", fontsize=9)
        ax.set_xlabel("queries answered correctly", fontsize=8)
        ax.axhline(CONFIG["timeout"], color="gray", linewidth=0.5, linestyle="--")
    axes[0][0].set_ylabel("execution time (s)", fontsize=8)
    axes[0][-1].legend(fontsize=6, loc="lower right")
    fig.tight_layout()
    fig.savefig(file)


if __name__ == "__main__":
    main()
