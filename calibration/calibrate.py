#!/usr/bin/env python3
"""Calibration of the SERVAL measures (calibration/README.md). The harness, the proxy and the scripts that compute the
measures run as they are, on a stub endpoint and a fake engine whose true instants and transfers are known, and every
measure is compared with the truth.

Real: scripts/run_engines.py (the Harness: idle wait, clear-cache, start and end of each run, the timeout wrapper
`timeout -k 10 T bash -c`, the redirection of the answers to their file, curl for the server engines),
endpoint/serval_proxy.py (with --max-concurrent 4 and --backend-token, as on wan), scripts/evaluate.py (outcome,
requests, data received, non-200), scripts/exec_times.py (first request, answers written, execution time) and
summarize.combine (the median run of the repetitions).
Replaced: QLever by calibration/stub_endpoint.py; the engines by calibration/fake_engine.py, as a client engine (a
process, as Jena) and as a server engine (queried by curl, as the QLever client); the container of the engine image by
a local process, since the image has no Python: the command and its timeout wrapper are those of the campaigns,
without `docker run`, which only adds to the time before the first request.

Usage: python3 calibration/calibrate.py [--reps 3] [--tolerance-ms 10]
Writes output/calibration/<UTC time>/: REPORT.md, calibration.csv, truth.jsonl, the working directories and the logs.
Exit code 1 if a check fails.
"""
import argparse
import csv
import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "scripts"), str(HERE)]
import fake_engine  # noqa: E402
import run_engines  # noqa: E402
import summarize  # noqa: E402
from common import http_get, path  # noqa: E402

STUB, PROXY, SERVER = 7291, 7293, 7295
FED = "largerdfbench"  # its member graphs (endpoint/graphs-largerdfbench.txt) name the member endpoints
T = 12  # the timeout of the runs (120 s in the campaigns), so that the time-out scenario is short
GRAPHS = ROOT / "endpoint" / f"graphs-{FED}.txt"
BASE = f"http://localhost:{PROXY}/"  # the members' base given to the harness, as on wan (common.base_url)
DIRECT = f"http://127.0.0.1:{PROXY}/"  # the same proxy, for the fake engines
ENGINE = {"client": "calib", "server": "calib-server"}
EVALUATE = ("import sys; sys.path.insert(0, %r); import evaluate; "
            "evaluate.NAMES.update({'calib': 'fake client engine', 'calib-server': 'fake server engine'}); "
            "sys.argv = ['evaluate.py', %r]; evaluate.main()")


