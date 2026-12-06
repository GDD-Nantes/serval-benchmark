#!/usr/bin/env python3
"""Run engines, as they are, on every query of a working directory (scripts/workdir.py): one run per engine and query,
one engine at a time, each client engine in a container of the engine image, with a timeout (config/config.yaml).
Called by the Snakefile (rule run). Before every run, in this order:
  1. wait until the endpoint is idle: no request in progress or queued at the proxy, and no query executed by the
     backend (?cmd=serval-status; for Virtuoso, its running threads, scripts/virtuoso.py), so that no request of an earlier run is executed or counted during this one; if it is still
     busy after endpoint.idle_max seconds (requests left behind by an engine that gave up), restart it once
     (scripts/endpoint.py restart) and wait again;
  2. clear the cache of the endpoint (?cmd=clear-cache), and that of the QLever client, whose cache is disabled anyway;
  3. delete HeFQUIN's persistent cache (cache/ in the working directory).
After a timeout of a SPARQL server used as an engine (QLever, Virtuoso), which keeps executing the query, restart both
(engines/clients.py). The proxy does not send a request whose engine has gone while the request waited for a slot.

Writes runs/<query>-<form>-<engine>.{json,err} and appends to runs/runs.csv (query, form, engine, exit code, start and
end in UTC epoch seconds, matched with the proxy log); runs already in runs.csv are skipped (resume). Exit codes: those of
the engine; 124 when the timeout stopped it, 137 when it had to be killed. Comunica runs the copy of each query in
queries-paths/ (members addressed by path): its HTTP client drops the query string of endpoint IRIs.

Usage: python3 scripts/run_engines.py WORKDIR FEDERATION ENGINE...
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from common import CONFIG, ROOT, base_url, docker_rm, engine_memory, http_get, step
import virtuoso  # noqa: E402

# the engines inside the image (engines/Dockerfile)
J6, R, RUNNERS = "/opt/serval/jena/lib", "/opt/serval/rdf4j/lib", "/opt/serval/runners/build"
H = "/opt/serval/hefquin/HeFQUIN-0.0.14/bin/hefquin"
# HeFQUIN-serval, HeFQUIN 0.0.15 (engines/hefquin-serval): HEFQUIN_HOME set, since the image sets it to 0.0.14, and
# bin/hefquin takes the jar of HEFQUIN_HOME when it is set
HS = "/opt/serval/hefquin-serval/HeFQUIN-0.0.15"
CDEV = "/opt/serval/comunica-dev/engines/query-sparql/bin/query.js"  # the development version of the campaign of 2026-11
CREL = "/opt/serval/comunica/engines/query-sparql/bin/query.js"  # the release (engines/Dockerfile)
FEDX_MOD = "/opt/serval/fedx-custom/custom-fedx.jar"
SERVERS = {"qlever": "http://127.0.0.1:7051/", "virtuoso": "http://127.0.0.1:7031/sparql"}


def command(engine, query, result, timeout, members, fdesc):
    """The shell command that runs a client engine in its container."""
    if engine == "jena":
        return f"java -cp '{J6}/*' arq.query --results=json --query {query} > {result}"
    if engine == "rdf4j":
        return f"java -cp '{R}/*:{RUNNERS}' Rdf4jRun rdf4j {query} {result} {members}"
    if engine == "fedx":  # FedX's own query timeout (30 s by default) raised to the timeout of the run
        return f"java -Dtimeout={timeout} -cp '{R}/*:{RUNNERS}' Rdf4jRun fedx {query} {result} {members}"
    if engine == "hefquin":
        return f"{H} --query {query} --federationDescription {fdesc} --results=JSON > {result}"
    if engine == "hefquin-serval":
        return f"HEFQUIN_HOME={HS} {HS}/bin/hefquin --query {query} --federationDescription {fdesc} --results=JSON > {result}"
    if engine in ("comunica", "comunica-dev"):
        js = CREL if engine == "comunica" else CDEV
        return f"node {js} -f {query} --serviceAllowVariableTargets -t application/sparql-results+json > {result}"
    if engine == "fedx-modified":
        fm = " ".join(f"--fm={m}" for m in Path(members).read_text().split())
        return (f"java -jar {FEDX_MOD} --json --timeout {timeout * 1000} --block-size 30 --union-workers 1000 "
                f"--join-workers 1000 --lj-workers 1000 -o {result} -f {query} {fm}")
    sys.exit(f"unknown engine: {engine}")


class Harness:
    def __init__(self, work, fed, base=None):
        # base: the proxy of the members, that of the federation by default (scripts/rerun.py gives its own)
        self.work, self.fed, self.base = work, fed, base or base_url(fed)
        # a Virtuoso backend: the proxy cannot see the queries it still executes (QLever reports them to the proxy)
        self.virtuoso = virtuoso.running(virtuoso.name(fed))
        self.timeout = int(CONFIG["timeout"])
        self.idle_max = float(CONFIG["endpoint"]["idle_max"])
        e = CONFIG["engines"]
        self.image, self.cpus, self.memory = e["image"], e["cpus"], e["memory"]
        self.java, self.node = engine_memory()["java"], engine_memory()["node"]
        self.runs = work / "runs"
        self.runs.mkdir(exist_ok=True)
        # member list (FedX) and federation description (HeFQUIN)
        graphs = (ROOT / "endpoint" / f"graphs-{fed}.txt").read_text().split()
        (self.runs / "members.txt").write_text("".join(f"{self.base}?default-graph-uri={g}\n" for g in graphs))
        fdesc = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "make_federation.py"), self.base,
                                str(self.runs / "members.txt")], capture_output=True, text=True, check=True).stdout
        (self.runs / "federation.ttl").write_text(fdesc)
        self.csv = self.runs / "runs.csv"
        if not self.csv.exists():
            self.csv.write_text("query,form,engine,exit,start,end\n")
        self.done = {tuple(line.split(",")[:3]) for line in self.csv.read_text().splitlines()[1:]}

    def note(self, line):
        with open(self.runs / "idle-waits.txt", "a") as f:
            f.write(line + "\n")

    def status(self):
        text = http_get(f"{self.base}?cmd=serval-status", timeout=15)
        try:
            d = json.loads(text)
        except (TypeError, ValueError):
            return "unknown", text
        if "in_progress" not in d:
            return "unknown", text
        if self.virtuoso and d.get("backend_active") is None:
            d["backend_active"] = virtuoso.active(self.fed)
            text = json.dumps(d)
        idle = d.get("in_progress") == 0 and d.get("queued") == 0 and not d.get("backend_active")
        return ("idle" if idle else "busy"), text

    def wait_idle(self, tag):
        """Wait until no request of an earlier run is in progress, queued, or executed by the backend."""
        started, restarted = time.time(), False
        while True:
            state, text = self.status()
            if state == "idle":
                break
            if state == "unknown":
                self.note(f"{tag}: no endpoint status ({text})")
                return
            if time.time() - started > self.idle_max:
                if not restarted:
                    self.note(f"{tag}: endpoint still busy after {self.idle_max:.0f} s: {text}; endpoint restarted")
                    subprocess.run([sys.executable, str(ROOT / "scripts" / "endpoint.py"), "restart", self.fed],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    restarted, started = True, time.time()
                    continue
                self.note(f"{tag}: endpoint still busy after {self.idle_max:.0f} s: {text}")
                return
            time.sleep(0.5)
        waited = time.time() - started
        if waited > 1:
            self.note(f"{tag}: waited {waited:.1f} s for the endpoint")

    def boxed_args(self, cmd):
        """The docker command that runs a client engine's command in a container of the engine image, the timeout
        inside (scripts/rerun.py prints it)."""
        return ["docker", "run", "--rm", "--name", "serval-engine", "--network", "host", "--cpuset-cpus", self.cpus,
                "--memory", self.memory, "--memory-swap", self.memory, "-u", f"{os.getuid()}:{os.getgid()}",
                "-v", f"{self.work}:{self.work}", "-w", str(self.work), "-e", f"JAVA_TOOL_OPTIONS={self.java}", "-e", f"NODE_OPTIONS={self.node}",
                self.image, "timeout", "-k", "10", str(self.timeout), "bash", "-c", cmd]

    def boxed(self, cmd, err):
        """Run a client engine's command in a container of the engine image, the timeout inside; its exit code."""
        docker_rm("serval-engine")
        args = self.boxed_args(cmd)
        try:
            rc = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=err, timeout=self.timeout + 60).returncode
        except subprocess.TimeoutExpired:
            rc = 124
        docker_rm("serval-engine")
        return rc

    def server_args(self, engine, query, result):
        """The curl command that sends the query to a SPARQL server used as an engine. 'Expect:': curl sends Expect:
        100-continue with a body over 1 KB, which QLever does not answer, and curl would wait 1 s."""
        return ["curl", "-s", "--noproxy", "*", "-m", str(self.timeout + 5), "-o", str(result), "-w", "%{http_code}",
                "-H", "Expect:", "-H", "Accept: application/sparql-results+json", "--data-urlencode", f"query@{query}",
                SERVERS[engine]]

    def server(self, engine, query, result, err):
        """Send the query to a SPARQL server used as an engine (server_args); an HTTP status other than 200 is an
        error (exit 1), with the response on standard error."""
        args = self.server_args(engine, query, result)
        try:
            code = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout).stdout.strip()
        except subprocess.TimeoutExpired:
            return 124
        if code != "200":
            if result.exists():
                err.write(result.read_bytes())
                result.unlink()
            return 1
        return 0

    def run(self, engines):
        os.chdir(self.work)
        for qf in sorted((self.work / "queries").glob("*.rq")):
            q, f = qf.stem.rsplit("-", 1)
            for e in engines:
                if (q, f, e) in self.done:
                    continue  # resume
                tag = f"{q}-{f}-{e}"
                query = Path("queries") / qf.name
                if e in ("comunica", "comunica-dev") and (self.work / "queries-paths" / qf.name).exists():
                    query = Path("queries-paths") / qf.name
                self.wait_idle(tag)  # nothing of an earlier run may run or complete during this one
                http_get(f"{self.base}?cmd=clear-cache", timeout=30)
                if e == "qlever":
                    http_get("http://127.0.0.1:7051/?cmd=clear-cache", timeout=30)
                subprocess.run(["rm", "-rf", "cache"])  # HeFQUIN keeps answers across runs there
                result = Path("runs") / f"{tag}.json"
                with open(Path("runs") / f"{tag}.err", "wb") as err:
                    s = time.time()
                    if e in SERVERS:
                        rc = self.server(e, query, result, err)
                    else:
                        rc = self.boxed(command(e, query, result, self.timeout, "runs/members.txt",
                                                "runs/federation.ttl"), err)
                    t = time.time()
                with open(self.csv, "a") as f_:
                    f_.write(f"{q},{f},{e},{rc},{s},{t}\n")
                if e in SERVERS and rc in (124, 137):
                    # a SPARQL server keeps executing a query after its client gave up, and would overlap the next run
                    for c in ("stop", "start"):
                        subprocess.run([sys.executable, str(ROOT / "engines" / "clients.py"), c],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    print(f"{tag}: clients restarted after the timeout")
                print(f"{q} {f} {e} exit={rc} {t - s:.1f}s", flush=True)
                time.sleep(1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("workdir", type=Path)
    p.add_argument("federation")
    p.add_argument("engines", nargs="+")
    a = p.parse_args()
    step(f"{a.workdir}: engines {' '.join(a.engines)}")
    Harness(a.workdir.resolve(), a.federation).run(a.engines)
    step("done")


if __name__ == "__main__":
    main()
