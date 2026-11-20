"""Send one small SELECT directly to the QLever endpoint of LargeRDFBench (port 7011, not through the proxy: nothing is
logged) with the Accept and Accept-Encoding headers that each engine sent to the dummy endpoint, and print what QLever
answers: media type, encoding, and body size."""
import json, sys, urllib.parse, urllib.request
seen = {}
for line in open(sys.argv[1]):
    r = json.loads(line)
    h = {k.lower(): v for k, v in r["headers"].items()}
    if r["query"] and r["engine"] not in seen and "COUNT" not in r["query"].upper():
        seen[r["engine"]] = (h.get("accept"), h.get("accept-encoding"))
q = urllib.parse.urlencode({"query": "SELECT ?s ?o WHERE { ?s <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> ?o } LIMIT 2000"})
for e, (acc, ae) in seen.items():
    headers = {"Accept": acc} if acc else {}
    if ae:
        headers["Accept-Encoding"] = ae
    with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:7011/?" + q, headers=headers), timeout=60) as resp:
        body = resp.read()
        print("%-14s %s %-40s encoding=%-6s bytes=%d" % (e, resp.status, resp.headers.get("Content-Type"),
                                                        resp.headers.get("Content-Encoding"), len(body)))
