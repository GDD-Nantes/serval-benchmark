"""Acceptance test of a SERVAL endpoint, run before each campaign (exit code 0 iff both checks pass).

1. No added delay: 300 small calls on one persistent connection; none may take more than 35 ms. A proxy that
   leaves Nagle's algorithm on stalls about a quarter of them for 40 ms on Linux (delayed ACK; README.md).
2. No refused calls: 40,000 calls from 100 concurrent clients, each on a new connection; all must return
   status 200. A proxy whose backend connections end in TIME_WAIT exhausts the ephemeral ports (status 502).

The calls ask for the predicates of IRIs that do not exist, so that they cost the backend almost nothing.

Usage: python3 endpoint/check_endpoint.py PROXY_PORT GRAPH
       e.g. python3 endpoint/check_endpoint.py 7013 http://example.org/GeoNames
"""
import concurrent.futures
import http.client
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

STALL_MS, SMALL_CALLS, BURST_CALLS, CLIENTS = 35, 300, 40000, 100


def target(graph, i):
    query = f"SELECT ?p WHERE {{ <http://example.org/check{i}> ?p ?o }} LIMIT 1"
    return "/?" + urllib.parse.urlencode({"default-graph-uri": graph, "query": query})


def latency(port, graph):
    """Durations (ms) of small calls on one persistent connection."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    times = []
    for i in range(SMALL_CALLS):
        start = time.perf_counter()
        connection.request("GET", target(graph, i), headers={"Accept": "application/sparql-results+xml"})
        connection.getresponse().read()
        times.append((time.perf_counter() - start) * 1000)
    return sorted(times)


def call(port, graph, i):
    request = urllib.request.Request(f"http://localhost:{port}{target(graph, i)}",
                                     headers={"Accept": "application/sparql-results+json"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            response.read()
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except Exception as error:  # refused or reset connections, timeouts
        return type(error).__name__


def main():
    port, graph = int(sys.argv[1]), sys.argv[2]
    times = latency(port, graph)
    stalls = sum(t > STALL_MS for t in times)
    print(f"latency, persistent connection: p50 {times[len(times) // 2]:.1f} p90 {times[len(times) * 9 // 10]:.1f} "
          f"max {times[-1]:.1f} ms, {stalls} of {len(times)} above {STALL_MS} ms")
    start = time.time()
    with concurrent.futures.ThreadPoolExecutor(CLIENTS) as pool:
        statuses = Counter(pool.map(lambda i: call(port, graph, i), range(BURST_CALLS)))
    print(f"burst: {BURST_CALLS} calls, {CLIENTS} clients, {time.time() - start:.0f} s: {dict(statuses)}")
    sys.exit(0 if stalls == 0 and statuses == Counter({200: BURST_CALLS}) else 1)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main()
