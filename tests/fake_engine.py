#!/usr/bin/env python3
"""Fake engine of the tests of the measures (tests/README.md). It executes a scripted plan of requests to the member
endpoints of the SERVAL proxy, writes known answers, and records the true instants of what it does with its own clock
(time.time(): the clock of the proxy log and of the file system), so that the measures of the harness can be compared
with what really happened.

  fake_engine.py client QUERY TRUTH BASE GRAPHS   a client engine: writes its answers on standard output, which the
                                                  harness redirects to the answer file (as for Jena), then exits
  fake_engine.py server PORT TRUTH BASE GRAPHS    a SPARQL server used as an engine (as the QLever client): runs the
                                                  plan of each query it receives and streams the answers back

The plan is chosen by the line `#scenario NAME` of the query (SCENARIOS). TRUTH receives one JSON line per run:
the scenario, the mode, when the run started (process start, or receipt of the query), when the first request was
sent, when the answers were last written, and every request (sent, done, status, body bytes received, abandoned).
BASE is the proxy (http://127.0.0.1:PORT/), GRAPHS the member graphs, one per line (endpoint/graphs-*.txt).
"""
import http.client
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ANSWERS = ["http://example.org/test/a%d" % i for i in range(1, 4)]
HEAD = b'{"head":{"vars":["x"]},"results":{"bindings":['
TAIL = b"]}}\n"


def row(i):
    return (b"," if i else b"") + json.dumps({"x": {"type": "uri", "value": ANSWERS[i]}}).encode()


def answers_json():
    """The whole answer document, also the reference answers of every scenario."""
    return HEAD + b"".join(row(i) for i in range(len(ANSWERS))) + TAIL


def req(method="GET", member=0, describe=False, path=None, **stub):
    """A request of a plan: method GET, POST (application/sparql-query) or FORM (a form POST, the member in the URL);
    describe: a GET without query (the proxy answers the service description); path: a member path of the proxy;
    stub: the instructions for the stub endpoint."""
    d = dict(delay_ms=0, size=1000, status=200, chunked=False, chunk_sleep_ms=0, deflate=False)
    d.update(stub)
    return dict(method=method, member=member, describe=describe, path=path, stub=d)


SEQ = ((50, 1000), (100, 10000), (200, 100000), (400, 1000000), (800, 200), (50, 5000))
SCENARIOS = {
    "test_seq": dict(
        outcome="correct", startup=1.5, exit=1.0,
        what="1.5 s before the first request and 1.0 s after the answers (both excluded); 6 sequential GETs to 6 "
             "members, backend 50-800 ms, bodies of 200 B to 1 MB, 0.3 s of local work after each",
        plan=[("sleep", 1.5)]
        + [s for i, (d, n) in enumerate(SEQ) for s in (("request", req(member=i, delay_ms=d, size=n)), ("sleep", 0.3))]
        + [("write", "all"), ("sleep", 1.0), ("exit", 0)]),
    "test_burst": dict(
        outcome="correct", startup=0.5, exit=0.3,
        what="40 POSTs at once (application/sparql-query), backend 100 ms, 2,000 B chunked; the proxy admits 4 at a "
             "time, so that most of them wait in its queue",
        plan=[("sleep", 0.5), ("parallel", 40, req("POST", member=3, delay_ms=100, size=2000, chunked=True)),
              ("write", "all"), ("sleep", 0.3), ("exit", 0)]),
    "test_stream": dict(
        outcome="correct", startup=0.2, exit=0.3,
        what="answers written in pieces: the head at once, before any request; a row after each of 3 requests; the "
             "end after 0.5 s of local work",
        plan=[("write", "head"), ("sleep", 0.2)]
        + [s for i in range(3) for s in (("request", req(member=i, delay_ms=200, size=500)), ("write", "row"))]
        + [("sleep", 0.5), ("write", "tail"), ("sleep", 0.3), ("exit", 0)]),
    "test_mixed": dict(
        outcome="correct", startup=0.2, exit=0.3,
        what="a GET without query (service description, answered by the proxy), a form POST with the member in the "
             "URL, a GET to the member path /Affymetrix/sparql, a status 500 from the backend, a deflate-encoded body",
        plan=[("sleep", 0.2), ("request", req(member=1, describe=True)),
              ("request", req("FORM", member=2, delay_ms=30, size=3000)),
              ("request", req(path="/Affymetrix/sparql", delay_ms=30, size=4000)),
              ("request", req(member=4, delay_ms=30, size=120, status=500)),
              ("request", req(member=5, delay_ms=30, size=300000, deflate=True)),
              ("write", "all"), ("sleep", 0.3), ("exit", 0)]),
    "test_large": dict(
        outcome="correct", startup=0.2, exit=0.3,
        what="one response of 30,000,000 B, chunked by the backend, streamed over about 0.6 s",
        plan=[("sleep", 0.2), ("request", req(member=6, delay_ms=50, size=30000000, chunked=True, chunk_sleep_ms=20)),
              ("write", "all"), ("sleep", 0.3), ("exit", 0)]),
    "test_abandon": dict(
        outcome="correct", startup=0.2, exit=0.0,
        what="one request answered in 100 ms, then one left in flight (backend 3 s) when the engine ends",
        plan=[("sleep", 0.2), ("request", req(member=7, delay_ms=100, size=1000)),
              ("abandon", req(member=8, delay_ms=3000, size=1000)), ("sleep", 0.2), ("write", "all"), ("exit", 0)]),
    "test_none": dict(
        outcome="correct", startup=0.0, exit=0.3,
        what="answers without any request (no execution time)",
        plan=[("sleep", 0.5), ("write", "all"), ("sleep", 0.3), ("exit", 0)]),
    "test_hang": dict(
        outcome="timeout", server=False,
        what="2 requests, then no end: stopped by the timeout",
        plan=[("sleep", 0.2), ("request", req(member=9, delay_ms=100, size=1000)),
              ("request", req(member=10, delay_ms=100, size=1000)), ("hang",)]),
    "test_fail": dict(
        outcome="error", server=False,
        what="1 request, an incomplete answer document, exit code 3",
        plan=[("sleep", 0.2), ("request", req(member=11, delay_ms=100, size=1000)), ("write", "head"), ("exit", 3)]),
}


