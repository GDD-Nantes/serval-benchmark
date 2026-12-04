#!/usr/bin/env bash
# Download the data of a SERVAL federation from Zenodo and build its QLever index, with the QLever image
# of the paper (git a96c6ce).
#   fedshop200     Zenodo record 12204740, fedshop_dataset.zip: 200 N-Quads files, one named graph per
#                  member (http://www.vendorN.fr/, http://www.ratingsiteN.fr/); 43,159,410 quads.
#   largerdfbench  LargeRDFBench Interoperable Edition, Zenodo record 22140177, rdf_datasets.zip: 13
#                  datasets, each loaded as the named graph http://example.org/<dataset>, the member names
#                  of the queries. The datasets are streamed from the zip through named pipes (extracted,
#                  they would take 42 GB), which requires Docker on Linux (no pipes through Docker Desktop).
# Writes DATA/download/<zip> (kept and checked by MD5) and the index in DATA/qlever/<federation>/.
# Disk: FedShop200 2.1 GB + 1.1 GB; LargeRDFBench 5.1 GB + 20 GB. Time on 16 cores (AMD EPYC 7513): about
# 2 min for FedShop200, 25 min for LargeRDFBench.
# Usage: endpoint/build-index.sh fedshop200|largerdfbench [DATA, default ./serval-data]
#   environment: DATASETS (LargeRDFBench: zip entries to load, default all), MEM (LargeRDFBench: memory for
#   sorting, default 20 GB)
set -euo pipefail
FED=${1:?usage: build-index.sh fedshop200|largerdfbench [DATA]}
mkdir -p "${2:-serval-data}"
DATA=$(cd "${2:-serval-data}" && pwd)
IMAGE=adfreiburg/qlever@sha256:3a777f06c3c3755b5b5a73614d9527a2d20f76ecf3df78db7b9f307a6f3cbcf8   # v0.6.0 (a96c6ce for the campaign of 2026-11)
case $FED in
  fedshop200)    RECORD=12204740 ZIP=fedshop_dataset.zip MD5=37848f6f38f0e24e13dfec4bc8820b05 ;;
  largerdfbench) RECORD=22140177 ZIP=rdf_datasets.zip MD5=d3b1dcedf94af4114d7a75f8f0fa141b ;;
  *) echo "unknown federation: $FED" >&2; exit 1 ;;
esac
step() { echo "== $(date -u +%FT%TZ) $*"; }
checksum() { if command -v md5sum > /dev/null; then md5sum "$1" | cut -d' ' -f1; else md5 -q "$1"; fi; }

mkdir -p "$DATA/download"
ARCHIVE=$DATA/download/$ZIP
if [ ! -f "$ARCHIVE" ] || [ "$(checksum "$ARCHIVE")" != $MD5 ]; then
  step "download $ZIP (Zenodo record $RECORD)"
  curl -sS -L -C - --retry 5 -o "$ARCHIVE" "https://zenodo.org/records/$RECORD/files/$ZIP?download=1"
fi
[ "$(checksum "$ARCHIVE")" = $MD5 ] || { echo "$ZIP: wrong MD5, delete it and retry" >&2; exit 1; }
step "$ZIP checked"

Q=$DATA/qlever/$FED
mkdir -p "$Q" && cd "$Q"
rm -rf $FED.* index-build.log pipes
step "index $FED"
run_index() {  # qlever-index arguments
  docker run -i --rm --name serval-qlever-index-$FED -u "$(id -u):$(id -g)" -v "$Q:/index" -w /index \
    --entrypoint /qlever/qlever-index $IMAGE -i $FED -s $FED.settings.json "$@" > index-build.log 2>&1
}
rc=0
case $FED in
  fedshop200)
    echo '{"num-triples-per-batch": 1000000}' > $FED.settings.json
    unzip -p "$ARCHIVE" 'dataset/*.nq' | run_index -F nq -f - -p true || rc=$?
    ;;
  largerdfbench)
    echo '{"num-triples-per-batch": 5000000}' > $FED.settings.json
    mkdir pipes
    args=()
    for f in ${DATASETS:-$(unzip -Z1 "$ARCHIVE")}; do
      ext=${f##*.}
      mkfifo pipes/$f
      (unzip -p "$ARCHIVE" $f > pipes/$f) &
      # parallel parsing for N-Triples only
      args+=(-f /index/pipes/$f -F $ext -g http://example.org/${f%.*} -p $([ $ext = nt ] && echo true || echo false))
    done
    run_index -m "${MEM:-20 GB}" "${args[@]}" < /dev/null || rc=$?
    kill $(jobs -p) 2> /dev/null || true   # writers left blocked if the build stopped early
    wait || true
    rm -rf pipes
    ;;
esac
grep -E "Statistics for SPO|Index build completed" index-build.log || tail -20 index-build.log
[ $rc -eq 0 ] && step "done: $(du -sh "$Q" | cut -f1) in $Q" || { step "failed (exit $rc), see $Q/index-build.log"; exit $rc; }
