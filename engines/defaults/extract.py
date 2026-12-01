#!/usr/bin/env python3
"""The defaults of the SERVAL engines, from the engine image (2026-11-17), into OUT:
  hefquin/config/      the configuration files in HeFQUIN's jar, and the names its classes refer to
  comunica/            config-default.json of query-sparql and the files of config-query-sparql that it imports
  fedx/FedXConfig-defaults.txt   every getter of a new FedXConfig (RDF4J 5.3.2)
  fedx-modified/help.txt         the options and defaults of the modified FedX
  requests.jsonl       the HTTP requests that each engine sends to a SPARQL endpoint for one SERVICE clause, captured by
                       a dummy endpoint on localhost:PORT that answers empty results in the format asked for; it does
                       not touch the SERVAL endpoint, its logs, or the results
Usage: python3 engines/defaults/extract.py OUT   (on the server of the experiments, with the engine image loaded and the
       QLever and Virtuoso clients started; no campaign running)"""
import json
import os
import socket
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from common import CONFIG, engine_memory  # noqa: E402

OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
IMAGE, PORT, UID = CONFIG["engines"]["image"], 7190, f"{os.getuid()}:{os.getgid()}"
# the limits of the runs (config/config.yaml); the files of engines/defaults/ were extracted with 24g and -Xmx16088m
LIMITS = ["--cpuset-cpus", CONFIG["engines"]["cpus"], "--memory", CONFIG["engines"]["memory"],
          "--memory-swap", CONFIG["engines"]["memory"], "-e", f"JAVA_TOOL_OPTIONS={engine_memory()['java']}",
          "-e", f"NODE_OPTIONS={engine_memory()['node']}"]
H = "/opt/serval/hefquin/HeFQUIN-0.0.14"
HJAR = f"{H}/libs/hefquin-cli-0.0.14.jar"
CQS = "/opt/serval/comunica-dev/engines/config-query-sparql"


