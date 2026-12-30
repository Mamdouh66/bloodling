"""Fetch Docling fixtures or record stages, with a fresh interpreter for each input."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCAL = HERE.parents[2] / ".local-pdf"
REPO = LOCAL / "data/upstream"
DATA = REPO / "tests/data"
COMMIT = "168a5cba42d953604ff1c2fd7c6fe6e848e0efcb"
KINDS = ("pdf", "ocr", "tiff")
SAMPLES = (
    "acroform_sample.pdf", "table_misidentified_as_form.pdf", "ocr_test.pdf", "right_to_left_01.pdf",
    "2305.03393v1-pg9.pdf", "code_and_formula.pdf", "qr_bill_example.jpg", "picture_classification.pdf",
    "table_mislabeled_as_picture.pdf", "2206.01062.tif",
)


def fetch():
    def git(*args):
        subprocess.run(["git", "-C", REPO, *args], check=True)

    if not REPO.exists():
        REPO.mkdir(parents=True)
        git("init", "-q")
        git("remote", "add", "origin", "https://github.com/docling-project/docling.git")
    git("fetch", "--depth", "1", "--filter=blob:none", "origin", COMMIT)
    git("sparse-checkout", "set", *(f"tests/data/{kind}" for kind in KINDS))
    git("checkout", "--detach", COMMIT)
    files()


def files():
    head = subprocess.check_output(["git", "-C", REPO, "rev-parse", "HEAD"], text=True).strip()
    if head != COMMIT:
        raise ValueError("wrong upstream revision")
    paths = []
    for kind in KINDS:
        folder = DATA / kind / "sources"
        names = subprocess.check_output(["git", "-C", folder, "ls-files", "-z"]).decode().split("\0")[:-1]
        if not names or not all((folder / n).is_file() for n in names):
            raise ValueError(f"missing {kind} inputs")
        paths.extend(folder / n for n in names)
    return paths


def record(source, dest, page=None, final_only=False, settings="default"):
    cmd = [sys.executable, "-I", HERE / "stages.py", source, dest, "--settings", settings]
    if page:
        cmd.append(str(page))
    if final_only:
        cmd.append("--final-only")
    dest.unlink(missing_ok=True)
    env = dict(os.environ, OMP_NUM_THREADS="2", DOCLING_NUM_THREADS="2")
    try:
        return subprocess.run(cmd, env=env, timeout=300).returncode
    except subprocess.TimeoutExpired:
        print(source.name, "timed out", file=sys.stderr)
        return 124


def samples():
    paths = {p.name: p for p in files()}
    fixtures = sorted((HERE / "stages").glob("*.json"))
    if {p.stem for p in fixtures} != set(SAMPLES):
        raise ValueError("unexpected or missing stage fixtures")
    failed = 0
    for expected in fixtures:
        src = paths[expected.stem]
        dest = LOCAL / "repeat" / expected.name
        code = record(src, dest, page=1)
        if code:
            print(src.name, "exit", code)
            failed += 1
            continue
        a, b = (json.loads(p.read_text()) for p in (expected, dest))
        changes = [k for k in a.keys() | b.keys() if k not in a or k not in b or a[k] != b[k]]
        print(src.name, sorted(changes) or "equal", flush=True)
        failed += bool(changes)
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["fetch", "record", "repeat"])
    args = parser.parse_args()
    if args.step == "fetch":
        fetch()
    elif args.step == "repeat":
        sys.exit(bool(samples()))
    else:
        failed = []
        for src in files():
            print(src.name, flush=True)
            if record(src, LOCAL / "stages" / (src.name + ".json")):
                failed.append(src.name)
        if failed:
            sys.exit(f"failed: {failed}")
