#!/usr/bin/env python3
"""Replay a case of the benchmark without touching its results: one query in one formulation, run by some engines
(every engine of config/config.yaml by default) as the campaign runs it (scripts/run_engines.py: the same container,
limits and timeout; before each run, an idle endpoint and cleared caches), and printed next to the recorded runs.

Nothing is written to the output directory:
  - the runs go to a temporary directory, in memory under /dev/shm when it exists, deleted at the end (--keep keeps it);
  - they go through a second SERVAL proxy, in front of the same backend (QLever or Virtuoso, whichever runs:
    scripts/endpoint.py), on another port (the federation's proxy port + 100 by default), whose log and trace stay in
    that directory; the proxy of the campaign and its logs are not
    touched. The member endpoints of the query, of FedX's member list, and of HeFQUIN's federation description are
    those of the second proxy: only the port in their IRIs differs from the campaign.

For each engine: the outcome, judged as scripts/evaluate.py judges it when the reference answers have been computed
(OUTPUT/<federation>/truth/reference; otherwise only the number of answers, next to that of the reference); the
number of answers; the execution time (from the first request at the proxy to the last answer written, as
scripts/exec_times.py), the process time, the calls, and the data received; why a failed run failed (as
scripts/failures.py); and the recorded run, the median of the campaign's repetitions (OUTPUT, else results/, the runs
of the paper). The times of a replay are indicative: the recorded ones are those of an idle server.

Needs the endpoint of the federation (python3 scripts/endpoint.py start FEDERATION), the engine image
(engines/load.sh), and for the engines qlever and virtuoso their servers (python3 engines/clients.py start). Refuses
to run during a campaign (run_engines.py, ground_truth.py, or evaluate.py running), whose runs it would disturb.

It prints the commands it runs: the second proxy, and for each engine the docker command of its container (or, for
QLever and Virtuoso, the curl command that sends the query to their server), runnable by hand in the temporary
directory kept by --keep. With -v, also the waits and cleared caches before each run, and after the runs, the requests
each engine sent (from the trace of the second proxy: offset from the start of the run, method, member, status, bytes,
milliseconds, and the start of the query) and the end of its standard error.

Usage: python3 scripts/rerun.py FEDERATION FORM QUERY [ENGINE...] [-v] [--port P] [--keep] [--results DIR]
  FORM: svc (as written), pure (SERVICE-IRI), jou (GP-aware), uoj (result-aware)
  e.g. python3 scripts/rerun.py largerdfbench jou S6 fedx hefquin
"""
import argparse
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from common import (CONFIG, FORMS, ROOT, base_url, docker_rm, engine_key, federation, http_get, public_key, step,
                    wait_http)
import evaluate as ev  # noqa: E402 - its functions only
import exec_times as xt  # noqa: E402
import explore as xp  # noqa: E402
import failures as fl  # noqa: E402
import run_engines as rx  # noqa: E402
import virtuoso  # noqa: E402
from endpoint import TOKEN, backend_url, running_backend  # noqa: E402
from summarize import combine, load  # noqa: E402
from workdir import MEMBER, member_routes  # noqa: E402

# a Python process running one of the campaign's scripts (not a shell whose command line merely names one)
CAMPAIGN = re.compile(r"^\S*python[\d.]*(\s+-\S+)*\s+\S*\b(run_engines|ground_truth|evaluate)\.py(\s|$)")
PROLOGUE = re.compile(r"^(?:(?:PREFIX\s+[\w.-]*:|BASE)\s*<[^>]*>\s*)+", re.I)
UP = {"qlever": "http://127.0.0.1:7051/?cmd=stats", "virtuoso": "http://127.0.0.1:7031/sparql"}


def campaign_running():
    """The command lines of the campaign's scripts that are running."""
    ps = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
    return [line.strip() for line in ps.splitlines() if CAMPAIGN.search(line)]


