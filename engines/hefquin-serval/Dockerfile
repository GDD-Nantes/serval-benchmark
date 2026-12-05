# HeFQUIN-serval (engine hefquin-serval): the development version of HeFQUIN, the git commit of its main branch given
# below, added to the engine image of the campaign of 2026-12 for a test on the branch hefquin-serval. It is not a
# release: HeFQUIN has none after 0.0.14 (2026-10-22), and main at this commit (2026-12-05) is 115 commits ahead, with,
# among others, fixes for VALUES-SERVICE combinations within UNION branches and subqueries (#799, #801, #803),
# Jena-renamed variables (#798, #804) and projections lost in bind joins (#792) (its CHANGELOG.md, [unreleased]).
# The image derives from serval/engines:2026-12-01, whose layers it keeps: every other engine, HeFQUIN 0.0.14 included,
# is the same, byte for byte. Build (on wan, about 5 min):
#   python3 engines/build.py --context engines/hefquin-serval --tag serval/engines:2026-12-05-hefquin-serval \
#     --archive serval-data/images/serval-engines-2026-12-05-hefquin-serval.tar.gz
# The downloads go through the proxy of the build environment, if any (HTTP_PROXY, HTTPS_PROXY). The build stage starts
# from the QLever image of engines/Dockerfile, not from the engine image, which empties the proxy variables.
ARG ENGINES=serval/engines:2026-12-01
# QLever v0.6.0 (git 6c5861a), the base of engines/Dockerfile
ARG BASE=adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8

FROM ${ENGINES} AS engines

# 1. HeFQUIN at its git commit, compiled with the JDK of the engine image (Temurin 25; HeFQUIN targets Java 17) and
# Apache Maven (the archive of engines/Dockerfile, checked against its .sha512), its dependencies from Maven Central
# with their checksums checked (--strict-checksums); tests and Javadoc skipped. Then laid out as HeFQUIN's release
# script does (release-assets/prepare-dist.sh): bin/ and the shaded jar of hefquin-cli in libs/.
FROM ${BASE} AS build
USER root
ARG MAVEN_URL=https://archive.apache.org/dist/maven/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.tar.gz
ARG MAVEN_SHA512=a555254d6b53d267965a3404ecb14e53c3827c09c3b94b5678835887ab404556bfaf78dcfe03ba76fa2508649dca8531c74bca4d5846513522404d48e8c4ac8b
ARG HEFQUIN_REPOSITORY=https://github.com/LiUSemWeb/HeFQUIN.git
ARG HEFQUIN_COMMIT=eefe6c03188e8497699adc6a2e999ca800bee944
COPY --from=engines /opt/serval/jdk /opt/jdk
ENV JAVA_HOME=/opt/jdk PATH=/opt/jdk/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN set -eu; \
    apt-get update -qq; apt-get install -y -qq --no-install-recommends git ca-certificates >/dev/null; \
    mkdir /maven; curl -fsSL --retry 3 -o /maven.tar.gz "$MAVEN_URL"; \
    echo "$MAVEN_SHA512  /maven.tar.gz" | sha512sum -c -; tar -xzf /maven.tar.gz -C /maven --strip-components=1; \
    proxies=""; \
    for scheme in http https; do \
      if [ "$scheme" = http ]; then p="${http_proxy:-${HTTP_PROXY:-}}"; else p="${https_proxy:-${HTTPS_PROXY:-}}"; fi; \
      [ -n "$p" ] || continue; hp="${p#*://}"; hp="${hp%%/*}"; hp="${hp##*@}"; \
      proxies="$proxies<proxy><id>$scheme</id><active>true</active><protocol>$scheme</protocol><host>${hp%:*}</host><port>${hp##*:}</port><nonProxyHosts>localhost</nonProxyHosts></proxy>"; \
    done; \
    echo "<settings><proxies>$proxies</proxies></settings>" > /maven/settings.xml; \
    git init -q /src; cd /src; git remote add origin "$HEFQUIN_REPOSITORY"; \
    git fetch -q --depth 1 origin "$HEFQUIN_COMMIT"; git checkout -q FETCH_HEAD; \
    test "$(git rev-parse HEAD)" = "$HEFQUIN_COMMIT"; \
    /maven/bin/mvn -B -q --strict-checksums -s /maven/settings.xml -Dmaven.repo.local=/repository \
      -DskipTests -Dmaven.javadoc.skip=true -pl hefquin-cli -am package; \
    jar=$(ls hefquin-cli/target/hefquin-cli-*.jar | grep -vE '(-sources|-javadoc)\.jar$'); \
    test "$(echo "$jar" | wc -l)" = 1; \
    mkdir -p /out/hefquin-serval/libs; cp "$jar" /out/hefquin-serval/libs/; cp -r bin /out/hefquin-serval/; \
    echo "$HEFQUIN_COMMIT" > /out/hefquin-serval/COMMIT

# 2. The image: the engine image, plus /opt/serval/hefquin-serval. The image keeps HEFQUIN_HOME at HeFQUIN 0.0.14, so
# the harness sets it to /opt/serval/hefquin-serval for this engine (scripts/run_engines.py).
FROM ${ENGINES}
COPY --from=build /out/hefquin-serval /opt/serval/hefquin-serval
