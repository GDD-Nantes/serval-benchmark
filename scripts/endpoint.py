#!/usr/bin/env python3
"""The SERVAL endpoint of a federation: its data backend and the SERVAL proxy (endpoint/serval_proxy.py) in front of it,
which exposes one endpoint per member (<proxy>/?default-graph-uri=<graph>, and <proxy>/<name>/sparql), sends at most
`cap` requests to the backend at once, and logs every request: OUTPUT/<federation>/endpoint/proxy.log (one line per
request) and trace.jsonl (every request with its full query text), appended to across restarts. Both run on the
endpoint's cores. Settings and ports: config/config.yaml.

Two backends hold the same data, one at a time, behind the same proxy port, so that every query of the benchmark runs
unchanged on either:
  qlever    QLever v0.6.0 (git a96c6ce for the campaign of 2026-11), the backend of the experiments, on the index of scripts/index.py, with the result
            cache disabled (disable-caching=true; a cache of size 0 still stores empty results), a query timeout of
            600 s, the memory of endpoint.memory (-m) and as many simultaneous queries as the proxy's cap
  virtuoso  Virtuoso 7.2.17 on the database of scripts/index.py build FED --backend virtuoso, with the settings of
            endpoint/virtuoso.ini (the same limits; scripts/virtuoso.py); the proxy answers ?cmd=clear-cache itself

Usage: python3 scripts/endpoint.py start|stop|restart|status|check fedshop200|largerdfbench [--backend qlever|virtuoso]
  start    stops whichever backend of the federation runs, starts the chosen one (endpoint.backend of
           config/config.yaml by default) and the proxy, reads the index or database once (warm page cache), and
           checks that a member endpoint answers without added delay or refused calls (endpoint/check_endpoint.py)
  restart  the same without reading the data and without the check, with the backend that runs (the harness restarts
           an endpoint that stays busy after an engine gave up)
  status   the proxy's counters and the backend that runs
  check    exit code 0 iff the endpoint of the federation is up (used by the Snakefile before the reference answers,
           the runs and the evaluation)
"""
import argparse
import json
import subprocess
import sys
import time

from common import CONFIG, QLEVER_IMAGE, ROOT, docker_rm, federation, http_get, path, run, step, user, wait_http
import virtuoso  # noqa: E402

TOKEN = "serval"  # access token of QLever's restricted commands: the proxy reads ?cmd=dump-active-queries with it
BACKENDS = ("qlever", "virtuoso")


def running_backend(fed):
    """The backend of the federation that runs: qlever, virtuoso, or None."""
    if virtuoso.running(f"serval-qlever-{fed}"):
        return "qlever"
    if virtuoso.running(virtuoso.name(fed)):
        return "virtuoso"
    return None


def backend_url(fed):
    """The SPARQL endpoint of the backend that runs (all graphs), for queries that bypass the proxy."""
    if running_backend(fed) == "virtuoso":
        return f"http://localhost:{virtuoso.ports(fed)[0]}/sparql"
    return f"http://localhost:{federation(fed)['qlever_port']}/"


def stop(fed):
    port = federation(fed)["proxy_port"]
    subprocess.run(["pkill", "-f", f"serval_proxy.py --port {port} "])
    docker_rm(f"serval-qlever-{fed}")
    virtuoso.stop(fed)