def scenario_of(query):
    m = re.search(r"^#scenario (\S+)", query, re.M)
    if not m or m.group(1) not in SCENARIOS:
        raise SystemExit(f"fake engine: no known #scenario line in the query: {query[:80]!r}")
    return m.group(1)


class Run:
    """One execution of a plan. out(data, final) writes a piece of the answers."""

    def __init__(self, base, graphs, out):
        u = urllib.parse.urlsplit(base)
        self.host, self.port = u.hostname, u.port
        self.graphs, self.out = graphs, out
        self.lock = threading.Lock()
        self.requests, self.first_send, self.written, self.rows = [], None, None, 0

    def request(self, spec, abandoned=False):
        query = "#calib " + json.dumps(spec["stub"]) + "\nSELECT ?x WHERE { ?x ?p ?o }"
        params = [] if spec["path"] else [("default-graph-uri", self.graphs[spec["member"]])]
        headers, data, method = {"Accept": "application/sparql-results+json"}, None, "GET"
        if spec["stub"]["deflate"]:
            headers["Accept-Encoding"] = "deflate"
        if spec["method"] == "GET" and not spec["describe"]:
            params.append(("query", query))
        elif spec["method"] == "POST":
            method, data, headers["Content-Type"] = "POST", query.encode(), "application/sparql-query"
        elif spec["method"] == "FORM":
            method, headers["Content-Type"] = "POST", "application/x-www-form-urlencoded"
            data = urllib.parse.urlencode([("query", query)]).encode()
        target = (spec["path"] or "/") + ("?" + urllib.parse.urlencode(params) if params else "")
        record = dict(sent=None, done=None, status=None, bytes=None, abandoned=abandoned)
        with self.lock:
            self.requests.append(record)
        connection = http.client.HTTPConnection(self.host, self.port, timeout=600)
        connection.connect()
        connection.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        record["sent"] = time.time()
        with self.lock:
            if self.first_send is None or record["sent"] < self.first_send:
                self.first_send = record["sent"]
        connection.request(method, target, body=data, headers=headers)
        response = connection.getresponse()
        received = response.read()  # body bytes as received: http.client decodes chunks, not compression
        record.update(done=time.time(), status=response.status, bytes=len(received))
        connection.close()

    def write(self, piece):
        if piece == "all":
            data = answers_json()
        elif piece == "head":
            data = HEAD
        elif piece == "row":
            data, self.rows = row(self.rows), self.rows + 1
        else:
            data = TAIL
        self.out(data, piece in ("all", "tail"))
        self.written = time.time()

    def execute(self, plan, save):
        """Run the plan; save() records the truth (before a hang, at the exit); the exit code of the plan."""
        for step in plan:
            kind = step[0]
            if kind == "sleep":
                time.sleep(step[1])
            elif kind == "request":
                self.request(step[1])
            elif kind == "parallel":
                threads = [threading.Thread(target=self.request, args=(step[2],)) for _ in range(step[1])]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
            elif kind == "abandon":
                threading.Thread(target=self.request, args=(step[1], True), daemon=True).start()
            elif kind == "write":
                self.write(step[1])
            elif kind == "hang":
                save()
                time.sleep(10 ** 6)
            elif kind == "exit":
                save()
                return step[1]
        save()
        return 0

    def truth(self, scenario, mode, started):
        with self.lock:
            return dict(scenario=scenario, mode=mode, started=started, first_send=self.first_send,
                        written=self.written, requests=[dict(r) for r in self.requests])


def append(path, record):
    with open(path, "a") as fh:
        fh.write(json.dumps(record) + "\n")


def client(query, truth, base, graphs):
    started = time.time()
    name = scenario_of(open(query).read())

    def out(data, final):
        view = memoryview(data)
        while view:
            view = view[os.write(1, view):]

    run = Run(base, graphs, out)
    code = run.execute(SCENARIOS[name]["plan"], lambda: append(truth, run.truth(name, "client", started)))
    os._exit(code)  # an abandoned request (daemon thread) does not delay the exit


def server(port, truth, base, graphs):
    class Engine(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def do_POST(self):
            started = time.time()
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            name = scenario_of(dict(urllib.parse.parse_qsl(data.decode("utf-8"))).get("query", ""))
            sent = [False]

            def out(piece, final):
                if not sent[0]:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/sparql-results+json")
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    sent[0] = True
                self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece) + (b"0\r\n\r\n" if final else b""))
                self.wfile.flush()

            run = Run(base, graphs, out)
            run.execute(SCENARIOS[name]["plan"], lambda: append(truth, run.truth(name, "server", started)))
            self.close_connection = True

        def log_message(self, format, *args):
            pass

    class Server(ThreadingHTTPServer):
        daemon_threads = True

    Server(("127.0.0.1", port), Engine).serve_forever()


if __name__ == "__main__":
    mode, arg, truth, base, graphs = sys.argv[1:6]
    graphs = open(graphs).read().split()
    if mode == "client":
        client(arg, truth, base, graphs)
    else:
        server(int(arg), truth, base, graphs)
