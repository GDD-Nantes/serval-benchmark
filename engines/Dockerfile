# The client engines of SERVAL in one image, so that every engine runs in the same kind of container, with the same CPU
# and memory limits. Everything is fetched from its publisher, at a fixed version, and checked against the checksum
# that the publisher gives (Maven: the checksums of Maven Central, --strict-checksums); the HeFQUIN patch and Rdf4jRun
# are compiled from this repository. Build: python3 engines/build.py (or docker build engines/). The image of the
# experiments, serval/engines:2026-11-12, was built from local copies of the same files; engines/compare_images.py
# compares an image built from this file with it, file by file (engines/README.md).
#   /opt/serval/jdk            Temurin JDK 21.0.13+9 (Jena, RDF4J, FedX, the modified FedX, HeFQUIN)
#   /opt/serval/node           Node.js 22.23.2 (Comunica)
#   /opt/serval/jena/lib       Apache Jena 6.2.0 (arq.query), from Maven Central (engines/maven/jena/pom.xml)
#   /opt/serval/rdf4j/lib      RDF4J and FedX 5.3.2, from Maven Central (engines/maven/rdf4j/pom.xml)
#   /opt/serval/runners/build  Rdf4jRun (engines/runners): runs RDF4J or FedX on one query
#   /opt/serval/hefquin        HeFQUIN 0.0.14 (release)
#   /opt/serval/hefquin-patch  the SERVAL patch of HeFQUIN (engines/hefquin-patch: launcher and patch jar)
#   /opt/serval/comunica-dev   Comunica, development version (git commit 9b43a2c), built, with its node_modules
#   /opt/serval/fedx-custom    the modified FedX of the FeDivers experiments (custom-fedx.jar, git commit 2821adb)
# The base image is the one of the SERVAL endpoint (QLever a96c6ce on Ubuntu 24.04), which provides bash, coreutils
# and Python. The SPARQL servers used as clients (QLever, Virtuoso) run from their own images (scripts/clients.py).
# The downloads go through the proxy of the build environment, if any (HTTP_PROXY, HTTPS_PROXY).
ARG BASE=adfreiburg/qlever@sha256:cdb1516dae4d09ec40d07a22a6e16a8f56e582149d3ab9d2f6ebe9ca7b6bc796

# 1. Releases, each checked against its published checksum
FROM ${BASE} AS download
USER root
WORKDIR /dl
# https://adoptium.net, checksum: the .sha256.txt of the release
ARG JDK_URL=https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13%2B9/OpenJDK21U-jdk_x64_linux_hotspot_21.0.13_9.tar.gz
ARG JDK_SHA256=d7f5d5cf865a2902b70ff549b97586a7d3f234e016f041ab447ea740c7d66d1c
# https://nodejs.org, checksum: SHASUMS256.txt of the release
ARG NODE_URL=https://nodejs.org/dist/v22.23.2/node-v22.23.2-linux-x64.tar.gz
ARG NODE_SHA256=b294a556e639d64338823920e5866c21c02741742d2e1529ee1a225c1ec9252a
# Apache Maven, used only to fetch Jena and RDF4J; checksum: the .sha512 of the Apache archive
ARG MAVEN_URL=https://archive.apache.org/dist/maven/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.tar.gz
ARG MAVEN_SHA512=a555254d6b53d267965a3404ecb14e53c3827c09c3b94b5678835887ab404556bfaf78dcfe03ba76fa2508649dca8531c74bca4d5846513522404d48e8c4ac8b
# HeFQUIN release asset; checksum: the digest that GitHub gives for the asset
ARG HEFQUIN_URL=https://github.com/LiUSemWeb/HeFQUIN/releases/download/0.0.14/HeFQUIN-0.0.14.zip
ARG HEFQUIN_SHA256=c5b9f5c3935da90e80467cc149f49d6cebd5edbb26fbecd4ae0acb999a960024
# jars/custom-fedx.jar of github.com/GDD-Nantes/fedivers-experiments (Git LFS); checksum: the oid of its LFS pointer
ARG FEDX_MODIFIED_URL=https://media.githubusercontent.com/media/GDD-Nantes/fedivers-experiments/2821adb474fa1aebab445e4dc66115622d641525/jars/custom-fedx.jar
ARG FEDX_MODIFIED_SHA256=cdddca5c3372f2f12bd5c2d84bf823388f7a53704de70688f0a02d8d2bc61b8a
RUN set -eu; \
    get() { curl -fsSL --retry 3 -o "$1" "$2"; echo "$3  $1" | "sha$4sum" -c -; }; \
    get jdk.tar.gz "$JDK_URL" "$JDK_SHA256" 256; \
    get node.tar.gz "$NODE_URL" "$NODE_SHA256" 256; \
    get maven.tar.gz "$MAVEN_URL" "$MAVEN_SHA512" 512; \
    get HeFQUIN-0.0.14.zip "$HEFQUIN_URL" "$HEFQUIN_SHA256" 256; \
    get custom-fedx.jar "$FEDX_MODIFIED_URL" "$FEDX_MODIFIED_SHA256" 256; \
    for x in jdk node maven; do mkdir "$x"; tar -xzf "$x.tar.gz" -C "$x" --strip-components=1; rm "$x.tar.gz"; done; \
    mkdir hefquin; unzip -q HeFQUIN-0.0.14.zip -d hefquin; rm HeFQUIN-0.0.14.zip
