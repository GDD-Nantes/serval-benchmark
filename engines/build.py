#!/usr/bin/env python3
"""Build the image of the client engines (engines/Dockerfile) and save it as the archive that scripts/images.py loads
(config/config.yaml: engines.image, engines.archive). Two parts come from this repository and are compiled here:
  engines/hefquin-patch/src  the SERVAL patch of HeFQUIN 0.0.14 (four classes), compiled against the release jar into
                             hefquin-serval-patch.jar, which the launcher engines/hefquin-patch/hefquin-patched puts
                             before the release jar on the classpath;
  engines/runners/           Rdf4jRun, which runs RDF4J or FedX 5.3.2 on one query and writes its answers as JSON.
The other parts are the releases the experiments used, taken from a directory SOURCES (no download):
  jdk/          Temurin JDK 21.0.13+9            node/          Node.js 22.23.2
  jena/lib/     Apache Jena 6.2.0                rdf4j/lib/     RDF4J and FedX 5.3.2
  hefquin/      HeFQUIN 0.0.14 (release, HeFQUIN-0.0.14/)
  comunica-dev/ Comunica, development version, commit 9b43a2c, built, with its node_modules
  fedx-custom/custom-fedx.jar  the modified FedX of the FeDivers experiments (github.com/GDD-Nantes/fedivers-experiments)
The base image is QLever a96c6ce (Ubuntu 24.04 with bash and coreutils), the image of the endpoint.

Usage: python3 engines/build.py SOURCES   (Linux, Docker; the archive is written with docker save | gzip)
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import CONFIG, QLEVER_IMAGE, ROOT, run, step  # noqa: E402

PARTS = ["jdk", "node", "jena/lib", "rdf4j/lib", "hefquin", "comunica-dev", "fedx-custom/custom-fedx.jar"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("sources", type=Path)
    a = p.parse_args()
    src = a.sources.resolve()
    missing = [x for x in PARTS if not (src / x).exists()]
    if missing:
        sys.exit(f"missing in {src}: {', '.join(missing)}")
    ctx = ROOT / CONFIG["data"] / "images" / "context"
    if ctx.exists():
        shutil.rmtree(ctx)
    ctx.mkdir(parents=True)
    for x in PARTS:  # hard links (same file system, no copy); SOURCES may hold symbolic links to the releases
        (ctx / x).parent.mkdir(parents=True, exist_ok=True)
        run(["cp", "-al", str((src / x).resolve()), str(ctx / x)])
    javac = str(src / "jdk" / "bin" / "javac")
    jar_tool = str(src / "jdk" / "bin" / "jar")
    # the HeFQUIN patch, compiled against the release jar
    cli = next(j for j in sorted((src / "hefquin" / "HeFQUIN-0.0.14" / "libs").glob("hefquin-cli-*.jar"))
               if not j.name.endswith(("-sources.jar", "-javadoc.jar")))
    patch = ctx / "hefquin-patch"
    (patch / "classes").mkdir(parents=True)
    run([javac, "--release", "21", "-nowarn", "-cp", str(cli), "-d", str(patch / "classes"),
         *map(str, sorted((ROOT / "engines" / "hefquin-patch" / "src").rglob("*.java")))])
    run([jar_tool, "cf", str(patch / "hefquin-serval-patch.jar"), "-C", str(patch / "classes"), "."])
    shutil.rmtree(patch / "classes")
    shutil.copy(ROOT / "engines" / "hefquin-patch" / "hefquin-patched", patch / "hefquin-patched")
    step(f"HeFQUIN patch compiled against {cli.name}")
    # Rdf4jRun
    runners = ctx / "runners" / "build"
    runners.mkdir(parents=True)
    run([javac, "--release", "21", "-nowarn", "-cp", str(src / "rdf4j" / "lib") + "/*", "-d", str(runners),
         str(ROOT / "engines" / "runners" / "Rdf4jRun.java")])
    step("Rdf4jRun compiled against RDF4J 5.3.2")
    dockerfile = (ROOT / "engines" / "Dockerfile").read_text().replace("FROM serval/qlever:a96c6ce", f"FROM {QLEVER_IMAGE}")
    (ctx / "Dockerfile").write_text(dockerfile)
    image = CONFIG["engines"]["image"]
    run(["docker", "build", "-q", "-t", image, str(ctx)])
    shutil.rmtree(ctx)
    archive = ROOT / CONFIG["engines"]["archive"]
    archive.parent.mkdir(parents=True, exist_ok=True)
    step(f"{image} built; saving {archive}")
    with open(archive, "wb") as out:
        save = subprocess.Popen(["docker", "save", image], stdout=subprocess.PIPE)
        run(["gzip", "-c"], stdin=save.stdout, stdout=out)
        save.wait()
    step(f"{archive}: {archive.stat().st_size / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