def port_free(port):
    """No server listens on the port. With SO_REUSEADDR, as the proxy (http.server): the connections of a replay that
    has just ended stay in TIME_WAIT for a minute, and would otherwise make the port look taken."""
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def container(name):
    """The status of a running Docker container (e.g. "Up 3 days"), or None."""
    out = subprocess.run(["docker", "ps", "--filter", f"name=^{name}$", "--format", "{{.Status}}"],
                         capture_output=True, text=True).stdout.strip()
    return out or None


def checks(fed, engines, port):
    """Print every check, each with its address and container; True when the replay can run. The campaign's proxy is
    not used by the replay: it is only reported (a run waits until it is idle)."""
    f = federation(fed)
    results = []  # (ok, needed, text)
    running = campaign_running()
    results.append((not running, True, "no campaign running (run_engines.py, ground_truth.py, evaluate.py)" if not running
                    else "a campaign is running; replay after it: " + "; ".join(r[:100] for r in running)))
    backend = running_backend(fed)
    if backend == "virtuoso":
        url, name = backend_url(fed), virtuoso.name(fed)
        up = http_get(url + "?query=ASK%7B%7D") is not None
        results.append((up, True, f"federation {fed}: Virtuoso backend at {url} (container {name}: "
                        f"{container(name) or 'not found'})" + ("; the recorded runs shown are those of the QLever backend" if up
                                                       else ": not answering")))
    elif backend == "qlever":
        url = f"http://localhost:{f['qlever_port']}/"
        stats = http_get(url + "?cmd=stats")
        try:
            version = json.loads(stats or "")["git-hash-server"]
        except (ValueError, KeyError, TypeError):
            version = None
        name = f"serval-qlever-{fed}"
        results.append((stats is not None, True, f"federation {fed}: QLever backend at {url}"
                        + (f" (QLever {version}; container {name}: {container(name) or 'not found'})" if stats is not None
                           else ": not answering")))
    else:
        results.append((False, True, f"federation {fed}: no backend running (python3 scripts/endpoint.py start {fed} "
                        "[--backend qlever|virtuoso])"))
    camp = base_url(fed)
    st = state(camp)
    results.append((st != "unknown", False, f"proxy of the campaign at {camp}: "
                    + {"idle": "running, idle", "busy": "running, busy (each run waits until it is idle)",
                       "unknown": "not running (not used by the replay)"}[st]))
    free = port_free(port)
    results.append((free, True, f"second proxy: port {port} free" if free
                    else f"second proxy: a server listens on port {port} (another replay running?); choose another port with --port"))
    for e in [e for e in UP if e in engines]:
        up = http_get(UP[e]) is not None
        name = f"serval-{e}-client"
        results.append((up, True, f"{e} client at {UP[e].split('?')[0]}"
                        + (f" (container {name}: {container(name) or 'not found'})" if up
                           else ": not running (python3 engines/clients.py start)")))
    if any(e not in rx.SERVERS for e in engines):
        image = CONFIG["engines"]["image"]
        found = subprocess.run(["docker", "image", "inspect", image], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL).returncode == 0
        results.append((found, True, f"engine image {image}" + ("" if found else ": not found (engines/load.sh)")))
    print("checks:")
    for ok, needed, text in results:
        print(f"  {'ok  ' if ok else 'FAIL' if needed else '--  '}  {text}")
    return all(ok for ok, needed, _ in results if needed)


def state(base):
    """idle, busy, or unknown (no proxy), as the harness reads ?cmd=serval-status."""
    try:
        d = json.loads(http_get(f"{base}?cmd=serval-status", timeout=15) or "")
    except ValueError:
        return "unknown"
    if "in_progress" not in d:
        return "unknown"
    return "idle" if d["in_progress"] == 0 and d.get("queued") == 0 and not d.get("backend_active") else "busy"


def wait_idle(bases, seconds, fed=None):
    """Wait until every proxy that answers is idle, and a Virtuoso backend executes no query; False after `seconds`
    (the endpoint is not restarted)."""
    started = time.time()
    check_virtuoso = fed is not None and virtuoso.running(virtuoso.name(fed))
    while time.time() - started < seconds:
        if all(state(b) != "busy" for b in bases) and not (check_virtuoso and virtuoso.active(fed)):
            return True
        time.sleep(0.5)
    return False


