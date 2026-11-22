#!/usr/bin/env python3
"""Compare two images of the client engines, file by file, under /opt/serval: typically the image of the experiments
(serval/engines:2026-11-12, built from local copies of the releases) and an image built by engines/build.py from the
publishers' downloads. Each file is compared by its SHA-256; a jar whose bytes differ is compared entry by entry (name,
CRC-32, size), since jar tools write the time of the build into the archive. Permissions other than the executable bit
are not compared (they depend on the umask of the build), nor the git metadata of Comunica (comunica-dev/.git: a full
clone in one image, a fetch of the one commit in the other). Writes a Markdown report and exits 1 if some file differs
in content.

Usage: python3 engines/compare_images.py IMAGE_A IMAGE_B [--out REPORT.md] [--show N]
"""
import argparse
import json
import subprocess
import sys
from collections import defaultdict

ROOT = "/opt/serval"
SKIP = ["comunica-dev/.git"]
# run inside a container of each image, with its python3 (the base image provides it)
INVENTORY = r'''
import hashlib, json, os, stat, sys, zipfile
root, skip, jars = sys.argv[1], set(json.loads(sys.argv[2])), json.loads(sys.argv[3])
if jars:
    out = {}
    for r in jars:
        with zipfile.ZipFile(os.path.join(root, r)) as z:
            out[r] = {i.filename: [i.CRC, i.file_size] for i in z.infolist() if not i.is_dir()}
    json.dump(out, sys.stdout); sys.exit()
out = {}
for d, dirs, files in os.walk(root):
    rel = os.path.relpath(d, root)
    dirs[:] = sorted(x for x in dirs if os.path.normpath(os.path.join(rel, x)) not in skip)
    for n in sorted(dirs + files):
        p = os.path.join(d, n); r = os.path.normpath(os.path.join(rel, n)); st = os.lstat(p)
        if stat.S_ISLNK(st.st_mode):
            out[r] = ["l", os.readlink(p)]
        elif stat.S_ISDIR(st.st_mode):
            out[r] = ["d"]
        elif stat.S_ISREG(st.st_mode):
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            out[r] = ["f", h.hexdigest(), st.st_size, bool(st.st_mode & 0o111)]
json.dump(out, sys.stdout)
'''


def inventory(image, jars=()):
    cmd = ["docker", "run", "--rm", "-i", "--network", "none", "--entrypoint", "", image,
           "python3", "-", ROOT, json.dumps(SKIP), json.dumps(list(jars))]
    res = subprocess.run(cmd, input=INVENTORY.encode(), stdout=subprocess.PIPE, check=True)
    return json.loads(res.stdout)


def component(path):
    parts = path.split("/")
    if parts[0] == "comunica-dev" and len(parts) > 1:
        return "comunica-dev/node_modules" if parts[1] == "node_modules" else "comunica-dev (outside node_modules)"
    return parts[0]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--out")
    p.add_argument("--show", type=int, default=15, help="paths listed per component and kind of difference")
    args = p.parse_args()
    A, B = inventory(args.a), inventory(args.b)
    files = lambda inv: {k for k, v in inv.items() if v[0] == "f"}
    jars = sorted(k for k in files(A) & files(B) if k.endswith(".jar") and A[k][1] != B[k][1])
    ja, jb = (inventory(args.a, jars), inventory(args.b, jars)) if jars else ({}, {})
    kinds = defaultdict(lambda: defaultdict(list))  # component -> kind -> paths
    for k in sorted(set(A) | set(B)):
        c = component(k)
        a, b = A.get(k), B.get(k)
        if a is None or b is None:
            kinds[c]["only in A" if b is None else "only in B"].append(k)
        elif a[0] != b[0]:
            kinds[c]["different type"].append(k)
        elif a[0] == "d":
            kinds[c]["directories"].append(k)
        elif a[0] == "l":
            kinds[c]["identical links" if a[1] == b[1] else "different links"].append(k)
        elif a[1] == b[1]:
            kinds[c]["identical files"].append(k)
            if a[3] != b[3]:
                kinds[c]["executable bit differs"].append(k)
        elif k in ja and ja[k] == jb[k]:
            kinds[c]["jars with identical entries"].append(k)
        else:
            kinds[c]["different content"].append(k)
    order = ["identical files", "jars with identical entries", "identical links", "directories", "different content",
             "different links", "different type", "only in A", "only in B", "executable bit differs"]
    lines = [f"# Comparison of two engine images under `{ROOT}`", "", f"- A: `{args.a}`", f"- B: `{args.b}`",
             f"- not compared: {', '.join('`' + s + '`' for s in SKIP)}; permissions other than the executable bit", "",
             "| Component | " + " | ".join(order) + " |", "|---" * (len(order) + 1) + "|"]
    for c in sorted(kinds):
        lines.append(f"| `{c}` | " + " | ".join(str(len(kinds[c][o])) for o in order) + " |")
    for c in sorted(kinds):
        for o in order[4:]:
            if kinds[c][o]:
                lines += ["", f"## `{c}`: {o} ({len(kinds[c][o])})", ""]
                lines += [f"- `{x}`" for x in kinds[c][o][:args.show]]
                if len(kinds[c][o]) > args.show:
                    lines.append(f"- ... and {len(kinds[c][o]) - args.show} more")
    report = "\n".join(lines) + "\n"
    if args.out:
        with open(args.out, "w") as f:
            f.write(report)
    print(report)
    sys.exit(1 if any(kinds[c]["different content"] or kinds[c]["different links"] for c in kinds) else 0)


if __name__ == "__main__":
    main()
