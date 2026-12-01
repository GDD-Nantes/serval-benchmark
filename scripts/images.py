#!/usr/bin/env python3
"""Load the Docker images of the experiments:
  - the client engines (engines/README.md), the very image of the experiments, saved with docker save, from the archive
    of config/config.yaml (engines.archive);
  - QLever v0.6.0 (the endpoint and the QLever client), by digest;
  - Virtuoso 7.2.17 (the Virtuoso client and the Virtuoso backend), by digest.
The latest releases on 2026-12-01; the runs in results/ used QLever git a96c6ce and Virtuoso 7.2.7 (results/SETUP.md).

Usage: python3 scripts/images.py
"""
import subprocess
import sys

from common import CONFIG, QLEVER_IMAGE, ROOT, VIRTUOSO_IMAGE, run, step


def present(image):
    return subprocess.run(["docker", "image", "inspect", image], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def main():
    image = CONFIG["engines"]["image"]
    if not present(image):
        archive = ROOT / CONFIG["engines"]["archive"]
        if not archive.exists():
            sys.exit(f"{image}: neither the image nor the archive {archive} (engines/README.md)")
        step(f"load {archive}")
        gunzip = subprocess.Popen(["gunzip", "-c", str(archive)], stdout=subprocess.PIPE)
        run(["docker", "load"], stdin=gunzip.stdout)
        gunzip.wait()
    step(f"{image}: " + subprocess.run(["docker", "image", "inspect", "-f", "{{.Id}}", image], capture_output=True,
                                      text=True).stdout.strip())
    for other in (QLEVER_IMAGE, VIRTUOSO_IMAGE):
        if not present(other):
            run(["docker", "pull", other])
        step(f"{other}: present")


if __name__ == "__main__":
    main()
