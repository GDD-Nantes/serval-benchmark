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

# QLever git a96c6ce: the endpoint and the QLever client
QLEVER_IMAGE = "adfreiburg/qlever@sha256:cdb1516dae4d09ec40d07a22a6e16a8f56e582149d3ab9d2f6ebe9ca7b6bc796"
VIRTUOSO_IMAGE = "openlink/virtuoso-opensource-7:7.2.7"

# workload (directory of queries/<federation>/) -> form, the suffix of the query files in a working directory
FORMS = {"as-written": "svc", "service-iri": "pure", "gp-aware": "jou", "result-aware": "uoj"}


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
