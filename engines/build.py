#!/usr/bin/env python3
"""Build the image of the client engines from engines/Dockerfile and save it as the archive that scripts/images.py
loads (config/config.yaml: engines.image, engines.archive). The Dockerfile downloads every release from its publisher
and checks it against the publisher's checksum (Maven Central for Jena and RDF4J, with --strict-checksums), fetches
Comunica at its git commit and builds it with the lock file of that commit, and compiles Rdf4jRun from this
repository; nothing is taken from the local machine but this repository.

The downloads go through the proxy of the Docker client (~/.docker/config.json, "proxies"), or the one given with
--build-arg HTTPS_PROXY=... --build-arg HTTP_PROXY=....

The image of the experiments, serval/engines:2026-11-12, was built from local copies of the same files: to compare a
new build with it, build under another tag and run engines/compare_images.py (engines/README.md). The script refuses to
replace an existing image or archive unless --force is given.

An image derived from the engine image is built from its own directory (--context): engines/hefquin-serval, the
engine image plus HeFQUIN-serval (branch hefquin-serval).

Usage: python3 engines/build.py [--context DIR] [--tag TAG] [--archive PATH | --no-save] [--build-arg K=V ...] [--force]
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import CONFIG, ROOT, run, step  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--context", type=Path, default=ROOT / "engines",
                   help="the directory of the Dockerfile, its build context (default: engines/)")
    p.add_argument("--tag", default=CONFIG["engines"]["image"], help="default: engines.image")
    p.add_argument("--archive", type=Path, help="default: engines.archive with the default tag, none otherwise")
    p.add_argument("--no-save", action="store_true", help="do not write an archive")
    p.add_argument("--build-arg", action="append", default=[], metavar="K=V")
    p.add_argument("--force", action="store_true", help="replace an existing image or archive")
    a = p.parse_args()
    archive = a.archive or (ROOT / CONFIG["engines"]["archive"] if a.tag == CONFIG["engines"]["image"] else None)
    if a.no_save:
        archive = None
    exists = subprocess.run(["docker", "image", "inspect", a.tag], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL).returncode == 0
    if exists and not a.force:
        sys.exit(f"{a.tag} exists: build under another tag (--tag) or replace it (--force)")
    if archive and archive.exists() and not a.force:
        sys.exit(f"{archive} exists: give another --archive, --no-save, or --force")
    cmd = ["docker", "build", "--progress=plain", "-t", a.tag]
    for kv in a.build_arg:
        cmd += ["--build-arg", kv]
    run(cmd + [str(a.context)])
    image_id = run(["docker", "image", "inspect", "-f", "{{.Id}}", a.tag], stdout=subprocess.PIPE,
                   universal_newlines=True).stdout.strip()
    step(f"{a.tag} built: {image_id}")
    if archive:
        archive.parent.mkdir(parents=True, exist_ok=True)
        tmp = archive.with_name(archive.name + ".part")
        with open(tmp, "wb") as out:
            save = subprocess.Popen(["docker", "save", a.tag], stdout=subprocess.PIPE)
            run(["gzip", "-c"], stdin=save.stdout, stdout=out)
            if save.wait() != 0:
                sys.exit("docker save failed")
        tmp.replace(archive)
        step(f"{archive}: {archive.stat().st_size / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
