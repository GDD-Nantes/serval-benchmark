#!/usr/bin/env python3
"""Write a HeFQUIN federation description, by default for FedShop200.

Each of the 200 members (vendor0-99, ratingsite0-99) is a named graph exposed as
a virtual SPARQL endpoint through the default-graph-uri protocol parameter. With a
member list (one endpoint URL per line, e.g., runs/members.txt), the members are
those URLs instead, named after their graph.

Usage: python3 make_federation.py <endpoint base URL> [members.txt] > federation.ttl
"""
import re
import sys

base = sys.argv[1] if len(sys.argv) > 1 else "https://10-54-2-226.gcp.glicid.fr/fedshop200/sparql"

print("PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>")
print("PREFIX fd:  <http://w3id.org/hefquin/feddesc#>")
print("PREFIX ex:  <http://example.org/>")
print()
if len(sys.argv) > 2:
    urls = open(sys.argv[2]).read().split()
    # name: last path segment of the graph IRI, else its first host label (http://www.vendor0.fr/ -> vendor0)
    graphs = [re.sub(r"^https?://(www\.)?", "", u.split("default-graph-uri=", 1)[-1]) for u in urls]
    names = [g.split("/", 1)[1].rstrip("/").rsplit("/", 1)[-1] if "/" in g.rstrip("/") else g.split(".")[0]
             for g in graphs]
    members = [(re.sub(r"[^A-Za-z0-9_-]", "_", n), u) for n, u in zip(names, urls)]
else:
    members = [(f"{kind}{i}", f"{base}?default-graph-uri=http://www.{kind}{i}.fr/")
               for kind in ("vendor", "ratingsite") for i in range(100)]
for name, url in members:
    print(f"ex:{name} a fd:RDFBasedFederationMember ;")
    print(f'    fd:serviceURI "{url}"^^xsd:anyURI ;')
    print("    fd:interface [ a fd:FixedEndpointInterface ;")
    print("                   fd:supportedProtocol fd:SPARQLProtocol ;")
    print(f'                   fd:endpointAddress "{url}"^^xsd:anyURI ] .')