def start(fed, check, backend):
    if backend == "virtuoso":
        stop(fed)
        upstream = virtuoso.start(fed, CONFIG["endpoint"]["cpus"])
        step(f"Virtuoso on port {virtuoso.ports(fed)[0]} ({virtuoso.directory(fed)})")
        proxy(fed, upstream, ["--ignore-clear-cache"])
        if check:
            warm([virtuoso.directory(fed) / "virtuoso.db"])
            run([sys.executable, str(ROOT / "endpoint" / "check_endpoint.py"), str(federation(fed)["proxy_port"]),
                 federation(fed)["check_graph"]])
        return
    f = federation(fed)
    qport, cap, cpus = f["qlever_port"], CONFIG["endpoint"]["cap"], CONFIG["endpoint"]["cpus"]
    index = path("data") / "qlever" / fed
    if not (index / f"{fed}.meta-data.json").exists():
        sys.exit(f"no index in {index}: run 'python3 scripts/index.py build {fed}' first")
    stop(fed)
    name = f"serval-qlever-{fed}"
    run(["docker", "run", "-d", "--name", name, "-u", user(), "-p", f"127.0.0.1:{qport}:{qport}", "-v", f"{index}:/data",
         "-w", "/data", "--cpuset-cpus", cpus, "--entrypoint", "/qlever/qlever-server", QLEVER_IMAGE, "-i", fed,
         "-p", str(qport), "-m", CONFIG["endpoint"]["memory"], "-c", "0 B", "-s", "600s", "-j", str(cap), "-a", TOKEN,
         "--set-runtime-parameter", "disable-caching=true"], stdout=subprocess.DEVNULL)
    if not wait_http(f"http://127.0.0.1:{qport}/?cmd=stats"):
        sys.exit(f"QLever does not answer on port {qport} (docker logs {name})")
    settings = json.loads(http_get(f"http://127.0.0.1:{qport}/?cmd=get-settings") or "{}")
    step(f"QLever on port {qport}, disable-caching {settings.get('disable-caching')}")
    # The proxy reaches QLever at the container's address, not through Docker's userland proxy, which would leave a
    # port in TIME_WAIT per request (endpoint/serval_proxy.py)
    upstream = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
                               name], capture_output=True, text=True).stdout.strip()
    if not upstream or http_get(f"http://{upstream}:{qport}/?cmd=stats") is None:
        upstream = "localhost"
    proxy(fed, f"http://{upstream}:{qport}", ["--backend-token", TOKEN])
    if check:
        warm(sorted(index.glob(f"{fed}.index.*")) + sorted(index.glob(f"{fed}.vocabulary.*")))
        run([sys.executable, str(ROOT / "endpoint" / "check_endpoint.py"), str(f["proxy_port"]), f["check_graph"]])


def proxy(fed, upstream, extra):
    """The SERVAL proxy of the federation in front of the backend at upstream."""
    pport, cap, cpus = federation(fed)["proxy_port"], CONFIG["endpoint"]["cap"], CONFIG["endpoint"]["cpus"]
    out = path("output") / fed / "endpoint"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "proxy.stderr", "a") as err:
        subprocess.Popen(["taskset", "-c", cpus, sys.executable, str(ROOT / "endpoint" / "serval_proxy.py"),
                          "--port", str(pport), "--upstream", upstream, "--log", str(out / "proxy.log"),
                          "--trace", str(out / "trace.jsonl"), "--max-concurrent", str(cap),
                          "--graphs", str(ROOT / "endpoint" / f"graphs-{fed}.txt"), *extra],
                         stdout=err, stderr=err, stdin=subprocess.DEVNULL, start_new_session=True)
    if not wait_http(f"http://localhost:{pport}/?cmd=serval-status", 60):
        sys.exit(f"the proxy does not answer on port {pport} ({out}/proxy.stderr)")
    step(f"proxy on port {pport} (cap {cap}) -> {upstream}, log {out}/proxy.log, trace {out}/trace.jsonl")


def warm(files):
    """Read the data files once, so that the first runs do not pay for the disk (OS page cache)."""
    t = time.time()
    for file in files:
        with open(file, "rb") as f_:
            while f_.read(1 << 24):
                pass
    step(f"data read in {time.time() - t:.0f} s")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["start", "stop", "restart", "status", "check"])
    p.add_argument("federation")
    p.add_argument("--backend", choices=BACKENDS, help="default: endpoint.backend of config/config.yaml; restart: "
                   "the backend that runs")
    a = p.parse_args()
    federation(a.federation)
    if a.command == "stop":
        stop(a.federation)
        step(f"stopped the endpoint of {a.federation}")
    elif a.command == "check":
        if http_get(f"http://localhost:{federation(a.federation)['proxy_port']}/?cmd=serval-status") is None:
            sys.exit(f"the endpoint of {a.federation} is not running: python3 scripts/endpoint.py start {a.federation}")
    elif a.command == "status":
        print(f"backend: {running_backend(a.federation) or 'none'}; proxy: " +
              (http_get(f"http://localhost:{federation(a.federation)['proxy_port']}/?cmd=serval-status") or "not running"))
    else:
        backend = a.backend or (running_backend(a.federation) if a.command == "restart" else None) \
            or CONFIG["endpoint"]["backend"]
        start(a.federation, a.command == "start", backend)


if __name__ == "__main__":
    main()
