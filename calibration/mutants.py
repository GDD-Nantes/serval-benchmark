#!/usr/bin/env python3
"""Mutation test of the calibration (calibration/README.md): inject one known bug at a time into a copy of the
repository and check that calibration/calibrate.py fails on it, so that a passing calibration means something.

Usage: python3 calibration/mutants.py   (copies in output/calibration/mutants/; exit code 1 if a bug goes unnoticed)
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "output" / "calibration" / "mutants"
MUTANTS = {
    "the first request counted from its completion, not its arrival": (
        "scripts/exec_times.py", 'r["first"] = arrival if r["first"] is None else min(r["first"], arrival)',
        'r["first"] = end if r["first"] is None else min(r["first"], end)'),
    "the proxy counts only the last piece of each response": (
        "endpoint/serval_proxy.py", "sent += len(data)", "sent = len(data)"),
    "the harness does not wait for an idle endpoint": (
        "scripts/run_engines.py", "self.wait_idle(tag)  # nothing", "pass  # self.wait_idle(tag)  # nothing"),
    "the answers taken as written at the end of the process": (
        "scripts/exec_times.py", "answered = os.stat(answers).st_mtime if os.path.exists(answers) else None",
        "answered = r['t'] if os.path.exists(answers) else None"),
}


def main():
    missed = 0
    for i, (label, (rel, old, new)) in enumerate(MUTANTS.items(), 1):
        copy = WORK / f"mutant{i}"
        if copy.exists():
            shutil.rmtree(copy)
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns("output", "serval-data", ".git", "__pycache__"))
        f = copy / rel
        text = f.read_text()
        if text.count(old) != 1:
            sys.exit(f"{rel}: the line to mutate is not found once ({label})")
        f.write_text(text.replace(old, new))
        p = subprocess.run([sys.executable, str(copy / "calibration" / "calibrate.py"), "--reps", "1"],
                           capture_output=True, text=True)
        fails = [x for x in p.stdout.splitlines() if x.startswith("FAIL ")]
        detected = p.returncode == 1 and bool(fails)
        missed += not detected
        print(f"{i}. {label}: {'detected' if detected else 'NOT DETECTED'} ({len(fails)} failed checks)")
        for x in fails[:3]:
            print("     " + x[:200])
        if p.returncode not in (0, 1):
            print(p.stderr[-1500:])
    sys.exit(1 if missed else 0)


if __name__ == "__main__":
    main()
