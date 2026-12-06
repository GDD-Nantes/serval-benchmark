"""Shared helpers of the SERVAL scripts: the configuration (config/config.yaml), the paths, the Docker images, and the
queries' forms. Python 3.8."""
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load(open(ROOT / "config" / "config.yaml"))

# QLever: the endpoint and the QLever client
# the latest releases on the freeze date 2026-12-01 (the campaign of 2026-11: QLever git a96c6ce, sha256:cdb1516d…,
# and Virtuoso 7.2.7): QLever v0.6.0 (git 6c5861a, Docker tag commit-6c5861a652), Virtuoso 7.2.17 (below)
QLEVER_IMAGE = "adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8"
# Virtuoso 7.2.17: the image 7.2.17-r25-g6eb68b6-ubuntu (2026-05-19), whose binary is the release 7.2.17.3243 of
# 2026-05-07; the floating tag 7.2.17, rebuilt on 2026-08-05, holds a 7.2.18-dev build. Its /database is a link into
# /opt/virtuoso-opensource, so the databases are mounted at /serval-db
VIRTUOSO_IMAGE = "openlink/virtuoso-opensource-7@sha256:2a9914b95f8a52927a73947c87ec2727f78f87d38e41c38c379efb121f9cbed1"

# workload (directory of queries/<federation>/) -> form, the suffix of the query files in a working directory
FORMS = {"as-written": "svc", "service-iri": "pure", "gp-aware": "jou", "result-aware": "uoj"}
# how the reports name a workload (2026-12-04): iri, constant endpoints; var-jou and var-uoj, a variable endpoint bound by
# VALUES, join over union and union over join. LargeRDFBench's queries as written are its iri queries (config/config.yaml)
WORKLOAD_LABELS = {"as-written": "iri (as written)", "service-iri": "iri", "gp-aware": "var-jou", "result-aware": "var-uoj"}

# The public name of an engine whose key (config/config.yaml, the engine column of results/) differs (2026-12-06): the
# pages, the explorer, and the commands they show use it, and the scripts that take engine names accept both.
PUBLIC_KEYS = {"fedx-modified": "fedivers-exec"}


def public_key(engine):
    """The name of an engine as the pages and the commands they show give it."""
    return PUBLIC_KEYS.get(engine, engine)


def engine_key(name):
    """The key of an engine (config/config.yaml) named by its key or its public name."""
    return {v: k for k, v in PUBLIC_KEYS.items()}.get(name, name)


def reported_forms(fed):
    """The forms that the reports show for a federation: those of its workloads in config/config.yaml. The runs of
    other forms stay in the result files (LargeRDFBench's service-iri queries in the campaign of 2026-12)."""
    return {FORMS[w] for w in federation(fed)["workloads"]}


def engine_memory():
    """Each client engine's own memory limit, engines.work_memory_gb of config/config.yaml, as each engine takes it."""
    gb = int(CONFIG["engines"]["work_memory_gb"])
    return {"java": f"-Xmx{gb}g", "node": f"--max-old-space-size={gb * 1024}", "qlever": f"{gb} GB", "gb": gb}


def path(key):
    """A directory of the configuration (data, output), absolute, created if needed."""
    p = ROOT / CONFIG[key]
    p.mkdir(parents=True, exist_ok=True)
    return p


def federation(fed):
    try:
        return CONFIG["federations"][fed]
    except KeyError:
        sys.exit(f"unknown federation: {fed} (config/config.yaml: {', '.join(CONFIG['federations'])})")


def base_url(fed):
    """The SERVAL proxy of a federation, the base of its member endpoints."""
    return f"http://localhost:{federation(fed)['proxy_port']}/"


def step(message):
    print(f"== {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {message}", flush=True)


def run(args, **kwargs):
    """subprocess.run with the command echoed on failure; check=True by default."""
    kwargs.setdefault("check", True)
    try:
        return subprocess.run(args, **kwargs)
    except subprocess.CalledProcessError as e:
        sys.exit(f"failed (exit {e.returncode}): {' '.join(map(str, args))}")


def docker_rm(*names):
    subprocess.run(["docker", "rm", "-f", *names], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def http_get(url, timeout=10):
    """The body of a GET request, or None; no HTTP proxy (the endpoint is local)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as response:
            return response.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - not up (yet)
        return None


def wait_http(url, seconds=180):
    """Wait until a GET of url succeeds; True if it did."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        if http_get(url, timeout=5) is not None:
            return True
        time.sleep(2)
    return False


def user():
    import os
    return f"{os.getuid()}:{os.getgid()}"
