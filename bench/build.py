"""Builds the release binaries and writes down what they were built from, for bench/run.py.

build/built.json has the commit, with "+" if the sources differ from it, and the SHA-256 of each binary.
"""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINARIES = {"bloodling": "docling.cli.main", "bench": "docling.tools.bench.main"}


def digest(name):
    return hashlib.sha256((ROOT / "build" / name).read_bytes()).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, stdout=subprocess.PIPE, check=True, text=True).stdout.strip()


def main():
    for name, entry in BINARIES.items():
        subprocess.run(["blood", "build", entry, "-o", f"build/{name}", "--release"], cwd=ROOT, check=True)
    changed = git("status", "--porcelain", "--", "src", "package.blood")
    built = {"commit": git("rev-parse", "--short", "HEAD") + ("+" if changed else ""), "sha256": {n: digest(n) for n in BINARIES}}
    (ROOT / "build" / "built.json").write_text(json.dumps(built, indent=1) + "\n")


if __name__ == "__main__":
    main()