ENV JAVA_HOME=/dl/jdk PATH=/dl/jdk/bin:/dl/node/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# 2. Jena and RDF4J with their dependencies, from Maven Central (the checksums of each file checked)
FROM download AS maven
COPY maven /m
RUN set -eu; \
    proxies=""; \
    for scheme in http https; do \
      if [ "$scheme" = http ]; then p="${http_proxy:-${HTTP_PROXY:-}}"; else p="${https_proxy:-${HTTPS_PROXY:-}}"; fi; \
      [ -n "$p" ] || continue; hp="${p#*://}"; hp="${hp%%/*}"; hp="${hp##*@}"; \
      proxies="$proxies<proxy><id>$scheme</id><active>true</active><protocol>$scheme</protocol><host>${hp%:*}</host><port>${hp##*:}</port><nonProxyHosts>localhost</nonProxyHosts></proxy>"; \
    done; \
    echo "<settings><proxies>$proxies</proxies></settings>" > /m/settings.xml; \
    for x in jena rdf4j; do \
      /dl/maven/bin/mvn -B -q --strict-checksums -s /m/settings.xml -Dmaven.repo.local=/m/repository -f "/m/$x/pom.xml" \
        org.apache.maven.plugins:maven-dependency-plugin:3.7.0:copy-dependencies -DoutputDirectory="/m/$x/lib"; \
    done

# 3. Rdf4jRun and the HeFQUIN patch, compiled from this repository
FROM download AS compile
COPY --from=maven /m/rdf4j/lib /m/rdf4j/lib
COPY runners/Rdf4jRun.java /src/runners/Rdf4jRun.java
COPY hefquin-patch /src/hefquin-patch
RUN set -eu; \
    javac --release 21 -nowarn -cp "/m/rdf4j/lib/*" -d /out/runners/build /src/runners/Rdf4jRun.java; \
    mkdir -p /tmp/classes /out/hefquin-patch; \
    javac --release 21 -nowarn -cp /dl/hefquin/HeFQUIN-0.0.14/libs/hefquin-cli-0.0.14.jar -d /tmp/classes \
      $(find /src/hefquin-patch/src -name '*.java' | sort); \
    jar --create --date=2026-11-12T00:00:00Z --file /out/hefquin-patch/hefquin-serval-patch.jar -C /tmp/classes .; \
    cp /src/hefquin-patch/hefquin-patched /out/hefquin-patch/hefquin-patched

# 4. Comunica at its git commit, installed and built with the lock file of that commit (yarn 1.22.22, its packageManager);
# g++ and make build the optional native modules of its development tools (cpu-features and ssh2, under dockerode), as
# on the machine of the experiments
FROM download AS comunica
ARG COMUNICA_REPOSITORY=https://github.com/comunica/comunica.git
ARG COMUNICA_COMMIT=9b43a2cf9d69ba04a2d751e53fb99ab29227ece6
RUN set -eu; \
    apt-get update -qq; apt-get install -y -qq --no-install-recommends git ca-certificates g++ make >/dev/null; \
    npm install -g --no-fund --no-audit --loglevel=error yarn@1.22.22; \
    git init -q /opt/serval/comunica-dev; cd /opt/serval/comunica-dev; \
    git remote add origin "$COMUNICA_REPOSITORY"; git fetch -q --depth 1 origin "$COMUNICA_COMMIT"; \
    git checkout -q FETCH_HEAD; test "$(git rev-parse HEAD)" = "$COMUNICA_COMMIT"; \
    yarn install --frozen-lockfile --non-interactive --silent; \
    yarn cache clean --silent; \
    test -z "$(git status --porcelain --untracked-files=no)"

# 5. The image
FROM ${BASE}
COPY --from=download /dl/jdk /opt/serval/jdk
COPY --from=download /dl/node /opt/serval/node
COPY --from=maven /m/jena/lib /opt/serval/jena/lib
COPY --from=maven /m/rdf4j/lib /opt/serval/rdf4j/lib
COPY --from=compile /out/runners /opt/serval/runners
COPY --from=download /dl/hefquin /opt/serval/hefquin
COPY --from=compile /out/hefquin-patch /opt/serval/hefquin-patch
COPY --from=comunica /opt/serval/comunica-dev /opt/serval/comunica-dev
COPY --from=download /dl/custom-fedx.jar /opt/serval/fedx-custom/custom-fedx.jar
# Some Docker clients inject an HTTP proxy into containers: the engines talk to the endpoint on localhost only.
ENV JAVA_HOME=/opt/serval/jdk \
    PATH=/opt/serval/jdk/bin:/opt/serval/node/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    HEFQUIN_HOME=/opt/serval/hefquin/HeFQUIN-0.0.14 \
    HTTP_PROXY= http_proxy= HTTPS_PROXY= https_proxy= NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1
USER 1000:1000
ENTRYPOINT []
CMD ["bash"]
