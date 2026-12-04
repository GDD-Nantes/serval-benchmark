#!/usr/bin/env python3
"""The data of a SERVAL federation: download its archive from Zenodo, then build its QLever index with the QLever image
of the benchmark (v0.6.0; git a96c6ce for the campaign of 2026-11), or, with --backend virtuoso, a Virtuoso 7.2.17
database of the same data
(scripts/virtuoso.py), for running the benchmark with Virtuoso as the data backend.

  fedshop200     Zenodo record 12204740, fedshop_dataset.zip: 200 N-Quads files, one named graph per member
                 (http://www.vendorN.fr/, http://www.ratingsiteN.fr/); 43,159,410 quads.
  largerdfbench  LargeRDFBench Interoperable Edition, Zenodo record 22140177, rdf_datasets.zip: 13 datasets, each
                 loaded as the named graph http://example.org/<dataset>, the member names of the queries. The datasets
                 are streamed from the zip through named pipes (extracted, they would take 42 GB).

  download  writes DATA/download/<zip> (DATA: config/config.yaml), checked by MD5; an archive already there with the
            right MD5 is kept. Through an HTTP proxy, set https_proxy. FedShop200: 2.1 GB; LargeRDFBench: 5.1 GB.
  build     builds the index from the archive in DATA/qlever/<federation>/ (FedShop200: 1.1 GB, 2 min on 16 cores;
            LargeRDFBench: 20 GB, 25 min). Requires Docker on Linux (named pipes) and unzip.
            With --backend virtuoso: the database in DATA/virtuoso/<federation>/, its members checked against the
            triples of the QLever endpoint (scripts/virtuoso.py); requires unzip and gzip (pigz if present).

Usage: python3 scripts/index.py download|build fedshop200|largerdfbench [--backend qlever|virtuoso] [--memory "20 GB"]
       (--memory: LargeRDFBench, memory of the QLever index builder for sorting)
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

from common import QLEVER_IMAGE, path, step, user

DATASETS = {
    "fedshop200": ("12204740", "fedshop_dataset.zip", "37848f6f38f0e24e13dfec4bc8820b05"),
    "largerdfbench": ("22140177", "rdf_datasets.zip", "d3b1dcedf94af4114d7a75f8f0fa141b"),
}


def md5(file):
    h = hashlib.md5()
    with open(file, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def archive_of(fed):
    return path("data") / "download" / DATASETS[fed][1]


def download(fed):
    record, name, checksum = DATASETS[fed]
    archive = archive_of(fed)
    archive.parent.mkdir(parents=True, exist_ok=True)
    if archive.exists() and md5(archive) == checksum:
        step(f"{name}: present, MD5 checked")
        return archive
    url = f"https://zenodo.org/records/{record}/files/{name}?download=1"
    for attempt in range(5):
        step(f"download {name} (Zenodo record {record}), attempt {attempt + 1}")
        try:
            with urllib.request.urlopen(url, timeout=120) as response, open(archive, "wb") as out:
                shutil.copyfileobj(response, out, 1 << 20)
            break
        except OSError as e:
            print(f"  {e}", file=sys.stderr)
            time.sleep(30)
    if md5(archive) != checksum:
        sys.exit(f"{name}: wrong MD5, delete {archive} and retry")
    step(f"{name}: MD5 checked")
    return archive


def qlever_index(fed, directory, args, stdin):
    """Run qlever-index in the QLever image on directory; returns its exit code (log: index-build.log)."""
    with open(directory / "index-build.log", "w") as log:
        return subprocess.run(["docker", "run", "-i", "--rm", "--name", f"serval-qlever-index-{fed}", "-u", user(),
                               "-v", f"{directory}:/index", "-w", "/index", "--entrypoint", "/qlever/qlever-index",
                               QLEVER_IMAGE, "-i", fed, "-s", f"{fed}.settings.json", *args],
                              stdin=stdin, stdout=log, stderr=subprocess.STDOUT).returncode


def build(fed, archive, memory):
    directory = path("data") / "qlever" / fed
    if directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(parents=True)
    step(f"index {fed} in {directory}")
    if fed == "fedshop200":
        (directory / f"{fed}.settings.json").write_text(json.dumps({"num-triples-per-batch": 1000000}))
        unzip = subprocess.Popen(["unzip", "-p", str(archive), "dataset/*.nq"], stdout=subprocess.PIPE)
        rc = qlever_index(fed, directory, ["-F", "nq", "-f", "-", "-p", "true"], unzip.stdout)
        unzip.stdout.close()
        unzip.wait()
    else:
        (directory / f"{fed}.settings.json").write_text(json.dumps({"num-triples-per-batch": 5000000}))
        pipes = directory / "pipes"
        pipes.mkdir()
        entries = subprocess.run(["unzip", "-Z1", str(archive)], capture_output=True, text=True, check=True).stdout.split()
        writers, args = [], ["-m", memory]
        for entry in entries:
            ext = entry.rsplit(".", 1)[-1]
            os.mkfifo(pipes / entry)
            writers.append(subprocess.Popen(f"unzip -p '{archive}' '{entry}' > '{pipes / entry}'", shell=True))
            # parallel parsing for N-Triples only
            args += ["-f", f"/index/pipes/{entry}", "-F", ext, "-g", f"http://example.org/{entry.rsplit('.', 1)[0]}",
                     "-p", "true" if ext == "nt" else "false"]
        rc = qlever_index(fed, directory, args, subprocess.DEVNULL)
        for w in writers:  # writers left blocked if the build stopped early
            w.kill()
            w.wait()
        shutil.rmtree(pipes)
    log = (directory / "index-build.log").read_text(errors="replace").splitlines()
    print("\n".join(line for line in log if "Statistics for SPO" in line or "Index build completed" in line) or
          "\n".join(log[-20:]))
    if rc != 0:
        sys.exit(f"index build failed (exit {rc}), see {directory}/index-build.log")
    step(f"done: {directory}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["download", "build"])
    p.add_argument("federation", choices=sorted(DATASETS))
    p.add_argument("--backend", choices=["qlever", "virtuoso"], default="qlever")
    p.add_argument("--memory", default="20 GB")
    a = p.parse_args()
    if a.command == "download":
        download(a.federation)
    else:
        archive = archive_of(a.federation)
        if not archive.exists() or md5(archive) != DATASETS[a.federation][2]:
            sys.exit(f"no checked archive {archive}: run 'python3 scripts/index.py download {a.federation}' first")
        if a.backend == "virtuoso":
            import virtuoso
            virtuoso.build(a.federation, archive)
        else:
            build(a.federation, archive, a.memory)


if __name__ == "__main__":
    main()