def start_proxy(fed, port, work):
    """The second proxy, as scripts/endpoint.py starts that of the campaign, with its log and trace in WORK."""
    f, cap = federation(fed), str(CONFIG["endpoint"]["cap"])
    if running_backend(fed) == "virtuoso":  # the backend of the campaign's proxy, at the container's address
        http = virtuoso.ports(fed)[0]
        up = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
                             virtuoso.name(fed)], capture_output=True, text=True).stdout.strip()
        if not up or http_get(f"http://{up}:{http}/sparql?query=ASK%7B%7D") is None:
            up = "localhost"
        upstream, extra = f"http://{up}:{http}/sparql", ["--ignore-clear-cache"]
    else:
        up = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
                             f"serval-qlever-{fed}"], capture_output=True, text=True).stdout.strip()
        if not up or http_get(f"http://{up}:{f['qlever_port']}/?cmd=stats") is None:
            up = "localhost"
        upstream, extra = f"http://{up}:{f['qlever_port']}/", ["--backend-token", TOKEN]
    cmd = [sys.executable, str(ROOT / "endpoint" / "serval_proxy.py"), "--port", str(port),
           "--upstream", upstream.rstrip("/"), "--log", str(work / "proxy.log"),
           "--trace", str(work / "trace.jsonl"), "--max-concurrent", cap,
           "--graphs", str(ROOT / "endpoint" / f"graphs-{fed}.txt"), *extra]
    if shutil.which("taskset"):
        cmd = ["taskset", "-c", str(CONFIG["endpoint"]["cpus"])] + cmd
    print("second proxy:\n$ " + shlex.join(cmd), flush=True)
    with open(work / "proxy.stderr", "w") as err:
        proxy = subprocess.Popen(cmd, stdout=err, stderr=err, stdin=subprocess.DEVNULL, start_new_session=True)
    if not wait_http(f"http://localhost:{port}/?cmd=serval-status", 30):
        proxy.terminate()
        sys.exit(f"the second proxy does not answer on port {port}: {(work / 'proxy.stderr').read_text()[-500:]}")
    print(f"  ok    second proxy running at http://localhost:{port}/ -> {upstream} "
          f"(state: {state(f'http://localhost:{port}/')})", flush=True)
    return proxy


def prepare(work, fed, form, q, src, live):
    """queries/ and queries-paths/ (Comunica) of WORK with the members of the second proxy, as scripts/workdir.py."""
    name = f"{q}-{form}.rq"
    text = src.read_text()
    campaign = base_url(fed)
    if campaign not in text:
        print(f"note: {src} does not address the members at {campaign}", file=sys.stderr)
    text = text.replace(campaign, live)
    graphs = (ROOT / "endpoint" / f"graphs-{fed}.txt").read_text().split()
    paths = {g: route for route, g in member_routes(graphs).items()}
    for d in ("queries", "queries-paths"):
        (work / d).mkdir()
    (work / "queries" / name).write_text(text)
    (work / "queries-paths" / name).write_text(
        MEMBER.sub(lambda m: f"<{m.group(1).rstrip('/')}{paths[m.group(2)]}>", text))
    return name


def measure(work, s, t, answers):
    """Calls, bytes, and execution time of a run from the second proxy's log, as evaluate.py and exec_times.py."""
    calls, size, first = 0, 0, None
    log = work / "proxy.log"
    for line in (log.read_text(errors="replace").splitlines() if log.exists() else []):
        p = xt.parse(line)
        if not p or "cmd=clear-cache" in p[2] or not s <= p[0] <= t + 1:
            continue
        calls += 1
        size += int(line.split("\t")[4])
        first = p[1] if first is None else min(first, p[1])
    done = answers.stat().st_mtime if answers.exists() else None
    return calls, size, (done - first if first is not None and done is not None else None)


