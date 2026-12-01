#!/usr/bin/env python3
"""SERVAL endpoint proxy: one SPARQL endpoint per federation member, with a request log.

The proxy sits in front of a single SPARQL server (QLever or Virtuoso) that holds every member of
a federation as a named graph. A member endpoint is the proxy URL with the member's graph as
`default-graph-uri`, e.g. http://localhost:7003/?default-graph-uri=http://www.vendor3.fr/.
With --graphs FILE (graph IRIs, one per line), each member is also served at a path without a
query string, /<name>/sparql, e.g. http://localhost:7003/vendor3/sparql; the name is the last
path segment of the graph IRI, else its first host label (as in make_federation.py). Requests
to such a path are sent to the backend with the member's graph as `default-graph-uri`; other
paths than / then get 404, since the backend would silently ignore the path and query all graphs.

It normalizes the SPARQL protocol so that every engine sees the same, standard endpoint:
  - a GET or HEAD without `query` returns a SPARQL 1.1 Service Description (Turtle) of the
    member endpoint, which some engines fetch to identify the source;
  - a form POST keeps its URL parameters: they are moved into the form body, where the
    backend expects them;
  - with --member-named-graph, a member's graph is also sent as `named-graph-uri`, so that the member
    endpoint has its graph as default graph and as its only named graph (`GRAPH <g>` inside `SERVICE`);
    without it, the request's dataset has no named graph;
  - everything else is forwarded unchanged, and responses are streamed without size limit.
`?cmd=clear-cache` is forwarded to the backend, or answered by the proxy with --ignore-clear-cache
(Virtuoso has no result cache to clear). A backend whose endpoint is not at the root (Virtuoso:
--upstream http://localhost:8890/sparql) receives the requests to / at its endpoint path.

Connections, so that the endpoint adds no delay of its own:
  - Towards the engines, Nagle's algorithm is disabled (TCP_NODELAY). Otherwise the last small write of
    a response (e.g., the final chunk) waits for the acknowledgment of the previous one, which a client
    on a persistent connection delays by up to 40 ms (Linux delayed ACK): about a quarter of the calls
    took 40 ms more.
  - Towards the backend, one new connection per request, closed with a reset (SO_LINGER 0). A
    persistent backend connection suffers the same 40 ms stalls, since QLever does not disable Nagle's
    algorithm; a new connection does not (a fresh TCP connection acknowledges at once). A normal close
    would leave the port in TIME_WAIT for 60 s, which exhausts the ephemeral ports (Linux: 28,232) when
    an engine sends tens of thousands of requests within a minute. QLever logs each reset as an error
    ("Connection reset by peer"), which is harmless.
  - The backend must be reached directly, not through Docker's userland proxy (docker-proxy, behind
    `docker run -p`), which closes its own connection to the container normally and so leaves ports in
    TIME_WAIT: give the container's address as --upstream (serval-endpoint.sh does).

Capacity: with --max-concurrent N, at most N requests are sent to the backend at once, and the
others wait for a slot, so that overload becomes waiting time instead of refused connections.
The backend must be able to process N queries simultaneously (QLever: -j N). Service
descriptions and clear-cache commands do not take a slot. With --drop-abandoned, a request whose client
seems to have closed its connection while the request waited for a slot is not sent to the backend; it is
logged with status 499. Off by default: with Comunica, the check found closed connections that were not
(its runs then failed with "fetch failed"), and waiting for an idle endpoint before each run suffices.

Status: `?cmd=serval-status` is answered by the proxy (not logged) with a JSON object
  {"in_progress": requests sent to the backend and not finished, "queued": requests waiting for a slot,
   "backend_active": queries the backend is executing, or null}
where backend_active comes from QLever's `?cmd=dump-active-queries` when --backend-token gives the
access token QLever was started with (-a). The harness waits until all three are 0 before each run, so
that no request of a previous run is still executed or completed during the next one.

Every request is logged as one tab-separated line, written when the response is complete:
  time (UTC, ISO 8601, ms)  method  path  status  response bytes  milliseconds
  request bytes  VALUES  wait milliseconds  SQL state
where response bytes is the size of the response body, request bytes the size of the request
line target plus its body, VALUES is 1 if the query sent contains a VALUES clause, wait
milliseconds the time spent waiting for a slot (included in milliseconds), and SQL state the
backend's X-SQL-State header, if any: the Virtuoso documentation announces the state S1TAT for the
partial answers of a query stopped by its time limit, but Virtuoso 7.2.7 also returned such answers
with status 200 and no header (2026-12-01): a request that lasts the time limit may be partial.
The first six columns are those read by the SERVAL harness (evaluate.py, summarize_run.py).

With --trace FILE, every request is also written to FILE as one JSON object per line (JSON Lines), when
its response is complete, so that the requests of an engine can be analysed (tools/infer_strategy.py):
  {"start": epoch seconds at which the request was received, "end": epoch seconds at which its response
   was complete, "method", "member": the graph of the member endpoint (default-graph-uri, or that of
   the member path), "client": the client port of the engine's connection, "status", "bytes": response
   bytes, "wait_ms", "query": the full query text, or null}

Usage: python3 serval_proxy.py [--port 7003] [--upstream http://localhost:7001] [--log FILE] [--trace FILE]
                               [--max-concurrent N] [--graphs FILE] [--ignore-clear-cache] [--backend-token T]
"""
import argparse
import http.client
import json
import re
import select
import socket
import struct
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
              "trailers", "transfer-encoding", "upgrade", "content-length", "host"}
