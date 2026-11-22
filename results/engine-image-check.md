# The engine image, rebuilt from its sources

The image of the experiments, `serval/engines:2026-11-12` (image ID
`sha256:35abdb111a38eb39dcafad035f2921ec175729fcf3336471521407857b4a142f`), was built on 2026-11-12 by the
`engines/build.py` of `24a4e73` from local copies of the releases on the server: the JDK and Node.js archives, Jena and
RDF4J resolved by Maven, the HeFQUIN release, a git checkout of Comunica built with yarn, and the jar of the modified
FedX, all fetched in October 2026. On 2026-11-22, `engines/Dockerfile` was rewritten to fetch everything from its
publisher. The image it builds, on the server of the experiments (image ID
`sha256:b9f50468f417249d21774cf927354a64abf2a53aa1569a19932b160783d947f7`), was compared with the image of the
experiments, file by file, by `engines/compare_images.py`. The image of the experiments, loaded from its archive
(SHA-256 `486dc39639c0d0c2554b0398b948b1f1634e8e168206bf8331dc5b6ac30444aa`), stays the reference for a replay.

## Sources and checks

| Component | Source | Check in the build |
|---|---|---|
| Temurin JDK 21.0.13+9 | release `jdk-21.0.13+9` of `adoptium/temurin21-binaries` (GitHub) | SHA-256 of the archive = its `.sha256.txt` |
| Node.js 22.23.2 | `nodejs.org/dist/v22.23.2` | SHA-256 = `SHASUMS256.txt` of the release |
| Apache Jena 6.2.0: 38 jars | Maven Central (`engines/maven/jena/pom.xml`) | Maven 3.9.9 with `--strict-checksums` (the checksums of Maven Central) |
| RDF4J and FedX 5.3.2: 155 jars and 2 POMs | Maven Central (`engines/maven/rdf4j/pom.xml`) | as for Jena |
| HeFQUIN 0.0.14 | release asset `HeFQUIN-0.0.14.zip` of `LiUSemWeb/HeFQUIN` (GitHub) | SHA-256 = the digest that GitHub gives for the asset; the zip in the image of the experiments has the same SHA-256 |
| Modified FedX | `jars/custom-fedx.jar` of `GDD-Nantes/fedivers-experiments`, commit `2821adb` (2026-07-10), a Git LFS object | SHA-256 = the oid of its LFS pointer |
| Comunica, development version | `comunica/comunica` (GitHub), commit `9b43a2cf9d69ba04a2d751e53fb99ab29227ece6`; `yarn install --frozen-lockfile` with yarn 1.22.22 (its `packageManager`) | the commit checked out; no tracked file changed by the build |
| Rdf4jRun | this repository (`engines/runners`) | compiled in the build |

## Comparison

`python3 engines/compare_images.py serval/engines:2026-11-12 <rebuilt image>` (A: the image of the experiments; B: the
rebuilt image). Not compared: `comunica-dev/.git` (a full clone in A, a fetch of the one commit in B), and permissions
other than the executable bit (which never differs).

| Component | identical files | jars with identical entries | identical links | directories | different content | different links | different type | only in A | only in B | executable bit differs |
|---|---|---|---|---|---|---|---|---|---|---|
| `comunica-dev` | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `comunica-dev (outside node_modules)` | 9004 | 0 | 51 | 1879 | 4 | 0 | 0 | 1 | 0 | 0 |
| `comunica-dev/node_modules` | 86308 | 0 | 838 | 10842 | 90 | 0 | 0 | 12 | 12 | 0 |
| `fedx-custom` | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `hefquin` | 27 | 0 | 0 | 5 | 0 | 0 | 0 | 1 | 0 | 0 |
| `hefquin-patch` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 |
| `jdk` | 249 | 0 | 205 | 88 | 0 | 0 | 0 | 0 | 0 | 0 |
| `jena` | 38 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| `node` | 4750 | 0 | 3 | 1113 | 0 | 0 | 0 | 0 | 0 | 0 |
| `rdf4j` | 157 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| `runners` | 1 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |

- **JDK, Node.js, Jena, RDF4J and FedX, HeFQUIN, the modified FedX, Rdf4jRun: identical**, byte for byte. The image
  of the experiments thus holds the publishers' releases.
- **`hefquin-patch`** (a launcher and a jar) is only in A: a local test build, run in the experiments but not part of
  the benchmark, whose Dockerfile no longer builds it.
- **Comunica: 95,312 files identical.** The others are products of the build:
  - 4 configurations compiled by Components.js for engines that SERVAL does not run (`query-sparql-file`, two files;
    `query-sparql-rdfjs`; `query-sparql-rdfjs-lite`): the same lines, with other generated variable numbers or in
    another order. The engine that SERVAL runs, `engines/query-sparql`, is identical;
  - 86 files that node-gyp builds for the optional native modules of development tools (`cpu-features` and `ssh2`,
    under `dockerode`), compiled by another compiler (the server's in A, Ubuntu 24.04's in B);
  - the build cache of nx (4 files different, 2 on each side only), the Python bytecode of node-gyp (10 files on each
    side: Python 3.8 of the server in A, 3.12 of the base image in B), and the log of the first install in A
    (`yarn-install.log`).
- **HeFQUIN's release zip** is only in A, next to the extracted release; B keeps only the extracted release.

**Does Comunica run the same code in both images?** Comunica was run as the harness runs it
(`query-sparql --serviceAllowVariableTargets`, `scripts/run_engines.py`), without network, on the 96 LargeRDFBench
cases and on the instance a of the FedShop200 templates q01 to q12 in the three formulations (132 queries in all; the
members addressed by path, as Comunica receives them), in each image (B: an earlier build of the same Dockerfile, with the local test build above, whose Comunica stage
the build compared here reuses), with a hook that records every file Node loads (JavaScript, JSON, native modules). In both images it loads
the same 1,908 files, all identical byte for byte, and no native module: none of the files that differ between the
images is loaded.

Each engine of both images prints the same version or usage line (`java -version`, `node -v`, `arq.query --version`,
`query-sparql --version`, `hefquin --help`, `Rdf4jRun`, the modified FedX).
