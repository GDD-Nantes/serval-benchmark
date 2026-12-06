# HeFQUIN-serval (engine hefquin-serval, branch hefquin-serval only): the release HeFQUIN 0.0.15 (2026-12-06), added to
# the engine image of the campaign of 2026-12 for a test on this branch. The campaign and the paper keep HeFQUIN 0.0.14:
# 0.0.14 predates SERVAL, whereas 0.0.15 was released after HeFQUIN's developers had seen SERVAL's queries and results,
# with fixes for failures that SERVAL reports (among others, VALUES-SERVICE combinations within OPTIONAL blocks,
# 9d8057d), so comparing it with the other engines would not be fair. Until 2026-12-06, HeFQUIN-serval was HeFQUIN's
# main at commit eefe6c0, compiled from source (this file and results-hefquin-serval/ at commit 2af7397 of the branch).
# The image derives from serval/engines:2026-12-01, whose layers it keeps: every other engine, HeFQUIN 0.0.14 included,
# is the same, byte for byte. Build (on wan, about 1 min):
#   python3 engines/build.py --context engines/hefquin-serval --tag serval/engines:2026-12-06-hefquin-serval \
#     --archive serval-data/images/serval-engines-2026-12-06-hefquin-serval.tar.gz
# The download goes through the proxy of the build environment, if any (HTTP_PROXY, HTTPS_PROXY). The download stage
# starts from the QLever image of engines/Dockerfile, not from the engine image, which empties the proxy variables.
ARG ENGINES=serval/engines:2026-12-01
# QLever v0.6.0 (git 6c5861a), the base of engines/Dockerfile
ARG BASE=adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8

# 1. The release asset, checked against the digest that GitHub gives for it, as engines/Dockerfile does for 0.0.14
FROM ${BASE} AS download
USER root
WORKDIR /dl
ARG HEFQUIN_URL=https://github.com/LiUSemWeb/HeFQUIN/releases/download/0.0.15/HeFQUIN-0.0.15.zip
ARG HEFQUIN_SHA256=6c1bc9b018e2a422fc61237bfeffe311bb74661fb086ccd5bfca20b2e65bcc9d
RUN set -eu; \
    curl -fsSL --retry 3 -o HeFQUIN-0.0.15.zip "$HEFQUIN_URL"; \
    echo "$HEFQUIN_SHA256  HeFQUIN-0.0.15.zip" | sha256sum -c -; \
    mkdir hefquin-serval; unzip -q HeFQUIN-0.0.15.zip -d hefquin-serval; rm HeFQUIN-0.0.15.zip; \
    test -x hefquin-serval/HeFQUIN-0.0.15/bin/hefquin

# 2. The image: the engine image, plus /opt/serval/hefquin-serval/HeFQUIN-0.0.15. The image keeps HEFQUIN_HOME at
# HeFQUIN 0.0.14, so the harness sets it to /opt/serval/hefquin-serval/HeFQUIN-0.0.15 for this engine
# (scripts/run_engines.py).
FROM ${ENGINES}
COPY --from=download /dl/hefquin-serval /opt/serval/hefquin-serval