CHUNK = 64 * 1024
VALUES = re.compile(r"\bVALUES\b", re.IGNORECASE)
LOG_LOCK = threading.Lock()
TRACE_LOCK = threading.Lock()

SERVICE_DESCRIPTION = """@prefix sd: <http://www.w3.org/ns/sparql-service-description#> .
@prefix format: <http://www.w3.org/ns/formats/> .
[] a sd:Service ;
  sd:endpoint <{endpoint}> ;
  sd:supportedLanguage sd:SPARQL11Query ;
  sd:resultFormat format:SPARQL_Results_JSON, format:SPARQL_Results_XML,
    format:SPARQL_Results_CSV, format:SPARQL_Results_TSV .
"""


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True  # TCP_NODELAY on the connections of the engines (module docstring)
    upstream = ("localhost", 7001)
    upstream_path = ""  # the backend's endpoint path, if not the root (Virtuoso: /sparql)
    ignore_clear_cache = False
    log_file = None
    trace_file = None  # JSON Lines file receiving each request with its full query (--trace), if any
    slots = None  # semaphore bounding the requests in progress at the backend, if any
    routes = None  # path-based member endpoints, {"/vendor3/sparql": "http://www.vendor3.fr/"}, if any
    member_named_graph = False  # a member's graph is also its named graph (--member-named-graph)
    backend_token = None  # QLever access token for ?cmd=dump-active-queries (status), if any
    drop_abandoned = False  # do not send a queued request whose client seems gone (--drop-abandoned)
    state_lock = threading.Lock()
    in_progress = 0  # requests sent to the backend and not finished
    queued = 0  # requests waiting for a slot

    def do_GET(self):
        self.handle_request()

    def do_HEAD(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def handle_request(self):
        start = time.monotonic()
        body = self.read_body()
        url = urllib.parse.urlsplit(self.path)
        params = urllib.parse.parse_qsl(url.query, keep_blank_values=True)
        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        query = self.query_text(params, body, content_type)
        request_bytes = len(self.path) + len(body)
        self.member = next((v for k, v in params if k == "default-graph-uri"), None)
        if self.member is None and content_type == "application/x-www-form-urlencoded":
            self.member = next((v for k, v in urllib.parse.parse_qsl(body.decode("utf-8", "replace"))
                                if k == "default-graph-uri"), None)
        if ("cmd", "serval-status") in params:
            self.send_status()
            return
        path, form_path = self.path, url.path or "/"  # backend target, and its path for a form POST
        if self.routes is not None and url.path not in ("", "/"):
            graph = self.routes.get(url.path)
            if graph is None:
                self.send_text(404, f"SERVAL proxy: no member endpoint at {url.path}\n", start, request_bytes, query, 0.0)
                return
            params = [("default-graph-uri", graph)] + params
            self.member = graph
            path, form_path = "/?" + urllib.parse.urlencode(params), "/"
        if self.member_named_graph and self.member is not None:
            # The member's graph is also its named graph: with default-graph-uri and no named-graph-uri, the
            # dataset of the request has no named graph (SPARQL protocol), and GRAPH <g> { ... } matches nothing.
            form = (urllib.parse.parse_qsl(body.decode("utf-8", "replace"))
                    if content_type == "application/x-www-form-urlencoded" else [])
            if not any(k == "named-graph-uri" for k, _ in params + form):
                if any(k == "default-graph-uri" for k, _ in params):
                    params = params + [("named-graph-uri", self.member)]
                    path = path.split("?", 1)[0] + "?" + urllib.parse.urlencode(params)
                else:  # default-graph-uri in the body of a form POST
                    body = body + b"&" + urllib.parse.urlencode([("named-graph-uri", self.member)]).encode("utf-8")
        if self.ignore_clear_cache and ("cmd", "clear-cache") in params:
            self.send_text(200, "SERVAL proxy: the backend has no cache to clear\n", start, request_bytes, query, 0.0)
            return
        if self.command in ("GET", "HEAD") and query is None and not any(k == "cmd" for k, _ in params):
            self.send_service_description(start, request_bytes)
            return
        if self.command == "POST" and content_type == "application/x-www-form-urlencoded" and params:
            # The backend reads protocol parameters of a form POST from the body only.
            form = urllib.parse.parse_qsl(body.decode("utf-8", "replace"), keep_blank_values=True)
            body = urllib.parse.urlencode(params + form).encode("utf-8")
            path = form_path
        if self.slots is None or any(k == "cmd" for k, _ in params):
            self.count(in_progress=1)
            try:
                self.forward(path, body, start, request_bytes, query, 0.0)
            finally:
                self.count(in_progress=-1)
            return
        waited = time.monotonic()
        self.count(queued=1)
        self.slots.acquire()
        self.count(queued=-1, in_progress=1)
        try:
            wait_ms = (time.monotonic() - waited) * 1000
            if self.drop_abandoned and self.client_gone():  # the engine gave up while the request waited
                self.log_line(499, 0, start, request_bytes, query, wait_ms)
                return
            self.forward(path, body, start, request_bytes, query, wait_ms)
        finally:
            self.count(in_progress=-1)
            self.slots.release()

    @classmethod
    def count(cls, in_progress=0, queued=0):
        with cls.state_lock:
            cls.in_progress += in_progress
            cls.queued += queued

    def client_gone(self):
        """True if the client has closed its connection (readable with no data)."""
        try:
            readable, _, _ = select.select([self.connection], [], [], 0)
            return bool(readable) and self.connection.recv(1, socket.MSG_PEEK) == b""
        except OSError:
            return True

    def backend_active(self):
        """Number of queries the backend (QLever) is executing, or None if unknown."""
        if not self.backend_token:
            return None
        target = self.backend_target("/?" + urllib.parse.urlencode({"cmd": "dump-active-queries", "access-token": self.backend_token}))
        connection = http.client.HTTPConnection(*self.upstream, timeout=10)
        try:
            connection.request("GET", target, headers={"Accept": "application/json"})
            response = connection.getresponse()
            data = response.read()
            return len(json.loads(data)) if response.status == 200 else None
        except (OSError, http.client.HTTPException, ValueError):
            return None
        finally:
            connection.close()

    def send_status(self):
        with self.state_lock:
            state = {"in_progress": self.in_progress, "queued": self.queued}
        state["backend_active"] = self.backend_active()
        payload = json.dumps(state).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def read_body(self):
        if self.command != "POST":
            return b""
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            chunks = []
            while True:
                size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                        pass
                    return b"".join(chunks)
                chunks.append(self.rfile.read(size))
                self.rfile.readline()
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    @staticmethod
    def query_text(params, body, content_type):
        for key, value in params:
            if key == "query":
                return value
        if content_type == "application/sparql-query":
            return body.decode("utf-8", "replace")
        if content_type == "application/x-www-form-urlencoded":
            for key, value in urllib.parse.parse_qsl(body.decode("utf-8", "replace")):
                if key == "query":
                    return value
        return None

    def send_service_description(self, start, request_bytes):
        host = self.headers.get("Host") or f"localhost:{self.server.server_port}"
        payload = SERVICE_DESCRIPTION.format(endpoint=f"http://{host}{self.path}").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/turtle; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)
        self.log_line(200, 0 if self.command == "HEAD" else len(payload), start, request_bytes, None, 0.0)

    def backend_target(self, path):
        """The request target at the backend: a request to the root goes to its endpoint path."""
        if not self.upstream_path:
            return path
        root, mark, query = path.partition("?")
        return (self.upstream_path if root in ("", "/") else root) + mark + query

    def forward(self, path, body, start, request_bytes, query, wait_ms):
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP}
        if self.command == "POST":
            headers["Content-Length"] = str(len(body))
        connection = http.client.HTTPConnection(*self.upstream, timeout=3600)
        try:
            connection.connect()
            # closed with a reset (linger 0): the connection leaves no port in TIME_WAIT
            connection.sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            connection.request(self.command, self.backend_target(path), body=body or None, headers=headers)
            response = connection.getresponse()
        except (OSError, http.client.HTTPException) as error:
            connection.close()
            self.send_text(502, f"SERVAL proxy: backend unreachable ({error})\n", start, request_bytes, query, wait_ms)
            return
        self.send_response(response.status, response.reason)
        for name, value in response.getheaders():
            if name.lower() not in HOP_BY_HOP:
                self.send_header(name, value)
        length = response.getheader("Content-Length")
        no_body = self.command == "HEAD" or response.status in (204, 304)
        chunked = length is None and not no_body
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
        elif length is not None:
            self.send_header("Content-Length", length)
        self.end_headers()
        sent = 0
        try:
            while not no_body and (data := response.read1(CHUNK)):
                self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data) if chunked else data)
                sent += len(data)
            if chunked:
                self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        finally:
            response.close()
            connection.close()
        self.log_line(response.status, sent, start, request_bytes, query, wait_ms, response.getheader("X-SQL-State") or "")

    def send_text(self, status, text, start, request_bytes, query, wait_ms):
        message = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(message)))
        self.end_headers()
        self.wfile.write(message)
        self.log_line(status, len(message), start, request_bytes, query, wait_ms)

    def log_line(self, status, response_bytes, start, request_bytes, query, wait_ms, sql_state=""):
        if not self.log_file:
            self.trace(status, response_bytes, start, query, wait_ms)
            return
        stamp = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="milliseconds")
        values = int(bool(query and VALUES.search(query)))
        line = (f"{stamp}\t{self.command}\t{self.path}\t{status}\t{response_bytes}\t"
                f"{(time.monotonic() - start) * 1000:.1f}\t{request_bytes}\t{values}\t{wait_ms:.1f}\t{sql_state}\n")
        with LOG_LOCK, open(self.log_file, "a") as file:
            file.write(line)
        self.trace(status, response_bytes, start, query, wait_ms)

    def trace(self, status, response_bytes, start, query, wait_ms):
        if not self.trace_file:
            return
        end = time.time()
        record = {"start": round(end - (time.monotonic() - start), 4), "end": round(end, 4),
                  "method": self.command, "member": getattr(self, "member", None),
                  "client": self.client_address[1], "status": status, "bytes": response_bytes,
                  "wait_ms": round(wait_ms, 1), "query": query}
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with TRACE_LOCK, open(self.trace_file, "a", encoding="utf-8") as file:
            file.write(line)

    def log_message(self, format, *args):
        pass  # requests are logged by log_line only


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 1024  # engines open hundreds of connections at once

    stopping = False

    def serve_forever(self, poll_interval=0.5):
        # Accept in a tight loop: the OS caps the accept queue (128 on macOS), and the default
        # select-based loop drains it too slowly for bursts of hundreds of connections.
        self.socket.settimeout(poll_interval)
        while not self.stopping:
            try:
                connection, address = self.socket.accept()
            except TimeoutError:
                continue
            except OSError:
                if self.stopping:
                    return
                continue
            threading.Thread(target=self.process_request_thread, args=(connection, address),
                             daemon=True).start()

    def shutdown(self):
        self.stopping = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], ConnectionError):
            return  # a client closed its connection, e.g., an engine stopped at a timeout
        super().handle_error(request, client_address)


