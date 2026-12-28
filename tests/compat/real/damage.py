"""Damage the real documents and check that no file crashes the program, hangs it or takes too much memory.

usage: .venv/bin/python tests/compat/real/damage.py [--seed N] [--rounds N] [--every N]

Archives stay valid: the damage is inside their XML parts, so it reaches the converters. Everything else is cut or
changed as it is. Each round converts all files, or every Nth, in one run to Markdown, JSON, HTML, text and chunks.
"""
import argparse
import io
import os
import random
import resource
import shutil
import subprocess
import sys
import time
import warnings
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(HERE)]
from fuzz_office import mutate  # noqa: E402
from scratch import workspace  # noqa: E402

warnings.filterwarnings("ignore", module="zipfile")  # duplicate names in damaged archives
warnings.filterwarnings("ignore", message="Overlapped entries")
FILES = ROOT / ".local-real" / "files"


def damage(job):
    source, target, seed = job
    rng = random.Random(seed)
    data = source.read_bytes()
    if len(data) > 3_000_000:
        return
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        parts = [(i, archive.read(i)) for i in archive.infolist()]
    except Exception:  # noqa: BLE001  (not an archive, or a damaged one)
        parts = None
    if parts:
        xml = [k for k, (i, d) in enumerate(parts) if i.filename.endswith((".xml", ".rels", ".xhtml", ".html", ".opf")) and d]
        for k in rng.sample(xml, min(len(xml), rng.choice([1, 1, 2, 4]))):
            parts[k] = (parts[k][0], mutate(rng, parts[k][1], True))
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for info, body in parts:
                z.writestr(info.filename, body, zipfile.ZIP_STORED if info.filename == "mimetype" else None)
        data = out.getvalue()
    else:
        for _ in range(rng.choice([1, 3, 10])):
            data = mutate(rng, data, rng.random() < 0.5)
    target.write_bytes(data)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--rounds", type=int, default=1)
    p.add_argument("--every", type=int, default=1)
    a = p.parse_args()
    exe = os.environ.get("DOCLING_EXE", ROOT / "build/bloodling")
    files = sorted(f for f in FILES.rglob("*") if f.is_file())
    bad = 0
    with workspace() as tmp:
        for seed in range(a.seed, a.seed + a.rounds):
            folder, out = Path(tmp) / "in", Path(tmp) / "out"
            folder.mkdir()
            jobs = [(f, folder / f"{k}{f.suffix}", f"{seed}-{k}") for k, f in enumerate(files) if k % a.every == seed % a.every]
            with ProcessPoolExecutor(6) as pool:
                list(pool.map(damage, jobs, chunksize=50))
            began = time.monotonic()
            run = subprocess.run([exe, folder, "--output", out, *(x for t in ("md", "json", "html", "text", "chunks") for x in ("--to", t))],
                                 capture_output=True, text=True, timeout=300)
            peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / (1_048_576 if sys.platform == "darwin" else 1024)
            lines = run.stderr.strip().splitlines()
            crashed = [x for x in lines if "crashed" in x]
            print(f"seed {seed}: exit {run.returncode}, {lines[-1] if lines else 'nothing'}, {time.monotonic() - began:.1f} s, {peak:.0f} MB", flush=True)
            if run.returncode not in (0, 1) or crashed:
                bad += 1
                keep = ROOT / ".local-out" / f"crash-{seed}"
                shutil.copytree(folder, keep, dirs_exist_ok=True)
                print("\n".join(crashed[:20]), f"\nkept in {keep}")
            shutil.rmtree(folder)
            shutil.rmtree(out, ignore_errors=True)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
