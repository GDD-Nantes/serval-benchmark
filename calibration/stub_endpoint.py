#!/usr/bin/env python3
"""Stub SPARQL endpoint of the calibration (calibration/README.md), in place of QLever behind the SERVAL proxy.

Every query carries its own instructions as its first line, `#calib {json}`: the stub waits delay_ms, then answers
with the given status and a body of exactly `size` bytes, sent with Content-Length or, with "chunked", in chunks of
1 MiB separated by chunk_sleep_ms; with "deflate", and when the request accepts it, the body is compressed (zlib, the
HTTP "deflate" coding), as QLever does. It also answers the commands that the harness and the proxy send to QLever:
?cmd=clear-cache, and ?cmd=dump-active-queries (the queries being answered, for the proxy's idle status).

Usage: stub_endpoint.py PORT
"""
import binascii
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PIECE = 1 << 20
LOCK = threading.Lock()
ACTIVE = [0]


def body(size, status):
    """A body of exactly `size` bytes: SPARQL JSON results padded with random hexadecimal digits (which compress about
    as well as real results), or a plain-text error."""
    head, tail = ((b'{"head":{"vars":["x"]},"results":{"bindings":[]},"pad":"', b'"}') if status == 200
                  else (b"stub error: ", b"\n"))
    n = max(0, size - len(head) - len(tail))
    return (head + binascii.hexlify(os.urandom(n // 2 + 1))[:n] + tail)[:size]


class Stub(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def do_GET(self):
        self.answer()

    def do_POST(self):
        self.answer()

    def reply(self, status, payload, ctype):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def answer(self):
        self.close_connection = True
        url = urllib.parse.urlsplit(self.path)
        params = urllib.parse.parse_qsl(url.query, keep_blank_values=True)
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if self.command == "POST" else b""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype == "application/x-www-form-urlencoded":
            params += urllib.parse.parse_qsl(data.decode("utf-8"), keep_blank_values=True)
        p = dict(params)
        if p.get("cmd") == "clear-cache":
            return self.reply(200, b'{"cleared":true}', "application/json")
        if p.get("cmd") == "dump-active-queries":
            return self.reply(200, json.dumps(["calibration"] * ACTIVE[0]).encode(), "application/json")
        query = p.get("query") or (data.decode("utf-8") if ctype == "application/sparql-query" else "")
        m = re.match(r"#calib (\{.*\})", query)
        if not m:
            return self.reply(400, b"stub: no #calib line\n", "text/plain")
        d = json.loads(m.group(1))
        with LOCK:
            ACTIVE[0] += 1
        try:
            time.sleep(d["delay_ms"] / 1000)
            payload = body(d["size"], d["status"])
            self.send_response(d["status"])
            self.send_header("Content-Type", "application/sparql-results+json" if d["status"] == 200 else "text/plain")
            if d.get("deflate") and "deflate" in (self.headers.get("Accept-Encoding") or ""):
                payload = zlib.compress(payload)
                self.send_header("Content-Encoding", "deflate")
            if d.get("chunked"):
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                for i in range(0, len(payload), PIECE):
                    piece = payload[i:i + PIECE]
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
                    time.sleep(d.get("chunk_sleep_ms", 0) / 1000)
                self.wfile.write(b"0\r\n\r\n")
            else:
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with LOCK:
                ACTIVE[0] -= 1

    def log_message(self, format, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 1024


if __name__ == "__main__":
    Server(("127.0.0.1", int(sys.argv[1])), Stub).serve_forever()
