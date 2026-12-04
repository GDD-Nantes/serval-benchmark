# The client engines of SERVAL in one image, so that every engine runs in the same kind of container, with the same CPU
# and memory limits. Everything is fetched from its publisher, at a fixed version, and checked against the checksum
# that the publisher gives (Maven: the checksums of Maven Central, --strict-checksums); Rdf4jRun is compiled from this
# repository. Build: python3 engines/build.py (or docker build engines/).
# Every engine and runtime is the latest release on the freeze date, 2026-12-01 (rule of 2026-12-01: no development
# versions); the only exception is the modified FedX, which has no release. The image of the campaign of 2026-11,
# serval/engines:2026-11-12, had Temurin 21.0.13, Node.js 22.23.2, Jena 6.2.0, RDF4J 5.3.2, Comunica at git 9b43a2c and
# QLever a96c6ce as base (results/SETUP.md); engines/compare_images.py compares two images file by file.
#   /opt/serval/jdk            Temurin JDK 25.0.5.1+2, the latest LTS (Jena, RDF4J, FedX, the modified FedX, HeFQUIN;
#                              RDF4J 6 requires Java 25)
#   /opt/serval/node           Node.js 26.14.0, the latest LTS (Comunica)
#   /opt/serval/jena/lib       Apache Jena 6.3.0 (arq.query), from Maven Central (engines/maven/jena/pom.xml)
#   /opt/serval/rdf4j/lib      RDF4J and FedX 6.1.0, from Maven Central (engines/maven/rdf4j/pom.xml)
#   /opt/serval/runners/build  Rdf4jRun (engines/runners): runs RDF4J or FedX on one query
#   /opt/serval/hefquin        HeFQUIN 0.0.14 (release)
#   /opt/serval/comunica       Comunica 5.5.1 (the git tag v5.5.1 of the release), built, with its node_modules
#   /opt/serval/fedx-custom    the modified FedX of the FeDivers experiments (custom-fedx.jar, git commit 2821adb)
# The base image is the one of the SERVAL endpoint (QLever v0.6.0), which provides bash, coreutils and Python. The SPARQL servers used as clients (QLever, Virtuoso) run from their own images (engines/clients.py).
# The downloads go through the proxy of the build environment, if any (HTTP_PROXY, HTTPS_PROXY).
# QLever v0.6.0 (git 6c5861a, Docker tag commit-6c5861a652)
ARG BASE=adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8

# 1. Releases, each checked against its published checksum
FROM ${BASE} AS download
USER root
WORKDIR /dl
# https://adoptium.net, checksum: the .sha256.txt of the release
ARG JDK_URL=https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/OpenJDK25U-jdk_x64_linux_hotspot_25.0.5.1_2.tar.gz
ARG JDK_SHA256=760f91b22c3efc9bd1b64ff950598231be82928cc807e30691a0e7a2995a62c0
# https://nodejs.org, checksum: SHASUMS256.txt of the release
ARG NODE_URL=https://nodejs.org/dist/v26.14.0/node-v26.14.0-linux-x64.tar.gz
ARG NODE_SHA256=a7fa9204c3f21869de0e3e6658ad8fbd119ade99de373d5791c3b72a7f34341c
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

# 3. Rdf4jRun, compiled from this repository
FROM download AS compile
COPY --from=maven /m/rdf4j/lib /m/rdf4j/lib
COPY runners/Rdf4jRun.java /src/runners/Rdf4jRun.java
RUN javac --release 25 -nowarn -cp "/m/rdf4j/lib/*" -d /out/runners/build /src/runners/Rdf4jRun.java

# 4. Comunica at the git commit of its release tag v5.5.1, installed and built with the lock file of that commit (yarn
# 1.22.22, its packageManager);
# g++ and make build the optional native modules of its development tools (cpu-features and ssh2, under dockerode), as
# on the machine of the experiments
FROM download AS comunica
ARG COMUNICA_REPOSITORY=https://github.com/comunica/comunica.git
ARG COMUNICA_COMMIT=78f4fbb0ecdbd005ae04e1004b912dcb2dc33a6a
RUN set -eu; \
    apt-get update -qq; apt-get install -y -qq --no-install-recommends git ca-certificates g++ make >/dev/null; \
    npm install -g --no-fund --no-audit --loglevel=error yarn@1.22.22; \
    git init -q /opt/serval/comunica; cd /opt/serval/comunica; \
    git remote add origin "$COMUNICA_REPOSITORY"; git fetch -q --depth 1 origin "$COMUNICA_COMMIT"; \
    git checkout -q FETCH_HEAD; test "$(git rev-parse HEAD)" = "$COMUNICA_COMMIT"; \
    yarn install --frozen-lockfile --non-interactive --silent; \
    yarn cache clean --silent; \
    test -z "$(git status --porcelain --untracked-files=no)"

# 5. The image. Node.js 26 needs libatomic1, which the base image lacks (the build stage of Comunica gets it with g++)
FROM ${BASE}
USER root
RUN set -eu; apt-get update -qq; apt-get install -y -qq --no-install-recommends libatomic1 >/dev/null; \
    rm -rf /var/lib/apt/lists/*
COPY --from=download /dl/jdk /opt/serval/jdk
COPY --from=download /dl/node /opt/serval/node
COPY --from=maven /m/jena/lib /opt/serval/jena/lib
COPY --from=maven /m/rdf4j/lib /opt/serval/rdf4j/lib
COPY --from=compile /out/runners /opt/serval/runners
COPY --from=download /dl/hefquin /opt/serval/hefquin
COPY --from=comunica /opt/serval/comunica /opt/serval/comunica
COPY --from=download /dl/custom-fedx.jar /opt/serval/fedx-custom/custom-fedx.jar
# Some Docker clients inject an HTTP proxy into containers: the engines talk to the endpoint on localhost only.
ENV JAVA_HOME=/opt/serval/jdk \
    PATH=/opt/serval/jdk/bin:/opt/serval/node/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    HEFQUIN_HOME=/opt/serval/hefquin/HeFQUIN-0.0.14 \
    HTTP_PROXY= http_proxy= HTTPS_PROXY= https_proxy= NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1
USER 1000:1000
ENTRYPOINT []
CMD ["bash"]
