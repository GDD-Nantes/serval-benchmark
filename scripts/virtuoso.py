"""Virtuoso 7.2.17 as the data backend of a federation, instead of QLever: the same data (the Zenodo archive of
scripts/index.py, the same named graphs), the settings of endpoint/virtuoso.ini, behind the same SERVAL proxy port.
One backend at a time: QLever and Virtuoso are never started together (scripts/endpoint.py).

  build   the database in DATA/virtuoso/<federation>/: each file of the archive is compressed (Virtuoso's bulk loader
          reads .gz) into load/, then loaded by 8 parallel bulk loaders (all cores) into its named graph
          (LargeRDFBench: http://example.org/<dataset>, as for QLever; FedShop200: the graphs of its N-Quads); then a
          checkpoint, the load list checked (every file loaded, no error), load/ deleted, and the number of triples of
          every member compared with that of the QLever endpoint (results/data-stats/<federation>.csv): at least as
          many, since QLever merges numeric literals of equal value (LargeRDFBench DBPedia-Subset: 222,908 triples).
  start   the endpoint's server: container serval-virtuoso-<federation> on the endpoint's cores, HTTP port
          virtuoso_port (config/config.yaml) published on 127.0.0.1 only, isql on the next port inside the container.

The anonymous SPARQL user of Virtuoso can only read; isql is reached with docker exec only.
"""
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatch
from pathlib import Path

from common import CONFIG, ROOT, VIRTUOSO_IMAGE, docker_rm, federation, http_get, path, step, user

LOADERS = 8  # parallel bulk loaders (rdf_loader_run)
# the files of the archive that QLever's index is built from (scripts/index.py): FedShop200's archive also holds
# N-Triples copies and a Virtuoso database, which are not used
FILES = {"fedshop200": "dataset/*.nq", "largerdfbench": "*"}


def ports(fed):
    http = int(federation(fed)["virtuoso_port"])
    return http, http + 1


def directory(fed):
    return path("data") / "virtuoso" / fed


def name(fed):
    return f"serval-virtuoso-{fed}"


def running(container):
    out = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", container], capture_output=True, text=True)
    return out.stdout.strip() == "true"


def write_ini(fed):
    http, isql_port = ports(fed)
    buffers, dirty = CONFIG["endpoint"]["virtuoso_buffers"]
    ini = (ROOT / "endpoint" / "virtuoso.ini").read_text()
    memory = re.sub(r"\s*([KMG])B$", r"\1", str(CONFIG["endpoint"]["memory"]).strip())  # "16 GB" -> "16G"
    for key, value in {"HTTP_PORT": http, "ISQL_PORT": isql_port, "CAP": CONFIG["endpoint"]["cap"],
                       "BUFFERS": buffers, "DIRTY": dirty, "QUERY_MEM": memory,
                       "THREADS": CONFIG["endpoint"]["virtuoso_threads_per_query"]}.items():
        ini = ini.replace(f"@{key}@", str(value))
    (directory(fed) / "virtuoso.ini").write_text(ini)


def isql(container, fed, statement, check=False, timeout=None):
    """Run one SQL statement with isql inside the container; returns the CompletedProcess (stdout: the result)."""
    args = ["docker", "exec", container, "/opt/virtuoso-opensource/bin/isql", str(ports(fed)[1]), "dba", "dba",
            "VERBOSE=OFF", "BANNER=OFF", "PROMPT=OFF", "ECHO=OFF", f"exec={statement}"]
    try:
        out = subprocess.run(args, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "timeout")
    if check and (out.returncode != 0 or "*** Error" in out.stdout + out.stderr):
        sys.exit(f"isql failed: {statement}\n{out.stdout}{out.stderr}")
    return out


def run_container(fed, container, cpus=None):
    """Start Virtuoso on the federation's database; returns when isql answers."""
    d = directory(fed)
    http = ports(fed)[0]
    (d / "load").mkdir(exist_ok=True)
    docker_rm(container)
    args = ["docker", "run", "-d", "--name", container, "-u", user(), "-p", f"127.0.0.1:{http}:{http}",
            "-v", f"{d}:/serval-db", "-v", f"{d / 'load'}:/load", "-w", "/serval-db"]
    if cpus:
        args += ["--cpuset-cpus", cpus]
    subprocess.run(args + ["--entrypoint", "/opt/virtuoso-opensource/bin/virtuoso-t", VIRTUOSO_IMAGE, "+foreground",
                           "+configfile", "/serval-db/virtuoso.ini"], check=True, stdout=subprocess.DEVNULL)
    deadline = time.time() + 1800  # a roll forward after an unclean stop can take minutes
    while time.time() < deadline:
        if isql(container, fed, "status('');").returncode == 0:
            return
        if not running(container):
            break
        time.sleep(3)
    sys.exit(f"Virtuoso did not start ({container}; {d}/virtuoso.log)")


def shutdown(fed, container):
    """A clean shutdown when Virtuoso can take one within two minutes (a query still running can hold the checkpoint);
    otherwise the container is removed: the endpoint only reads, and the next start rolls the log forward."""
    isql(container, fed, "shutdown;", timeout=120)
    for _ in range(60):
        if not running(container):
            break
        time.sleep(2)
    docker_rm(container)


def compress(archive, entries, load):
    """unzip -p | pigz -1 of each entry into load/<basename>.gz, 8 at a time."""
    gz = "pigz -1 -p 2" if shutil.which("pigz") else "gzip -1"

    def one(entry):
        target = load / (Path(entry).name + ".gz")
        subprocess.run(f"unzip -p '{archive}' '{entry}' | {gz} > '{target}'", shell=True, check=True)
        return target

    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(one, entries))