def box(cmd, network="none", timeout=90):
    """A command in a container of the engine image, as the harness runs the engines (no name: never serval-engine)."""
    args = ["docker", "run", "--rm", "--network", network, *LIMITS, "-u", UID, "-v", f"{OUT}:{OUT}", "-w", str(OUT),
            IMAGE, "timeout", "-k", "10", str(timeout), "bash", "-c", cmd]
    r = subprocess.run(args, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


# 1. HeFQUIN: its configuration files, and which of them its classes name
(OUT / "hefquin").mkdir(exist_ok=True)
rc, out, err = box(f"cd hefquin && unzip -o -q {HJAR} 'config/*' && "
                   f"for c in $(unzip -Z1 {HJAR} | grep '^se/liu/.*\\.class$'); do "
                   f"unzip -p {HJAR} $c | grep -a -o 'config/Default[A-Za-z]*\\.ttl' | sed \"s#^#$c #\"; done | sort -u")
(OUT / "hefquin" / "referenced-by.txt").write_text(out)
print("hefquin:", rc, sorted(p.name for p in (OUT / "hefquin" / "config").iterdir()), err[-300:])

# 2. Comunica: the default configuration and the closure of its imports
FIND = r'''
import json, shutil, sys
from pathlib import Path
root, out = Path(sys.argv[1]), Path(sys.argv[2])
seen, todo, other = set(), ["config/config-default-v5-4-1.json"], set()
while todo:
    f = todo.pop()
    if f in seen:
        continue
    seen.add(f)
    d = json.loads((root / f).read_text())
    imports = d.get("import", [])
    for i in ([imports] if isinstance(imports, str) else imports):
        if i.startswith("ccqs:"):
            todo.append(i[5:])
        else:
            other.add(i)
for f in sorted(seen):
    (out / f).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / f, out / f)
print(len(seen), "files;", "other imports:", sorted(other))
'''
(OUT / "comunica").mkdir(exist_ok=True)
(OUT / "find_imports.py").write_text(FIND)
rc, out, err = box(f"cp /opt/serval/comunica-dev/engines/query-sparql/config/config-default.json comunica/ && "
                   f"python3 find_imports.py {CQS} comunica/config-query-sparql")
(OUT / "find_imports.py").unlink()
print("comunica:", rc, out.strip(), err[-300:])

# 3. FedX: the getters of a new FedXConfig
JAVA = r'''
import org.eclipse.rdf4j.federated.FedXConfig;
import java.lang.reflect.Method;
import java.util.*;
public class FedXDefaults {
  public static void main(String[] a) throws Exception {
    FedXConfig c = new FedXConfig();
    List<String> out = new ArrayList<>();
    for (Method m : FedXConfig.class.getMethods()) {
      String n = m.getName();
      if (m.getParameterCount() == 0 && m.getDeclaringClass() == FedXConfig.class && (n.startsWith("get") || n.startsWith("is"))) {
        Object v;
        try { v = m.invoke(c); } catch (Exception e) { v = "(" + e.getCause() + ")"; }
        out.add(n + " = " + v);
      }
    }
    Collections.sort(out);
    out.forEach(System.out::println);
  }
}
'''
(OUT / "fedx").mkdir(exist_ok=True)
(OUT / "fedx" / "FedXDefaults.java").write_text(JAVA)
rc, out, err = box("java -cp '/opt/serval/rdf4j/lib/*' fedx/FedXDefaults.java")
(OUT / "fedx" / "FedXConfig-defaults.txt").write_text(out)
(OUT / "fedx" / "FedXDefaults.java").unlink()
print("fedx:", rc, len(out.splitlines()), "getters", err[-300:] if rc else "")
(OUT / "fedx-modified").mkdir(exist_ok=True)
rc, out, err = box("java -jar /opt/serval/fedx-custom/custom-fedx.jar --help")
(OUT / "fedx-modified" / "help.txt").write_text(out + err.replace(
    'SLF4J: Failed to load class "org.slf4j.impl.StaticLoggerBinder".\n', "").replace(
    "SLF4J: Defaulting to no-operation (NOP) logger implementation\n", "").replace(
    "SLF4J: See http://www.slf4j.org/codes.html#StaticLoggerBinder for further details.\n", ""))
print("fedx-modified help:", rc)

# 4. The requests of each engine for one SERVICE clause, to a dummy endpoint
ENDPOINT = f"http://localhost:{PORT}/sparql"
KINDS = {"application/sparql-results+json": "json", "application/json": "json", "application/sparql-results+xml": "xml",
         "application/xml": "xml", "text/xml": "xml", "text/tab-separated-values": "tsv", "text/csv": "csv",
         "*/*": "json", "application/*": "json"}
TYPES = {"json": "application/sparql-results+json", "xml": "application/sparql-results+xml",
         "tsv": "text/tab-separated-values", "csv": "text/csv"}
BODIES = {("json", False): b'{"head":{"vars":["s","o"]},"results":{"bindings":[]}}',
          ("json", True): b'{"head":{},"boolean":true}',
          ("xml", False): b'<?xml version="1.0"?>\n<sparql xmlns="http://www.w3.org/2005/sparql-results#"><head>'
                          b'<variable name="s"/><variable name="o"/></head><results></results></sparql>',
          ("xml", True): b'<?xml version="1.0"?>\n<sparql xmlns="http://www.w3.org/2005/sparql-results#"><head></head>'
                         b'<boolean>true</boolean></sparql>',
          ("tsv", False): b"?s\t?o\n", ("tsv", True): b"true\n", ("csv", False): b"s,o\r\n", ("csv", True): b"true\r\n"}
CURRENT, LOG = {"engine": None}, []


def negotiate(accept):
    best = None
    for k, part in enumerate((accept or "*/*").split(",")):
        bits = [b.strip() for b in part.split(";")]
        q = 1.0
        for b in bits[1:]:
            if b.startswith("q="):
                try:
                    q = float(b[2:])
                except ValueError:
                    pass
        kind = KINDS.get(bits[0].lower())
        if kind and q > 0 and (best is None or q > best[0]):
            best = (q, kind)
    return best[1] if best else None


class Dummy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def handle_one(self):
        url = urllib.parse.urlsplit(self.path)
        params = urllib.parse.parse_qs(url.query)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if self.command == "POST" else b""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype == "application/x-www-form-urlencoded":
            params.update(urllib.parse.parse_qs(body.decode("utf-8", "replace")))
            query = (params.get("query") or [None])[0]
        elif ctype == "application/sparql-query":
            query = body.decode("utf-8", "replace")
        else:
            query = (params.get("query") or [None])[0]
        kind = negotiate(self.headers.get("Accept"))
        LOG.append({"engine": CURRENT["engine"], "method": self.command, "target": self.path[:120],
                    "headers": dict(self.headers.items()), "body_bytes": len(body),
                    "query": (query or "")[:300], "answered_as": kind})
        if query is None:
            payload, status, ctype_out = b"", 200, "text/turtle"
        elif kind is None:
            payload, status, ctype_out = b"no acceptable format", 406, "text/plain"
        else:
            ask = query.lstrip().upper().startswith("ASK") or " ASK" in query.upper().split("{")[0]
            payload, status, ctype_out = BODIES[(kind, ask)], 200, TYPES[kind]
        self.send_response(status)
        self.send_header("Content-Type", ctype_out)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    do_GET = do_POST = do_HEAD = handle_one


with socket.socket() as s:
    if s.connect_ex(("127.0.0.1", PORT)) == 0:
        sys.exit(f"port {PORT} is in use")
server = ThreadingHTTPServer(("127.0.0.1", PORT), Dummy)
threading.Thread(target=server.serve_forever, daemon=True).start()

work = OUT / "capture"
work.mkdir(exist_ok=True)
(work / "q.rq").write_text(f"SELECT ?s ?o WHERE {{ SERVICE <{ENDPOINT}> {{ ?s <http://example.org/p> ?o }} }}\n")
(work / "members.txt").write_text(ENDPOINT + "\n")
(work / "federation.ttl").write_text(
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\nPREFIX fd:  <http://w3id.org/hefquin/feddesc#>\n"
    "PREFIX ex:  <http://example.org/>\n\n"
    f'ex:dummy a fd:RDFBasedFederationMember ;\n    fd:serviceURI "{ENDPOINT}"^^xsd:anyURI ;\n'
    "    fd:interface [ a fd:FixedEndpointInterface ;\n                   fd:supportedProtocol fd:SPARQLProtocol ;\n"
    f'                   fd:endpointAddress "{ENDPOINT}"^^xsd:anyURI ] .\n')
R, RUN = "/opt/serval/rdf4j/lib", "/opt/serval/runners/build"
COMMANDS = {
    "jena": "java -cp '/opt/serval/jena/lib/*' arq.query --results=json --query q.rq > r-jena.json",
    "rdf4j": f"java -cp '{R}/*:{RUN}' Rdf4jRun rdf4j q.rq r-rdf4j.json members.txt",
    "fedx": f"java -Dtimeout=60 -cp '{R}/*:{RUN}' Rdf4jRun fedx q.rq r-fedx.json members.txt",
    "fedx-modified": ("java -jar /opt/serval/fedx-custom/custom-fedx.jar --json --timeout 60000 --block-size 30 "
                      f"--union-workers 1000 --join-workers 1000 --lj-workers 1000 -o r-fedx-modified.json -f q.rq "
                      f"--fm={ENDPOINT}"),
    "hefquin": f"{H}/bin/hefquin --query q.rq --federationDescription federation.ttl --results=JSON > r-hefquin.json",
    "comunica-dev": ("node /opt/serval/comunica-dev/engines/query-sparql/bin/query.js -f q.rq "
                     "--serviceAllowVariableTargets -t application/sparql-results+json > r-comunica-dev.json"),
}
SERVERS = {"qlever": "http://127.0.0.1:7051/", "virtuoso": "http://127.0.0.1:7031/sparql"}
for engine in list(COMMANDS) + list(SERVERS):
    CURRENT["engine"] = engine
    n = len(LOG)
    if engine in COMMANDS:
        args = ["docker", "run", "--rm", "--network", "host", *LIMITS, "-u", UID, "-v", f"{work}:{work}", "-w", str(work),
                IMAGE, "timeout", "-k", "10", "60", "bash", "-c", COMMANDS[engine]]
    else:
        args = ["curl", "-s", "--noproxy", "*", "-m", "65", "-o", str(work / f"r-{engine}.json"), "-w", "%{http_code}",
                "-H", "Expect:", "-H", "Accept: application/sparql-results+json", "--data-urlencode",
                f"query@{work / 'q.rq'}", SERVERS[engine]]
    r = subprocess.run(args, capture_output=True, text=True)
    print(f"{engine}: exit {r.returncode} {r.stdout.strip()[:20]}, {len(LOG) - n} requests", flush=True)
    (work / f"err-{engine}.txt").write_text(r.stderr[-4000:])
server.shutdown()
with open(OUT / "requests.jsonl", "w") as fh:
    for rec in LOG:
        fh.write(json.dumps(rec) + "\n")
print(f"{len(LOG)} requests -> {OUT / 'requests.jsonl'}")
