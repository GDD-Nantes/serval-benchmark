# The client engines of SERVAL in one image, so that every engine runs in the same kind of container, with the same CPU
# and memory limits, and the experiments can be reproduced with the very same binaries. Built by engines/build.py, which
# compiles the HeFQUIN patch and Rdf4jRun from this repository and takes the releases from a directory (no download);
# the base image is the one of the SERVAL endpoint (QLever a96c6ce on Ubuntu 24.04), which provides bash and coreutils.
#   /opt/serval/jdk            Temurin JDK 21.0.13+9 (Jena, RDF4J, FedX, the modified FedX, HeFQUIN)
#   /opt/serval/node           Node.js 22.23.2 (Comunica)
#   /opt/serval/jena/lib       Apache Jena 6.2.0 (arq.query)
#   /opt/serval/rdf4j/lib      RDF4J and FedX 5.3.2
#   /opt/serval/runners/build  Rdf4jRun (engines/runners): runs RDF4J or FedX on one query
#   /opt/serval/hefquin        HeFQUIN 0.0.14 (release)
#   /opt/serval/hefquin-patch  the SERVAL patch of HeFQUIN (engines/hefquin-patch: launcher and patch jar)
#   /opt/serval/comunica-dev   Comunica, development version (commit 9b43a2c), with its node_modules
#   /opt/serval/fedx-custom    the modified FedX of the FeDivers experiments (custom-fedx.jar)
# The SPARQL servers used as clients (QLever, Virtuoso) run from their own images (scripts/clients.py).
FROM serval/qlever:a96c6ce
COPY jdk /opt/serval/jdk
COPY node /opt/serval/node
COPY jena /opt/serval/jena
COPY rdf4j /opt/serval/rdf4j
COPY runners /opt/serval/runners
COPY hefquin /opt/serval/hefquin
COPY hefquin-patch /opt/serval/hefquin-patch
COPY comunica-dev /opt/serval/comunica-dev
COPY fedx-custom /opt/serval/fedx-custom
# Some Docker clients inject an HTTP proxy into containers: the engines talk to the endpoint on localhost only.
ENV JAVA_HOME=/opt/serval/jdk \
    PATH=/opt/serval/jdk/bin:/opt/serval/node/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    HEFQUIN_HOME=/opt/serval/hefquin/HeFQUIN-0.0.14 \
    HTTP_PROXY= http_proxy= HTTPS_PROXY= https_proxy= NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1
USER 1000:1000
ENTRYPOINT []
CMD ["bash"]
