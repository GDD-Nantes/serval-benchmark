#!/usr/bin/env python3
"""QLever and Virtuoso as SPARQL engines without data: each runs in its own container, on the host network so that its
SERVICE calls reach the SERVAL endpoint on localhost, and executes the federated queries it receives over HTTP
(scripts/run_engines.py, engines qlever and virtuoso). Neither holds data of its own.
  qlever    QLever git a96c6ce (the image of the endpoint), port 7051, an index of one triple, the settings of the
            endpoint (-j 8, no result cache, -s 600s) but the memory of an engine (-m engines.work_memory_gb)
  virtuoso  Virtuoso 7.2.7, HTTP port 7031, isql 7032, an empty database (engines/virtuoso-client.ini, written at each
            start with MaxQueryMem = engines.work_memory_gb minus its buffers, 340,000 pages of 8 KB); its SPARQL user
            is granted SPARQL_LOAD_SERVICE_DATA and the rights on DB.DBA.SPARQL_SINV_2 and DB.DBA.SPARQL_SINV_IMP, which
            Virtuoso requires to execute SERVICE clauses
Both run on the cores and with the memory of the client engines (config/config.yaml: engines.cpus, engines.memory).
Some Docker clients inject an HTTP proxy into containers (HTTP_PROXY, ...); the engines would send their SERVICE calls
to it, so these variables are emptied.

Usage: python3 engines/clients.py setup|start|stop   (setup once: data in DATA/clients/)
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import (CONFIG, QLEVER_IMAGE, ROOT, VIRTUOSO_IMAGE, docker_rm, engine_memory, http_get, path, run,  # noqa: E402
                    step, user, wait_http)  # noqa: E402

NOPROXY = ["-e", "HTTP_PROXY=", "-e", "http_proxy=", "-e", "HTTPS_PROXY=", "-e", "https_proxy=",
           "-e", "NO_PROXY=localhost,127.0.0.1", "-e", "no_proxy=localhost,127.0.0.1"]
GRANTS = ['grant SPARQL_LOAD_SERVICE_DATA to "SPARQL";', 'grant select on DB.DBA.SPARQL_SINV_2 to "SPARQL";',
          'grant execute on DB.DBA.SPARQL_SINV_IMP to "SPARQL";']


def dirs():
    d = path("data") / "clients"
    return d / "qlever", d / "virtuoso"


def isql(statement):
    return subprocess.run(["docker", "exec", "-i", "serval-virtuoso-client", "/opt/virtuoso-opensource/bin/isql", "7032",
                           "dba", "dba", "VERBOSE=OFF", "BANNER=OFF", "PROMPT=OFF", "ECHO=OFF", f"exec={statement}"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def virtuoso_ini(target):
    """engines/virtuoso-client.ini with MaxQueryMem = the engine memory minus Virtuoso's buffers (pages of 8 KB)."""
    text = (ROOT / "engines" / "virtuoso-client.ini").read_text()
    buffers = int(re.search(r"^NumberOfBuffers\s*=\s*(\d+)", text, re.M).group(1)) * 8192
    query_mem = int((engine_memory()["gb"] * 2 ** 30 - buffers) // 2 ** 30)
    text, n = re.subn(r"^MaxQueryMem\s*=\s*\S+", f"MaxQueryMem = {query_mem}G", text, flags=re.M)
    assert n == 1
    target.write_text(text)
    return query_mem


def setup():
    qe, ve = dirs()
    qe.mkdir(parents=True, exist_ok=True)
    ve.mkdir(parents=True, exist_ok=True)
    (qe / "engine.nt").write_text("<http://serval.invalid/s> <http://serval.invalid/p> <http://serval.invalid/o> .\n")
    (qe / "engine.settings.json").write_text("{}")
    with open(qe / "index-build.log", "w") as log:
        run(["docker", "run", "-i", "--rm", "-u", user(), "-v", f"{qe}:/index", "-w", "/index", "--entrypoint",
             "/qlever/qlever-index", QLEVER_IMAGE, "-i", "engine", "-s", "engine.settings.json", "-F", "nt",
             "-f", "engine.nt"], stdout=log, stderr=subprocess.STDOUT)
    virtuoso_ini(ve / "virtuoso.ini")
    step(f"clients set up in {qe.parent} (Virtuoso creates its empty database at the first start)")


def start():
    qe, ve = dirs()
    stop(quiet=True)
    query_mem = virtuoso_ini(ve / "virtuoso.ini")
    e = CONFIG["engines"]
    limits = ["--cpuset-cpus", e["cpus"], "--memory", e["memory"], "--memory-swap", e["memory"]]
    run(["docker", "run", "-d", "--name", "serval-qlever-client", "--network", "host", *NOPROXY, *limits, "-u", user(),
         "-v", f"{qe}:/data", "-w", "/data", "--entrypoint", "/qlever/qlever-server", QLEVER_IMAGE, "-i", "engine",
         "-p", "7051", "-m", engine_memory()["qlever"], "-c", "0 B", "-s", "600s", "-j", "8", "--set-runtime-parameter",
         "disable-caching=true"], stdout=subprocess.DEVNULL)
    run(["docker", "run", "-d", "--name", "serval-virtuoso-client", "--network", "host", *NOPROXY, *limits, "-u", user(),
         "-v", f"{ve}:/serval-db", "-w", "/serval-db", "--entrypoint", "/opt/virtuoso-opensource/bin/virtuoso-t",
         VIRTUOSO_IMAGE, "+foreground", "+configfile", "/serval-db/virtuoso.ini"], stdout=subprocess.DEVNULL)
    wait_http("http://127.0.0.1:7051/?cmd=stats")
    for _ in range(60):
        if isql("status('');") == 0:
            break
        time.sleep(3)
    for g in GRANTS:
        isql(g)
    q = http_get("http://127.0.0.1:7051/?query=ASK%7B%7D") is not None
    v = http_get("http://127.0.0.1:7031/sparql?query=ASK%7B%7D") is not None
    step(f"QLever client {'up' if q else 'DOWN'} (port 7051, -m {engine_memory()['qlever']}), Virtuoso client "
         f"{'up' if v else 'DOWN'} (port 7031, MaxQueryMem {query_mem}G), containers of {e['memory']}")


def stop(quiet=False):
    isql("shutdown;")
    time.sleep(3)
    docker_rm("serval-qlever-client", "serval-virtuoso-client")
    if not quiet:
        step("clients stopped")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["setup", "start", "stop"])
    {"setup": setup, "start": start, "stop": stop}[p.parse_args().command]()


if __name__ == "__main__":
    main()