def requests(work, s, t):
    """The requests of the run in [s, t + 1] (evaluate.py's window), from the trace of the second proxy."""
    trace = work / "trace.jsonl"
    out = []
    for line in (trace.read_text(errors="replace").splitlines() if trace.exists() else []):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if s <= r["end"] <= t + 1:
            out.append(r)
    return sorted(out, key=lambda r: r["start"])


def details(work, fed, tag, rc, s, t, first=20, last=5, width=100, lines=30):
    """-v: the requests of a run and the end of its standard error."""
    graphs = (ROOT / "endpoint" / f"graphs-{fed}.txt").read_text().split()
    names = {g: route.split("/")[1] for route, g in member_routes(graphs).items()}
    reqs = requests(work, s, t)
    print(f"\n--- {tag}: exit {rc}, {len(reqs)} requests")
    shown = reqs if len(reqs) <= first + last else reqs[:first] + [None] + reqs[-last:]
    for r in shown:
        if r is None:
            print(f"    ... {len(reqs) - first - last} more requests ...")
            continue
        query = " ".join((r.get("query") or "(no query: service description or command)").split())
        query = PROLOGUE.sub("", query)  # the start of the query, without its PREFIX and BASE declarations
        print(f"  {r['start'] - s:+8.3f} s  {r['method']:<4} {names.get(r.get('member'), r.get('member') or '-'):<14} "
              f"{r['status']}  {fmt_bytes(r['bytes']):>8}  {(r['end'] - r['start']) * 1000:7.1f} ms  "
              + (query[:width] + " ..." if len(query) > width else query))
    err = work / "runs" / f"{tag}.err"
    text = fl.ANSI.sub("", err.read_text(errors="replace")).rstrip().splitlines() if err.exists() else []
    if text:
        print(f"  standard error ({'last ' + str(lines) + ' of ' if len(text) > lines else ''}{len(text)} lines):")
        for line in text[-lines:]:
            print("    " + line)
    else:
        print("  standard error: empty")


def judge(work, fed, q, form, e, rc, seconds):
    """(outcome, answers): that of evaluate.py with the reference answers, else timeout, error, or answered."""
    ev.WORK, ev.FED, ev.TIMEOUT = work, fed, float(CONFIG["timeout"])
    if (work / "reference").exists():
        try:
            return ev.outcome(q, form, e, rc, seconds)
        except (OSError, ValueError, KeyError):
            pass
    if rc == 124 or (rc == 137 and seconds >= ev.TIMEOUT):
        return "timeout", None
    try:
        n = len(ev.rows(work / "runs" / f"{q}-{form}-{e}.json"))
    except Exception:  # noqa: BLE001 - no or unreadable answers
        return "error", None
    return ("answered" if rc == 0 else "error"), n


def recorded(results, fed, form, q):
    """{engine: the median run of the recorded repetitions}, and the runs of each repetition."""
    try:
        loaded = [load(w) for w in xp.repetitions(results, fed)]
    except (OSError, SystemExit):
        return {}, {}
    each = {}
    for rows in loaded:
        for r in rows:
            if r["query"] == q and r["form"] == form:
                each.setdefault(r["engine"], []).append(r)
    return {r["engine"]: r for r in combine(loaded) if r["query"] == q and r["form"] == form}, each


def fmt_time(x):
    return "-" if x is None else f"{x:.2f} s"