def member_routes(graphs):
    """Path /<name>/sparql of each graph IRI: the name is the last path segment of the IRI, else
    its first host label (http://www.vendor3.fr/ -> vendor3), as in make_federation.py."""
    routes = {}
    for graph in graphs:
        g = re.sub(r"^https?://(www\.)?", "", graph)
        name = g.split("/", 1)[1].rstrip("/").rsplit("/", 1)[-1] if "/" in g.rstrip("/") else g.split(".")[0]
        path = "/" + re.sub(r"[^A-Za-z0-9_-]", "_", name) + "/sparql"
        if path in routes:
            raise ValueError(f"{graph} and {routes[path]} have the same path {path}")
        routes[path] = graph
    return routes


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=7003)
    parser.add_argument("--upstream", default="http://localhost:7001")
    parser.add_argument("--log", help="file receiving one line per request")
    parser.add_argument("--trace", help="JSON Lines file receiving each request with its full query text")
    parser.add_argument("--max-concurrent", type=int, default=0,
                        help="requests sent to the backend at once (0: no limit); match QLever's -j")
    parser.add_argument("--graphs", help="graph IRIs, one per line: serve each member also at /<name>/sparql")
    parser.add_argument("--backend-token", help="QLever access token (-a), to report its active queries in ?cmd=serval-status")
    parser.add_argument("--drop-abandoned", action="store_true",
                        help="do not send a queued request whose client seems to have closed its connection (status 499)")
    parser.add_argument("--ignore-clear-cache", action="store_true",
                        help="answer ?cmd=clear-cache without forwarding it (backend without result cache: Virtuoso)")
    parser.add_argument("--member-named-graph", action="store_true",
                        help="send a member's graph also as named-graph-uri, so that GRAPH <its graph> works inside SERVICE")
    args = parser.parse_args()
    upstream = urllib.parse.urlsplit(args.upstream)
    Proxy.upstream = (upstream.hostname, upstream.port or 80)
    Proxy.upstream_path = upstream.path.rstrip("/")
    Proxy.ignore_clear_cache = args.ignore_clear_cache
    Proxy.log_file = args.log
    Proxy.trace_file = args.trace
    Proxy.backend_token = args.backend_token
    Proxy.drop_abandoned = args.drop_abandoned
    Proxy.member_named_graph = args.member_named_graph
    if args.max_concurrent > 0:
        Proxy.slots = threading.BoundedSemaphore(args.max_concurrent)
    if args.graphs:
        with open(args.graphs) as file:
            Proxy.routes = member_routes(file.read().split())
    server = Server(("127.0.0.1", args.port), Proxy)
    cap = args.max_concurrent or "no"
    paths = f", {len(Proxy.routes)} member paths" if Proxy.routes else ""
    print(f"SERVAL proxy on http://127.0.0.1:{args.port}/ -> {args.upstream}, {cap} concurrency limit{paths}",
          file=sys.stderr)
    server.serve_forever()


if __name__ == "__main__":
    main()
