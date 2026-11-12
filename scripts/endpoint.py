#!/usr/bin/env python3
"""The SERVAL endpoint of a federation: QLever (git a96c6ce) on the index of scripts/index.py, with the result cache
disabled (disable-caching=true; a cache of size 0 still stores empty results), a query timeout of 600 s, 6 GB of memory
and as many simultaneous queries as the proxy's cap; and the SERVAL proxy (endpoint/serval_proxy.py) in front of it,
which exposes one endpoint per member (<proxy>/?default-graph-uri=<graph>, and <proxy>/<name>/sparql), sends at most
`cap` requests to QLever at once, and logs every request: OUTPUT/<federation>/endpoint/proxy.log (one line per request)
and trace.jsonl (every request with its full query text), appended to across restarts. Both run on the endpoint's cores.
Settings and ports: config/config.yaml.

Usage: python3 scripts/endpoint.py start|stop|restart|status|check fedshop200|largerdfbench
  start    starts QLever and the proxy, reads the index once (warm page cache), and checks that a member endpoint
           answers without added delay or refused calls (endpoint/check_endpoint.py)
  restart  the same without reading the index and without the check (the harness restarts an endpoint that stays
           busy after an engine gave up)
  check    exit code 0 iff the endpoint of the federation is up (used by the Snakefile before the reference answers,
           the runs and the evaluation)
"""
import argparse
import json
import subprocess
import sys
import time

from common import CONFIG, QLEVER_IMAGE, ROOT, docker_rm, federation, http_get, path, run, step, user, wait_http

TOKEN = "serval"  # access token of QLever's restricted commands: the proxy reads ?cmd=dump-active-queries with it


def stop(fed):
    port = federation(fed)["proxy_port"]
    subprocess.run(["pkill", "-f", f"serval_proxy.py --port {port} "])
    docker_rm(f"serval-qlever-{fed}")


def start(fed, check):
    f = federation(fed)
    qport, pport, cap, cpus = f["qlever_port"], f["proxy_port"], CONFIG["endpoint"]["cap"], CONFIG["endpoint"]["cpus"]
    index = path("data") / "qlever" / fed
    if not (index / f"{fed}.meta-data.json").exists():
        sys.exit(f"no index in {index}: run 'python3 scripts/index.py {fed}' first")
    stop(fed)
    name = f"serval-qlever-{fed}"
    run(["docker", "run", "-d", "--name", name, "-u", user(), "-p", f"127.0.0.1:{qport}:{qport}", "-v", f"{index}:/data",
         "-w", "/data", "--cpuset-cpus", cpus, "--entrypoint", "/qlever/qlever-server", QLEVER_IMAGE, "-i", fed,
         "-p", str(qport), "-m", "6 GB", "-c", "0 B", "-s", "600s", "-j", str(cap), "-a", TOKEN,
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
    out = path("output") / fed / "endpoint"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "proxy.stderr", "a") as err:
        subprocess.Popen(["taskset", "-c", cpus, sys.executable, str(ROOT / "endpoint" / "serval_proxy.py"),
                          "--port", str(pport), "--upstream", f"http://{upstream}:{qport}", "--log", str(out / "proxy.log"),
                          "--trace", str(out / "trace.jsonl"), "--max-concurrent", str(cap),
                          "--graphs", str(ROOT / "endpoint" / f"graphs-{fed}.txt"), "--backend-token", TOKEN],
                         stdout=err, stderr=err, stdin=subprocess.DEVNULL, start_new_session=True)
    if not wait_http(f"http://localhost:{pport}/?cmd=serval-status", 60):
        sys.exit(f"the proxy does not answer on port {pport} ({out}/proxy.stderr)")
    step(f"proxy on port {pport} (cap {cap}), log {out}/proxy.log, trace {out}/trace.jsonl")
    if check:
        t = time.time()
        for file in sorted(index.glob(f"{fed}.index.*")) + sorted(index.glob(f"{fed}.vocabulary.*")):
            with open(file, "rb") as f_:
                while f_.read(1 << 24):
                    pass
        step(f"index read in {time.time() - t:.0f} s")
        run([sys.executable, str(ROOT / "endpoint" / "check_endpoint.py"), str(pport), f["check_graph"]])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["start", "stop", "restart", "status", "check"])
    p.add_argument("federation")
    a = p.parse_args()
    if a.command == "stop":
        stop(a.federation)
        step(f"stopped the endpoint of {a.federation}")
    elif a.command == "check":
        if http_get(f"http://localhost:{federation(a.federation)['proxy_port']}/?cmd=serval-status") is None:
            sys.exit(f"the endpoint of {a.federation} is not running: python3 scripts/endpoint.py start {a.federation}")
    elif a.command == "status":
        print(http_get(f"http://localhost:{federation(a.federation)['proxy_port']}/?cmd=serval-status") or "not running")
    else:
        start(a.federation, a.command == "start")


if __name__ == "__main__":
    main()
