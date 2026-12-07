#!/usr/bin/env python3
"""Branch hefquin-serval: the companion site and the explorer (docs/) with nine engines, the campaign of 2026-12
(results/) plus HeFQUIN-serval, HeFQUIN 0.0.15 (results-hefquin-serval/).

1. scripts/merge_results.py merges results/ and results-hefquin-serval/ into OUT (default output-hefquin-serval/merged,
   not versioned).
2. OUT gets symbolic links to the files of results/ that the site reads besides the runs: data-stats/, traces/,
   SETUP.md, README.md, engine-image-check.md, and largerdfbench/motivation-*.
3. scripts/summarize.py writes the summary of the nine engines to OUT/summary/.
4. scripts/explore.py --output OUT writes the explorer, docs/.
5. scripts/site.py --results OUT writes docs/site/ and checks it with the explorer. HeFQUIN-serval is in neither the
   trace sample nor the runs of S6 (site.BRANCH_ONLY), and every page says what the branch is (site.BRANCH_NOTE).

GitHub Pages publishes main:/docs only, so these pages are read from a clone of the branch: open docs/index.html.

Usage: python3 scripts/branch_site.py [OUT]
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import ROOT, step  # noqa: E402
import summarize  # noqa: E402

TITLE = "SERVAL: explore the results (branch hefquin-serval: the campaign plus HeFQUIN 0.0.15)"


def main():
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "output-hefquin-serval" / "merged"
    if out.exists():
        shutil.rmtree(str(out))
    py = sys.executable
    subprocess.run([py, str(HERE / "merge_results.py"), str(out), str(ROOT / "results"),
                    str(ROOT / "results-hefquin-serval")], check=True)
    results = ROOT / "results"
    for name in ("data-stats", "traces", "SETUP.md", "README.md", "engine-image-check.md"):
        (out / name).symlink_to(results / name)
    for d in sorted((results / "largerdfbench").glob("motivation-*")):
        (out / "largerdfbench" / d.name).symlink_to(d)
    original = summarize.path
    summarize.path = lambda key: out if key == "output" else original(key)
    summarize.main()
    summarize.path = original
    subprocess.run([py, str(HERE / "explore.py"), "--output", str(out), "--to", str(ROOT / "docs"),
                    "--site", "site/index.html", "--title", TITLE], check=True)
    site = subprocess.run([py, str(HERE / "site.py"), "--results", str(out), "--to", str(ROOT / "docs" / "site")])
    step(f"docs/ written from {out}" + ("" if site.returncode == 0 else "; a check of site.py failed"))
    sys.exit(site.returncode)


if __name__ == "__main__":
    main()