def fmt_bytes(n):
    n = float(n or 0)
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.1f} kB" if n >= 1e3 else f"{n:.0f} B"


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__.split("\n\n", 1)[1])
    p.add_argument("federation")
    p.add_argument("form", choices=sorted(set(FORMS.values())))
    p.add_argument("query")
    p.add_argument("engines", nargs="*", help="default: every engine of config/config.yaml; FeDivers-exec is fedivers-exec")
    p.add_argument("--port", type=int, help="port of the second proxy (default: the federation's proxy port + 100)")
    p.add_argument("--keep", action="store_true", help="keep the temporary directory (answers, errors, log, trace)")
    p.add_argument("-v", "--verbose", action="store_true",
                   help="also the waits before each run, the requests of each engine, and its standard error")
    p.add_argument("--results", type=Path, help="the recorded runs (default: OUTPUT if it has the federation, else results/)")
    a = p.parse_args()
    fed, form, q = a.federation, a.form, a.query
    f = federation(fed)
    engines = [engine_key(e) for e in a.engines] or list(CONFIG["engines"]["list"])
    unknown = [e for e in engines if e not in CONFIG["engines"]["list"]]
    if unknown:
        sys.exit(f"unknown engine: {', '.join(unknown)} (config/config.yaml: {', '.join(CONFIG['engines']['list'])})")
    workload = next((w for w in f["workloads"] if FORMS[w] == form), None)
    src = ROOT / "queries" / fed / (workload or "") / f"{q}.rq"
    if workload is None or not src.exists():
        sys.exit(f"no query {q} in the form {form} of {fed} (queries/{fed}/<workload>/{q}.rq)")
    output = ROOT / CONFIG["output"]
    results = a.results or (output if xp.repetitions(output, fed) else ROOT / "results")
    port = a.port or int(f["proxy_port"]) + 100

    if not checks(fed, engines, port):
        sys.exit("a check failed: nothing was run")

    shm = Path("/dev/shm")
    work = Path(tempfile.mkdtemp(prefix="serval-rerun-", dir=str(shm) if shm.is_dir() and os.access(str(shm), os.W_OK) else None))
    live = f"http://localhost:{port}/"
    proxy, here = None, os.getcwd()
    rows = []
    truth = output / fed / "truth" / "reference"
    try:
        name = prepare(work, fed, form, q, src, live)
        if truth.exists():
            os.symlink(str(truth.resolve()), str(work / "reference"))
        h = rx.Harness(work, fed, base=live)  # runs/: members.txt and federation.ttl of the second proxy
        proxy = start_proxy(fed, port, work)
        step(f"{q}-{form} of {fed}: {' '.join(map(public_key, engines))}; runs in {work}, second proxy on port {port}")
        print(f"query: {work}/queries/{name} (members at {live}); Comunica: queries-paths/{name}; "
              f"FedX: runs/members.txt; HeFQUIN: runs/federation.ttl", flush=True)
        os.chdir(str(work))
        for e in engines:
            tag = f"{q}-{form}-{e}"
            print(f"\n{tag}", flush=True)
            waited = time.time()
            if not wait_idle([live, base_url(fed)], h.idle_max, fed):
                sys.exit(f"the endpoint is still busy after {h.idle_max:.0f} s; replay later")
            http_get(f"{live}?cmd=clear-cache", timeout=30)
            if e == "qlever":
                http_get("http://127.0.0.1:7051/?cmd=clear-cache", timeout=30)
            shutil.rmtree("cache", ignore_errors=True)  # HeFQUIN keeps answers across runs there
            if a.verbose:
                print(f"  endpoint idle after {time.time() - waited:.1f} s; cache cleared ({live}?cmd=clear-cache"
                      + (", and http://127.0.0.1:7051/?cmd=clear-cache" if e == "qlever" else "")
                      + "); HeFQUIN's cache/ deleted", flush=True)
            query = Path("queries") / name
            if e in ("comunica", "comunica-dev") and (work / "queries-paths" / name).exists():
                query = Path("queries-paths") / name
            result = Path("runs") / f"{tag}.json"
            cmd = None if e in rx.SERVERS else rx.command(e, query, result, h.timeout, "runs/members.txt", "runs/federation.ttl")
            if cmd is None:  # QLever and Virtuoso: a server in its own container, which receives the query over HTTP
                print(f"  {e} runs as a server in the container serval-{e}-client (python3 engines/clients.py start; "
                      f"docker inspect serval-{e}-client), started once, not per query; the query is sent to it "
                      f"(response body to runs/{tag}.err when the status is not 200):", flush=True)
                print("$ " + shlex.join(h.server_args(e, query, result)), flush=True)
            else:
                print("$ " + shlex.join(h.boxed_args(cmd)) + f"  2> runs/{tag}.err", flush=True)
            with open(Path("runs") / f"{tag}.err", "wb") as err:
                s = time.time()
                if e in rx.SERVERS:
                    rc = h.server(e, query, result, err)
                else:
                    rc = h.boxed(cmd, err)
                t = time.time()
            with open(h.csv, "a") as f_:
                f_.write(f"{q},{form},{e},{rc},{s},{t}\n")
            if e in rx.SERVERS and rc in (124, 137):  # as the harness: the server keeps executing the query
                for c in ("stop", "start"):
                    subprocess.run([sys.executable, str(ROOT / "engines" / "clients.py"), c],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"  exit {rc}, {t - s:.1f} s", flush=True)
            rows.append((e, rc, s, t))
            time.sleep(1)
        # judged after the runs: judging a LIMIT query may send requests to the second proxy
        report = []
        for e, rc, s, t in rows:
            outcome, n = judge(work, fed, q, form, e, rc, t - s)
            calls, size, exec_ = measure(work, s, t, work / "runs" / f"{q}-{form}-{e}.json")
            exec_ = exec_ if outcome in ("correct", "answered") else None  # as the explorer: a failed run, its process time
            msg, detail = fl.why(work, q, form, e, outcome) if outcome not in ("correct", "answered") else ("", "")
            report.append((e, outcome, n, exec_, t - s, calls, size, msg, detail))
        if a.verbose:
            for e, rc, s, t in rows:
                details(work, fed, f"{q}-{form}-{e}", rc, s, t)
    finally:
        os.chdir(here)
        if proxy is not None:
            proxy.terminate()
            try:
                proxy.wait(10)
            except subprocess.TimeoutExpired:
                proxy.kill()
        if len(rows) < len(engines):
            docker_rm("serval-engine")  # interrupted during a run
        if a.keep:
            print(f"kept: {work}", file=sys.stderr)
        else:
            shutil.rmtree(str(work), ignore_errors=True)

    ref = xp.reference(results, fed).get(f"{q}-{form}")
    median, each = recorded(results, fed, form, q)
    print(f"\n{q}, {xp.FORM_LABELS[form]}, {xp.FEDERATIONS.get(fed, fed)}"
          + (f": {ref[0]} reference rows" + (f" ({ref[1]} without its LIMIT)" if ref[1] >= 0 else "") if ref else "")
          + ("" if truth.exists() else "; the reference answers are not computed here: the outcome is not judged"))
    head = ["engine", "outcome", "answers", "execution", "process", "calls", "data"]
    shown = results.resolve()
    table = [head + ["recorded in " + str(shown.relative_to(ROOT) if ROOT in shown.parents else shown)]]
    for e, outcome, n, exec_, seconds, calls, size, _, _ in report:
        m = median.get(e)
        rec = "-" if not m else (f"{m['outcome']}, {m['answers'] or '-'} answers, "
                                 f"{fmt_time(m['time'] if m['outcome'] == 'correct' else m['process'])}, "
                                 f"{int(m['requests'] or 0)} calls, {fmt_bytes(float(m['mb'] or 0) * 1e6)}"
                                 + (f" (median of {len(each[e])}: {m['outcomes']})" if len(each.get(e, [])) > 1 else ""))
        table.append([public_key(e), outcome, "-" if n is None else str(n), fmt_time(exec_), fmt_time(seconds), str(calls),
                      fmt_bytes(size), rec])
    widths = [max(len(r[i]) for r in table) for i in range(len(head))]
    for r in table:
        print("  ".join(c.ljust(w) if i in (0, 1) else c.rjust(w) for i, (c, w) in enumerate(zip(r, widths))) + "  " + r[-1])
    for e, outcome, _, _, _, _, _, msg, detail in report:
        if msg or detail:
            print(f"{public_key(e)}: {outcome}: " + "; ".join(x for x in (msg, detail) if x))
    print("\nexecution: from the first request at the proxy to the last answer written (runs with answers); process: "
          "the engine's process, start-up included; the times of a replay are indicative.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("interrupted")