def busy(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def patch_harness(truth):
    """The harness as it is, but a client engine is the fake engine, run as a local process (see the docstring)."""
    boxed_args = run_engines.Harness.boxed_args

    def local(self, cmd):
        args = boxed_args(self, cmd)
        return args[args.index(self.image) + 1:]  # timeout -k 10 T bash -c CMD

    run_engines.Harness.boxed_args = local
    run_engines.docker_rm = lambda *names: None
    run_engines.command = lambda engine, query, result, *rest: (
        f"{sys.executable} {HERE / 'fake_engine.py'} client {query} {truth} {DIRECT} {GRAPHS} > {result}")
    run_engines.SERVERS["calib-server"] = f"http://127.0.0.1:{SERVER}/"


def setup(work, names):
    (work / "queries").mkdir(parents=True)
    (work / "reference").mkdir()
    for n in names:
        (work / "queries" / f"{n}-pure.rq").write_text(f"#scenario {n}\nSELECT ?x WHERE {{ ?x ?p ?o }}\n")
        (work / "reference" / f"{n}-pure.flat.json").write_bytes(fake_engine.answers_json())


def proxy_log(log):
    """The lines of the proxy log: completion, arrival (completion - duration), path, status, response bytes."""
    lines = []
    for line in open(log, errors="replace"):
        p = line.rstrip("\n").split("\t")
        if len(p) < 6:
            continue
        end = datetime.fromisoformat(p[0]).replace(tzinfo=timezone.utc).timestamp()
        lines.append(dict(end=end, arrival=end - float(p[5]) / 1000, path=p[2], status=int(p[3]), bytes=int(p[4])))
    return [x for x in lines if "cmd=clear-cache" not in x["path"]]


def compare(work, mode, rep, records, lines, tol):
    runs = list(csv.DictReader(open(work / "runs" / "runs.csv")))
    results = {r["query"]: r for r in csv.DictReader(open(work / "results.csv"))}
    times = {r["query"]: r for r in csv.DictReader(open(work / "exec-times.csv"))}
    rows = []
    for i, r in enumerate(runs):
        name, s, t = r["query"], float(r["start"]), float(r["end"])
        sc, res, tim = fake_engine.SCENARIOS[name], results[name], times[name]
        row = dict(mode=mode, rep=rep, scenario=name, outcome=res["outcome"], requests=res["requests"], mb=res["mb"],
                   exec=tim["exec"], true_exec="", error_ms="", first_ms="", answered_ms="", failed=[], notes=[])
        rows.append(row)

        def check(label, ok, detail):
            (row["notes"] if ok else row["failed"]).append(f"{label}: {detail}")

        found = [x for x in records if x["mode"] == mode and x["scenario"] == name and s <= x["started"] <= t]
        if len(found) != 1:
            check("truth", False, f"{len(found)} records of the fake engine in the run")
            continue
        x = found[0]
        done = [q for q in x["requests"] if q["done"] is not None]
        left = [q for q in x["requests"] if q["done"] is None]
        check("outcome", res["outcome"] == sc["outcome"], f"{res['outcome']}, expected {sc['outcome']}")
        check("requests", int(res["requests"]) == len(done),
              f"{res['requests']} counted, {len(done)} answered to the engine")
        received = sum(q["bytes"] for q in done)
        check("data received", abs(float(res["mb"]) * 1e6 - received) <= 50,  # mb is rounded to 100 B
              f"{res['mb']} MB measured, {received:,} B received by the engine")
        window = [y for y in lines if s <= y["end"] <= t + 1]
        check("each request", Counter((y["status"], y["bytes"]) for y in window)
              == Counter((q["status"], q["bytes"]) for q in done), "status and bytes of every logged request")
        check("non-200", int(res["non200"]) == sum(q["status"] != 200 for q in done), f"{res['non200']}")
        if sc["outcome"] == "correct" and done:
            true = x["written"] - x["first_send"]
            row["true_exec"] = f"{true:.4f}"
            if not tim["exec"]:
                check("execution time", False, "none measured")
                continue
            err = (float(tim["exec"]) - true) * 1000
            row["error_ms"] = f"{err:+.1f}"
            row["first_ms"] = f"{(s + float(tim['first']) - x['first_send']) * 1000:+.1f}"
            row["answered_ms"] = f"{(s + float(tim['answered']) - x['written']) * 1000:+.1f}"
            check("execution time", abs(err) <= tol, f"{tim['exec']} s measured, {true:.4f} s true, {err:+.1f} ms")
            check("start-up excluded", float(tim["first"]) >= sc["startup"],
                  f"first request {tim['first']} s after the start, {sc['startup']} s of start-up")
            if mode == "client":
                after = (t - s) - float(tim["answered"])
                check("exit excluded", after >= sc["exit"], f"{after:.3f} s from the answers to the end, "
                      f"{sc['exit']} s of exit")
        elif sc["outcome"] == "correct":
            check("no requests, no time", tim["exec"] == "" and int(res["requests"]) == 0,
                  f"exec '{tim['exec']}', {res['requests']} requests")
        if left:
            late = [y for y in lines if s <= y["arrival"] <= t and y["end"] > t + 1]
            nxt = float(runs[i + 1]["start"]) if i + 1 < len(runs) else None
            ok = len(late) == len(left) and (nxt is None or all(nxt >= y["end"] for y in late))
            detail = f"{len(left)} left in flight by the engine, {len(late)} completed after the window"
            if late:
                detail += f", {late[0]['end'] - t:.2f} s after the end of the run (not counted)"
                if nxt is not None:
                    detail += f"; next run started {nxt - late[0]['end']:.2f} s after it completed"
            check("request left in flight", ok, detail)
    return rows


def median_check(works, out):
    """The median run of summarize.combine against the median of the execution times, for the cases that are
    correct in every repetition and have requests (summarize.load refuses a correct run without execution time)."""
    rows, refused = [], []
    for mode, dirs in works.items():
        try:
            summarize.load(dirs[0])
        except SystemExit as e:
            refused.append(f"{mode}: {e}")
        copies = []
        for k, w in enumerate(dirs, 1):
            c = out / "median" / mode / f"r{k}"
            c.mkdir(parents=True)
            keep = lambda r: r["query"] != "cal_none"  # noqa: E731
            for f in ("results.csv", "exec-times.csv"):
                src = list(csv.DictReader(open(w / f)))
                with open(c / f, "w", newline="") as fh:
                    wr = csv.DictWriter(fh, fieldnames=list(src[0]))
                    wr.writeheader()
                    wr.writerows(r for r in src if keep(r))
            copies.append(c)
        execs = {}
        for c in copies:
            res = {r["query"]: r["outcome"] for r in csv.DictReader(open(c / "results.csv"))}
            for r in csv.DictReader(open(c / "exec-times.csv")):
                execs.setdefault(r["query"], []).append(float(r["exec"]) if res[r["query"]] == "correct" else None)
        for case in summarize.combine([summarize.load(c) for c in copies]):
            vals = execs[case["query"]]
            if None in vals:
                continue
            expected = sorted(vals)[len(vals) // 2]
            rows.append((mode, case["query"], vals, case["time"], expected, abs(case["time"] - expected) < 1e-9))
    return rows, refused


def git_head():
    try:
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                               text=True).stdout.strip()
        return head + (" with uncommitted changes" if dirty else "")
    except OSError:
        return "unknown"


def report(out, rows, medians, refused, counts, tol, started):
    failed = [(r, f) for r in rows for f in r["failed"]]
    med_bad = [m for m in medians if not m[5]]
    count_bad = [c for c in counts if c[1] != 0]
    ok = not failed and not med_bad and not count_bad
    lines = ["# Calibration of the SERVAL measures", "",
             f"Run on {started} UTC on {platform.node()} ({platform.platform()}, Python {platform.python_version()}), "
             f"serval-benchmark {git_head()}; tolerance on the execution time: {tol:g} ms. "
             f"Generated by `calibration/calibrate.py` (see `calibration/README.md`).", "",
             f"**{'All checks pass' if ok else 'Some checks FAIL'}**: {len(rows)} runs, "
             f"{sum(len(r['notes']) + len(r['failed']) for r in rows)} checks, {len(failed)} failed; "
             f"median run: {len(medians) - len(med_bad)} of {len(medians)} cases; "
             f"request counts of exec_times.py equal to results.csv in {len(counts) - len(count_bad)} of "
             f"{len(counts)} working directories.", ""]
    for mode in ("client", "server"):
        errs = [float(r["error_ms"]) for r in rows if r["mode"] == mode and r["error_ms"]]
        fe = [float(r["first_ms"]) for r in rows if r["mode"] == mode and r["first_ms"]]
        ae = [float(r["answered_ms"]) for r in rows if r["mode"] == mode and r["answered_ms"]]
        if errs:
            lines.append(f"- {mode} engine: execution time minus true time {min(errs):+.1f} to {max(errs):+.1f} ms "
                         f"(median {statistics.median(errs):+.1f}) over {len(errs)} timed runs; first request as "
                         f"measured minus as sent {min(fe):+.1f} to {max(fe):+.1f} ms; answers written as measured "
                         f"minus as written {min(ae):+.1f} to {max(ae):+.1f} ms.")
    for r in refused:
        lines.append(f"- `summarize.py` refuses a correct run without requests (cal_none), which has no execution "
                     f"time: {r}")
    lines += ["", "## Scenarios", "", "| Scenario | What it tests | Expected outcome |", "|---|---|---|"]
    lines += [f"| {n} | {s['what']} | {s['outcome']}{'' if s.get('server', True) else ' (client only)'} |"
              for n, s in fake_engine.SCENARIOS.items()]
    lines += ["", "## Runs", "",
              "Times in seconds; errors in milliseconds (measured minus true): of the execution time, of the first "
              "request (proxy arrival minus the instant the engine sent it), and of the answers (file modification "
              "time minus the instant the engine wrote them).", "",
              "| Engine | Rep | Scenario | Outcome | Requests | MB | exec | true | error | first | answers | Checks |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        status = "ok" if not r["failed"] else "**FAIL**: " + "; ".join(r["failed"])
        lines.append(f"| {r['mode']} | {r['rep']} | {r['scenario']} | {r['outcome']} | {r['requests']} | {r['mb']} | "
                     f"{r['exec']} | {r['true_exec']} | {r['error_ms']} | {r['first_ms']} | {r['answered_ms']} | "
                     f"{status} |")
    lines += ["", "## Details of the checks", ""]
    for r in rows:
        lines.append(f"- {r['mode']} r{r['rep']} {r['scenario']}: " + "; ".join(
            [f"FAIL {f}" for f in r["failed"]] + r["notes"]))
    lines += ["", "## Median run of the repetitions", "", "| Engine | Scenario | exec of the repetitions | chosen | "
              "median | ok |", "|---|---|---|---|---|---|"]
    lines += [f"| {m[0]} | {m[1]} | {', '.join(f'{v:.3f}' for v in m[2])} | {m[3]:.3f} | {m[4]:.3f} | "
              f"{'ok' if m[5] else '**FAIL**'} |" for m in medians]
    lines += ["", "## Request counts (exec_times.py against results.csv)", ""]
    lines += [f"- {c[0]}: exit {c[1]}; {c[2].strip()}" for c in counts]
    (out / "REPORT.md").write_text("\n".join(lines) + "\n")
    with open(out / "calibration.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["engine", "rep", "scenario", "outcome", "requests", "mb", "exec", "true_exec", "error_ms",
                    "first_ms", "answered_ms", "failed"])
        for r in rows:
            w.writerow([r["mode"], r["rep"], r["scenario"], r["outcome"], r["requests"], r["mb"], r["exec"],
                        r["true_exec"], r["error_ms"], r["first_ms"], r["answered_ms"], " | ".join(r["failed"])])
    print("\n".join(lines[:4 + 2 + len(refused) + 2]))
    for r, f in failed:
        print(f"FAIL {r['mode']} r{r['rep']} {r['scenario']}: {f}")
    return ok


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reps", type=int, default=3)
    p.add_argument("--tolerance-ms", type=float, default=10.0)
    a = p.parse_args()
    for port in (STUB, PROXY, SERVER):
        if busy(port):
            sys.exit(f"port {port} is in use")
    started = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    out = path("output") / "calibration" / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    logs = out / "logs"
    logs.mkdir(parents=True)
    truth, log = out / "truth.jsonl", logs / "proxy.log"
    truth.touch()
    procs = []

    def start(args, name):
        fh = open(logs / f"{name}.txt", "w")
        procs.append(subprocess.Popen([str(x) for x in args], stdout=fh, stderr=fh, stdin=subprocess.DEVNULL,
                                      start_new_session=True))

    try:
        start([sys.executable, HERE / "stub_endpoint.py", STUB], "stub")
        start([sys.executable, ROOT / "endpoint" / "serval_proxy.py", "--port", PROXY, "--upstream",
               f"http://127.0.0.1:{STUB}", "--log", log, "--trace", logs / "trace.jsonl", "--max-concurrent", 4,
               "--graphs", GRAPHS, "--backend-token", "calibration"], "proxy")
        start([sys.executable, HERE / "fake_engine.py", "server", SERVER, truth, DIRECT, GRAPHS], "server")
        deadline = time.time() + 20
        while not (busy(STUB) and busy(SERVER) and http_get(f"{DIRECT}?cmd=serval-status", 2)):
            if time.time() > deadline:
                sys.exit(f"the stub, the proxy or the fake server did not start ({logs})")
            time.sleep(0.2)
        patch_harness(truth)
        works, counts = {}, []
        for mode in ("client", "server"):
            names = [n for n, s in fake_engine.SCENARIOS.items() if mode == "client" or s.get("server", True)]
            for rep in range(1, a.reps + 1):
                work = out / mode / f"r{rep}"
                setup(work, names)
                h = run_engines.Harness(work, FED, base=BASE)
                h.timeout, h.idle_max = T, 30
                h.run([ENGINE[mode]])
                os.chdir(ROOT)
                subprocess.run([sys.executable, "-c", EVALUATE % (str(ROOT / "scripts"), str(log))], check=True,
                               stdout=subprocess.DEVNULL, env=dict(os.environ, WORK=str(work), FED=FED, T=str(T),
                                                                   ENGINES=ENGINE[mode],
                                                                   DATA_DESCRIPTION="calibration stub endpoint"))
                xt = subprocess.run([sys.executable, str(ROOT / "scripts" / "exec_times.py"), str(logs), str(work)],
                                    capture_output=True, text=True)
                counts.append((f"{mode}/r{rep}", xt.returncode, xt.stderr.splitlines()[-1] if xt.stderr else ""))
                works.setdefault(mode, []).append(work)
    finally:
        for proc in procs:
            proc.terminate()
    records = [json.loads(x) for x in open(truth)]
    lines = proxy_log(log)
    rows = [row for mode, dirs in works.items() for rep, w in enumerate(dirs, 1)
            for row in compare(w, mode, rep, records, lines, a.tolerance_ms)]
    medians, refused = median_check(works, out)
    ok = report(out, rows, medians, refused, counts, a.tolerance_ms, started)
    print(f"report: {out / 'REPORT.md'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