def build(fed, archive):
    container = f"serval-virtuoso-index-{fed}"
    if running(name(fed)) or running(container):
        sys.exit(f"Virtuoso of {fed} is running: python3 scripts/endpoint.py stop {fed} first")
    d = directory(fed)
    if d.exists():
        shutil.rmtree(d)
    load = d / "load"
    load.mkdir(parents=True)
    write_ini(fed)
    entries = subprocess.run(["unzip", "-Z1", str(archive)], capture_output=True, text=True, check=True).stdout.split()
    entries = [e for e in entries if fnmatch(e, FILES[fed]) and not e.endswith("/")]
    step(f"compress {len(entries)} files of {archive.name} into {load}")
    files = compress(archive, entries, load)
    step(f"{sum(f.stat().st_size for f in files) / 1e9:.1f} GB compressed; Virtuoso (all cores) on {d}")
    run_container(fed, container)
    for f in files:  # one load-list entry per file, with its graph (ignored by N-Quads, whose quads name theirs)
        stem = re.sub(r"\.(nt|ttl|nq)\.gz$", "", f.name)
        isql(container, fed, f"ld_dir('/load', '{f.name}', 'http://example.org/{stem}');", check=True)
    step(f"load with {LOADERS} bulk loaders")
    t = time.time()
    loaders = [subprocess.Popen(["docker", "exec", container, "/opt/virtuoso-opensource/bin/isql", str(ports(fed)[1]),
                                 "dba", "dba", "VERBOSE=OFF", "BANNER=OFF", "PROMPT=OFF", "ECHO=OFF",
                                 "exec=rdf_loader_run();"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
               for _ in range(LOADERS)]
    for p in loaders:
        p.wait()
    isql(container, fed, "checkpoint;", check=True)
    step(f"loaded in {(time.time() - t) / 60:.0f} min")
    out = isql(container, fed, "SELECT ll_file, ll_state, ll_error FROM DB.DBA.load_list;", check=True).stdout
    lines = [line.split() for line in out.splitlines() if line.startswith("/load/")]
    bad = [line for line in lines if line[1] != "2" or line[2] != "NULL"]
    print(f"  load list: {len(lines)} files, {len(bad)} not loaded or with an error")
    for line in bad:
        print("   ", " ".join(line))
    ok = compare(fed, container) and not bad and len(lines) == len(files)
    shutdown(fed, container)
    shutil.rmtree(load)
    step(f"database {d}: {sum(f.stat().st_size for f in d.glob('*.db')) / 1e9:.1f} GB")
    if not ok:
        sys.exit("the database differs from the QLever endpoint's data (see above)")


def count(fed, container, graph):
    out = isql(container, fed, f"SPARQL SELECT COUNT(*) WHERE {{ GRAPH <{graph}> {{ ?s ?p ?o }} }};").stdout
    numbers = re.findall(r"^\s*(\d+)\s*$", out, re.M)
    return int(numbers[-1]) if numbers else None


def compare(fed, container):
    """Triples of every member, against those of the QLever endpoint (results/data-stats/<federation>.csv)."""
    stats = ROOT / "results" / "data-stats" / f"{fed}.csv"
    expected = {}
    for line in stats.read_text().splitlines()[1:]:
        member, triples = line.split(",")[:2]
        expected[member] = int(triples)
    graphs = (ROOT / "endpoint" / f"graphs-{fed}.txt").read_text().split()
    differ = []
    for g in graphs:
        n = count(fed, container, g)
        if n != expected.get(g):
            differ.append((g, n, expected.get(g)))
    total = sum(expected.get(g, 0) for g in graphs)
    print(f"  {len(graphs) - len(differ)} of {len(graphs)} members with the triples of the QLever endpoint "
          f"({total:,} triples in all, {stats.relative_to(ROOT)})")
    # QLever stores numeric literals by value and can merge triples, never add any (endpoint/README.md): a member
    # with more triples in Virtuoso is reported; one with fewer, or without a count, fails the check
    fewer = [(g, n, e) for g, n, e in differ if n is None or e is None or n < e]
    for g, n, e in differ:
        note = "" if (g, n, e) in fewer else f" (+{n - e:,}: triples that QLever merges)"
        print(f"    {g}: Virtuoso {n}, QLever {e}{note}")
    return not fewer


def start(fed, cpus):
    """The endpoint's server; returns its address for the proxy (the container's, not Docker's userland proxy)."""
    if not (directory(fed) / "virtuoso.db").exists():
        sys.exit(f"no Virtuoso database of {fed}: python3 scripts/index.py build {fed} --backend virtuoso")
    write_ini(fed)  # the settings of the repository, even for a database built before a change of config.yaml
    run_container(fed, name(fed), cpus)
    http = ports(fed)[0]
    up = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
                         name(fed)], capture_output=True, text=True).stdout.strip()
    if not up or http_get(f"http://{up}:{http}/sparql?query=ASK%7B%7D") is None:
        up = "localhost"
    return f"http://{up}:{http}/sparql"


def stop(fed):
    if running(name(fed)):
        shutdown(fed, name(fed))
    docker_rm(name(fed))


def active(fed):
    """Queries Virtuoso is executing besides the isql session that asks, or None if unknown."""
    out = isql(name(fed), fed, "status('');").stdout
    m = re.search(r"Currently (\d+) threads running", out)
    return int(m.group(1)) - 1 if m else None
