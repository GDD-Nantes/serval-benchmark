#!/usr/bin/env python3
"""Tests of serval_proxy.py against a fake SPARQL backend (no QLever needed).

Usage: python3 -m unittest endpoint/test_serval_proxy.py
"""
import concurrent.futures
import http.client
import json
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import serval_proxy


class FakeBackend(BaseHTTPRequestHandler):
    """Echoes what it received; streams without Content-Length when the path is /chunked,
    answers after 0.2 s when the path is /slow, recording how many requests it serves at once, and
    signals partial answers as Virtuoso does (X-SQL-State: S1TAT) when the path is /partial. It records
    the client port of each request path, and the client ports of the connections the client reset."""
    protocol_version = "HTTP/1.1"
    lock = threading.Lock()
    active = peak = 0
    ports = {}
    reset_ports = set()

    def handle(self):
        try:
            super().handle()
        except ConnectionResetError:
            with FakeBackend.lock:
                FakeBackend.reset_ports.add(self.client_address[1])

    def do_GET(self):
        self.echo(b"")

    def do_POST(self):
        self.echo(self.rfile.read(int(self.headers.get("Content-Length") or 0)))

    def echo(self, body):
        FakeBackend.ports[self.path] = self.client_address[1]
        if self.path.startswith("/slow"):
            with FakeBackend.lock:
                FakeBackend.active += 1
                FakeBackend.peak = max(FakeBackend.peak, FakeBackend.active)
            time.sleep(0.2)
            with FakeBackend.lock:
                FakeBackend.active -= 1
        lengths = [v for k, v in self.headers.items() if k.lower() == "content-length"]
        payload = json.dumps({"method": self.command, "path": self.path, "body": body.decode(),
                              "content_type": self.headers.get("Content-Type"),
                              "content_lengths": lengths}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        if self.path.startswith("/partial"):
            self.send_header("X-SQL-State", "S1TAT")
        if self.path.startswith("/chunked"):
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for i in range(0, len(payload), 7):
                part = payload[i:i + 7]
                self.wfile.write(b"%x\r\n%s\r\n" % (len(part), part))
            self.wfile.write(b"0\r\n\r\n")
        else:
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    def log_message(self, *args):
        pass


class BackendServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 1024


def serve(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class ProxyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = serve(BackendServer(("127.0.0.1", 0), FakeBackend))
        cls.log = tempfile.NamedTemporaryFile(suffix=".log", delete=False).name
        serval_proxy.Proxy.upstream = ("127.0.0.1", cls.backend.server_port)
        serval_proxy.Proxy.log_file = cls.log
        cls.proxy = serve(serval_proxy.Server(("127.0.0.1", 0), serval_proxy.Proxy))
        cls.port = cls.proxy.server_port

    @classmethod
    def tearDownClass(cls):
        cls.proxy.shutdown()
        cls.backend.shutdown()

    def request(self, method, path, body=None, headers=None):
        self.logged_before = len(self.log_lines())
        self.last_request = (method, path)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response, data

    def log_lines(self):
        with open(self.log) as file:
            return [line.split("\t") for line in file.read().splitlines()]

    def wait_log_lines(self, count, timeout=5):
        # The proxy logs a request once its response is sent, so the line may come after the client
        # has read the response.
        deadline = time.monotonic() + timeout
        while len(self.log_lines()) < count and time.monotonic() < deadline:
            time.sleep(0.01)
        return self.log_lines()

    def last_log_line(self, timeout=5):
        """The log line of the last request sent with request(). Lines are matched on method and
        path, since the line of an earlier request may be written after this request started."""
        method, path = self.last_request
        deadline = time.monotonic() + timeout
        while True:
            for line in self.log_lines()[self.logged_before:]:
                if (line[1], line[2]) == (method, path):
                    return line
            if time.monotonic() > deadline:
                self.fail(f"no log line for {method} {path}")
            time.sleep(0.01)

    def test_bare_get_returns_service_description(self):
        path = "/?default-graph-uri=http://www.vendor3.fr/"
        response, data = self.request("GET", path)
        self.assertEqual(response.status, 200)
        self.assertIn("text/turtle", response.getheader("Content-Type"))
        self.assertIn(f"sd:endpoint <http://127.0.0.1:{self.port}{path}>", data.decode())
        line = self.last_log_line()
        self.assertEqual(len(line), 10)
        self.assertEqual((line[1], line[2], line[3], line[4]), ("GET", path, "200", str(len(data))))

    def test_bare_head_has_no_body(self):
        response, data = self.request("HEAD", "/?default-graph-uri=http://www.vendor3.fr/")
        self.assertEqual((response.status, data), (200, b""))

    def test_get_query_is_forwarded_unchanged(self):
        query = urllib.parse.quote("SELECT * WHERE { VALUES ?x { 1 } }")
        path = f"/?default-graph-uri=http://www.vendor3.fr/&query={query}"
        _, data = self.request("GET", path)
        self.assertEqual(json.loads(data)["path"], path)
        self.assertEqual(self.last_log_line()[7], "1")

    def test_form_post_moves_url_parameters_into_body(self):
        body = urllib.parse.urlencode({"query": "ASK {}"})
        _, data = self.request("POST", "/?default-graph-uri=http://www.vendor3.fr/", body,
                               {"content-type": "application/x-www-form-urlencoded",
                                "content-length": str(len(body))})
        echo = json.loads(data)
        self.assertEqual(echo["path"], "/")
        self.assertEqual(dict(urllib.parse.parse_qsl(echo["body"])),
                         {"default-graph-uri": "http://www.vendor3.fr/", "query": "ASK {}"})
        # One Content-Length only, even if the client sent a lower-case one.
        self.assertEqual(echo["content_lengths"], [str(len(echo["body"]))])
        line = self.last_log_line()
        self.assertEqual((line[6], line[7]), (str(len("/?default-graph-uri=http://www.vendor3.fr/") + len(body)), "0"))

    def test_sparql_query_post_keeps_url_parameters(self):
        _, data = self.request("POST", "/?default-graph-uri=http://www.vendor3.fr/", "ASK {}",
                               {"Content-Type": "application/sparql-query"})
        echo = json.loads(data)
        self.assertEqual((echo["path"], echo["body"]), ("/?default-graph-uri=http://www.vendor3.fr/", "ASK {}"))

    def test_chunked_backend_response_is_streamed_whole(self):
        _, data = self.request("GET", "/chunked?query=ASK%20%7B%7D")
        self.assertEqual(json.loads(data)["path"], "/chunked?query=ASK%20%7B%7D")
        self.assertEqual(self.last_log_line()[4], str(len(data)))

    def test_clear_cache_command_is_forwarded(self):
        _, data = self.request("GET", "/?cmd=clear-cache")
        self.assertEqual(json.loads(data)["path"], "/?cmd=clear-cache")

    def test_clear_cache_command_is_answered_when_ignored(self):
        serval_proxy.Proxy.ignore_clear_cache = True
        try:
            response, data = self.request("GET", "/?cmd=clear-cache")
        finally:
            serval_proxy.Proxy.ignore_clear_cache = False
        self.assertEqual((response.status, data), (200, b"SERVAL proxy: the backend has no cache to clear\n"))

    def test_root_requests_go_to_the_backend_endpoint_path(self):
        serval_proxy.Proxy.upstream_path = "/sparql"
        try:
            _, get = self.request("GET", "/?default-graph-uri=http://www.vendor3.fr/&query=ASK%20%7B%7D")
            body = urllib.parse.urlencode({"query": "ASK {}"})
            _, form = self.request("POST", "/?default-graph-uri=http://www.vendor3.fr/", body,
                                   {"Content-Type": "application/x-www-form-urlencoded"})
            _, routed = self.with_routes("POST", "/vendor3/sparql", "ASK {}", {"Content-Type": "application/sparql-query"})
        finally:
            serval_proxy.Proxy.upstream_path = ""
        self.assertEqual(json.loads(get)["path"], "/sparql?default-graph-uri=http://www.vendor3.fr/&query=ASK%20%7B%7D")
        self.assertEqual(json.loads(form)["path"], "/sparql")
        self.assertEqual(json.loads(routed)["path"], "/sparql?default-graph-uri=http%3A%2F%2Fwww.vendor3.fr%2F")

    def test_backend_sql_state_is_logged(self):
        self.request("GET", "/partial?query=ASK%20%7B%7D")
        self.assertEqual(self.last_log_line()[9], "S1TAT")
        self.request("GET", "/?query=ASK%20%7B%7D")
        self.assertEqual(self.last_log_line()[9], "")

    def test_one_backend_connection_per_request_closed_with_a_reset(self):
        # a reset leaves no port in TIME_WAIT (serval_proxy.py docstring)
        paths = [f"/?query=ASK%20%7B%7D%23reset{i}" for i in range(20)]
        for path in paths:
            response, _ = self.request("GET", path)
            self.assertEqual(response.status, 200)
        ports = {FakeBackend.ports[path] for path in paths}
        deadline = time.monotonic() + 5
        while not ports <= FakeBackend.reset_ports and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(ports), 20)
        self.assertLessEqual(ports, FakeBackend.reset_ports)

    def test_no_delayed_ack_stall_on_a_persistent_client_connection(self):
        # With Nagle's algorithm on, the final chunk waited for the client's delayed ACK (up to 40 ms)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        times = []
        for i in range(60):
            start = time.monotonic()
            connection.request("GET", f"/chunked?query=ASK%20%7B%7D%23{i}")
            response = connection.getresponse()
            response.read()
            times.append(time.monotonic() - start)
        connection.close()
        self.assertLess(sorted(times)[-3], 0.030, f"slowest calls: {sorted(times)[-5:]}")

    def test_member_routes_names(self):
        routes = serval_proxy.member_routes(["http://www.vendor3.fr/", "http://www.ratingsite12.fr/",
                                             "http://example.org/DBPedia-Subset"])
        self.assertEqual(routes, {"/vendor3/sparql": "http://www.vendor3.fr/",
                                  "/ratingsite12/sparql": "http://www.ratingsite12.fr/",
                                  "/DBPedia-Subset/sparql": "http://example.org/DBPedia-Subset"})
        with self.assertRaises(ValueError):
            serval_proxy.member_routes(["http://www.vendor3.fr/", "http://example.org/vendor3"])

    def with_routes(self, method, path, body=None, headers=None):
        serval_proxy.Proxy.routes = serval_proxy.member_routes(["http://www.vendor3.fr/"])
        try:
            return self.request(method, path, body, headers)
        finally:
            serval_proxy.Proxy.routes = None

    def with_named_graph(self, method, path, body=None, headers=None, routes=False):
        serval_proxy.Proxy.member_named_graph = True
        try:
            return (self.with_routes if routes else self.request)(method, path, body, headers)
        finally:
            serval_proxy.Proxy.member_named_graph = False

    def test_member_named_graph_get(self):
        query = urllib.parse.quote("SELECT * WHERE { GRAPH ?g { ?s ?p ?o } }")
        _, data = self.with_named_graph("GET", f"/?default-graph-uri=http://www.vendor3.fr/&query={query}")
        backend = urllib.parse.urlsplit(json.loads(data)["path"])
        self.assertEqual(urllib.parse.parse_qsl(backend.query),
                         [("default-graph-uri", "http://www.vendor3.fr/"), ("query", "SELECT * WHERE { GRAPH ?g { ?s ?p ?o } }"),
                          ("named-graph-uri", "http://www.vendor3.fr/")])

    def test_member_named_graph_form_post_with_url_parameters(self):
        body = urllib.parse.urlencode({"query": "ASK {}"})
        _, data = self.with_named_graph("POST", "/?default-graph-uri=http://www.vendor3.fr/", body,
                                        {"content-type": "application/x-www-form-urlencoded"})
        echo = json.loads(data)
        self.assertEqual(echo["path"], "/")
        self.assertEqual(dict(urllib.parse.parse_qsl(echo["body"])),
                         {"default-graph-uri": "http://www.vendor3.fr/", "named-graph-uri": "http://www.vendor3.fr/",
                          "query": "ASK {}"})

    def test_member_named_graph_form_post_with_body_parameters(self):
        body = urllib.parse.urlencode({"default-graph-uri": "http://www.vendor3.fr/", "query": "ASK {}"})
        _, data = self.with_named_graph("POST", "/", body, {"content-type": "application/x-www-form-urlencoded"})
        echo = json.loads(data)
        self.assertEqual(urllib.parse.parse_qsl(echo["body"]),
                         [("default-graph-uri", "http://www.vendor3.fr/"), ("query", "ASK {}"),
                          ("named-graph-uri", "http://www.vendor3.fr/")])

    def test_member_named_graph_sparql_query_post_and_member_path(self):
        _, data = self.with_named_graph("POST", "/?default-graph-uri=http://www.vendor3.fr/", "ASK {}",
                                        {"Content-Type": "application/sparql-query"})
        echo = json.loads(data)
        self.assertEqual(urllib.parse.parse_qsl(urllib.parse.urlsplit(echo["path"]).query),
                         [("default-graph-uri", "http://www.vendor3.fr/"), ("named-graph-uri", "http://www.vendor3.fr/")])
        _, data = self.with_named_graph("POST", "/vendor3/sparql", "ASK {}", {"Content-Type": "application/sparql-query"},
                                        routes=True)
        echo = json.loads(data)
        self.assertEqual(urllib.parse.parse_qsl(urllib.parse.urlsplit(echo["path"]).query),
                         [("default-graph-uri", "http://www.vendor3.fr/"), ("named-graph-uri", "http://www.vendor3.fr/")])

    def test_member_named_graph_keeps_an_explicit_named_graph_and_root_requests(self):
        query = urllib.parse.quote("ASK {}")
        path = f"/?default-graph-uri=http://www.vendor3.fr/&named-graph-uri=http://other/&query={query}"
        _, data = self.with_named_graph("GET", path)
        self.assertEqual(json.loads(data)["path"], path)
        _, data = self.with_named_graph("GET", f"/?query={query}")  # no member: unchanged
        self.assertEqual(json.loads(data)["path"], f"/?query={query}")

    def test_member_path_get_query_gets_its_graph(self):
        query = urllib.parse.quote("SELECT * WHERE { VALUES ?x { 1 } }")
        _, data = self.with_routes("GET", f"/vendor3/sparql?query={query}")
        backend = urllib.parse.urlsplit(json.loads(data)["path"])
        self.assertEqual(backend.path, "/")
        self.assertEqual(urllib.parse.parse_qsl(backend.query),
                         [("default-graph-uri", "http://www.vendor3.fr/"), ("query", "SELECT * WHERE { VALUES ?x { 1 } }")])
        line = self.last_log_line()
        self.assertEqual((line[2], line[3], line[7]), (f"/vendor3/sparql?query={query}", "200", "1"))

    def test_member_path_sparql_query_post(self):
        _, data = self.with_routes("POST", "/vendor3/sparql", "ASK {}", {"Content-Type": "application/sparql-query"})
        echo = json.loads(data)
        self.assertEqual(echo["path"], "/?default-graph-uri=http%3A%2F%2Fwww.vendor3.fr%2F")
        self.assertEqual(echo["body"], "ASK {}")

    def test_member_path_form_post(self):
        body = urllib.parse.urlencode({"query": "ASK {}"})
        _, data = self.with_routes("POST", "/vendor3/sparql", body,
                                   {"Content-Type": "application/x-www-form-urlencoded"})
        echo = json.loads(data)
        self.assertEqual(echo["path"], "/")
        self.assertEqual(dict(urllib.parse.parse_qsl(echo["body"])),
                         {"default-graph-uri": "http://www.vendor3.fr/", "query": "ASK {}"})

    def test_member_path_bare_get_returns_its_service_description(self):
        response, data = self.with_routes("GET", "/vendor3/sparql")
        self.assertEqual(response.status, 200)
        self.assertIn(f"sd:endpoint <http://127.0.0.1:{self.port}/vendor3/sparql>", data.decode())

    def test_unknown_path_gets_404_when_member_paths_are_served(self):
        response, data = self.with_routes("GET", "/vendor9/sparql?query=ASK%20%7B%7D")
        self.assertEqual(response.status, 404)
        self.assertIn(b"no member endpoint at /vendor9/sparql", data)
        self.assertEqual(self.last_log_line()[3], "404")

    def test_root_requests_unchanged_when_member_paths_are_served(self):
        path = "/?default-graph-uri=http://www.vendor3.fr/&query=ASK%20%7B%7D"
        _, data = self.with_routes("GET", path)
        self.assertEqual(json.loads(data)["path"], path)

    def test_many_concurrent_requests(self):
        def one(i):
            query = urllib.parse.quote(f"SELECT * WHERE {{ ?s ?p {i} }}")
            response, data = self.request("GET", f"/?query={query}")
            self.assertEqual(response.status, 200, data[:200])
            return json.loads(data)["path"]
        with concurrent.futures.ThreadPoolExecutor(100) as pool:  # below the OS accept-queue cap (128 on macOS)
            paths = list(pool.map(one, range(600)))
        self.assertEqual(len(set(paths)), 600)

    def test_max_concurrent_caps_backend_and_queues_the_rest(self):
        serval_proxy.Proxy.slots = threading.BoundedSemaphore(4)
        FakeBackend.peak = 0
        logged_before = len(self.log_lines())
        try:
            def one(i):
                return self.request("GET", f"/slow?query=ASK%20%7B%7D%23{i}")[0].status
            with concurrent.futures.ThreadPoolExecutor(20) as pool:
                statuses = list(pool.map(one, range(20)))
        finally:
            serval_proxy.Proxy.slots = None
        self.assertEqual(statuses, [200] * 20)
        self.assertEqual(FakeBackend.peak, 4)
        # wait for the 20 lines of these requests (lines of an earlier test may still be written)
        deadline = time.monotonic() + 5
        while True:
            waits = [float(l[8]) for l in self.log_lines()[logged_before:] if l[2].startswith("/slow?query=ASK")]
            if len(waits) >= 20 or time.monotonic() > deadline:
                break
            time.sleep(0.01)
        self.assertEqual(len(waits), 20)
        self.assertGreater(max(waits), 500)  # the last ones waited for about four rounds of 0.2 s


    def test_status_reports_idle_proxy_and_is_not_logged(self):
        response, data = self.request("GET", "/?cmd=serval-status")
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(data), {"in_progress": 0, "queued": 0, "backend_active": None})
        time.sleep(0.1)
        self.assertFalse([l for l in self.log_lines() if "serval-status" in l[2]])

    def test_queued_request_of_a_gone_client_is_not_sent(self):
        import socket
        serval_proxy.Proxy.slots = threading.BoundedSemaphore(1)
        serval_proxy.Proxy.drop_abandoned = True
        try:
            # occupy the only slot for 0.2 s
            busy = threading.Thread(target=self.request, args=("GET", "/slow?query=ASK%20%7B%7D%23busy"))
            busy.start()
            time.sleep(0.05)
            # a second request waits for the slot; its client goes away before it gets one
            client = socket.create_connection(("127.0.0.1", self.port))
            client.sendall(b"GET /slow?query=ASK%20%7B%7D%23gone HTTP/1.1\r\nHost: x\r\n\r\n")
            time.sleep(0.05)
            status = json.loads(self.request("GET", "/?cmd=serval-status")[1])
            self.assertEqual((status["in_progress"], status["queued"]), (1, 1))
            client.close()
            busy.join()
            time.sleep(0.3)
        finally:
            serval_proxy.Proxy.slots = None
            serval_proxy.Proxy.drop_abandoned = False
        self.assertNotIn("/slow?query=ASK%20%7B%7D%23gone", FakeBackend.ports)
        lines = [l for l in self.log_lines() if l[2] == "/slow?query=ASK%20%7B%7D%23gone"]
        self.assertEqual([l[3] for l in lines], ["499"])
        status = json.loads(self.request("GET", "/?cmd=serval-status")[1])
        self.assertEqual((status["in_progress"], status["queued"]), (0, 0))

    def test_trace_records_full_query_member_and_times(self):
        trace = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False).name
        serval_proxy.Proxy.trace_file = trace
        try:
            query = "SELECT * WHERE { ?s ?p ?o } LIMIT 1"
            before = time.time()
            self.request("POST", "/?default-graph-uri=http://www.vendor3.fr/", urllib.parse.urlencode({"query": query}),
                         {"Content-Type": "application/x-www-form-urlencoded"})
            self.with_routes("POST", "/vendor3/sparql", "ASK {}", {"Content-Type": "application/sparql-query"})
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                with open(trace) as file:
                    records = [json.loads(line) for line in file]
                if len(records) >= 2:
                    break
                time.sleep(0.01)
        finally:
            serval_proxy.Proxy.trace_file = None
        by_query = {r["query"]: r for r in records}
        first, second = by_query[query], by_query["ASK {}"]
        self.assertEqual((first["method"], first["member"], first["status"]), ("POST", "http://www.vendor3.fr/", 200))
        self.assertEqual(second["member"], "http://www.vendor3.fr/")
        self.assertTrue(before - 0.01 <= first["start"] <= first["end"] <= time.time())
        self.assertGreater(first["bytes"], 0)
        self.assertIsInstance(first["client"], int)


if __name__ == "__main__":
    unittest.main()
