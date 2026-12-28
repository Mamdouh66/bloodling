#!/usr/bin/env python3
"""Does it last? One command that converts files for ten minutes without a pause.

usage: .venv/bin/python tests/soak.py [--seconds 600] [--threads 3]        (after bench/setup.sh)

The program has no server mode, so the longest it ever runs is one command over many files. This gives it a folder of
2,000 real documents, every tenth of them damaged, over and over as arguments, enough for the time asked for. The
program converts large files first, so all files get the same size here, with zeros in front of the archive. That way
the work is the same mix from the first minute to the last, and memory that grows can't hide behind smaller files.
While it runs, this script
  - takes the memory of the command and of the process it starts, once a second,
  - compares every output with the one from a first short run, and deletes it, so that the disk doesn't fill up,
  - stops everything if no file is finished for 30 seconds.
In the end the exit code, the counts and the number of outputs must be right. Everything is under .local-out/ and
deleted at the end, also after SIGTERM.
"""
import argparse
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests/compat"), str(ROOT / "tests/compat/real")]
from damage import FILES, damage  # noqa: E402
from scratch import workspace  # noqa: E402

KINDS = {"docx", "xlsx", "pptx", "odt", "ods", "odp", "epub"}
SIZE = 120_000
EXE = os.environ.get("DOCLING_EXE", ROOT / "build/bloodling")


def memory(pid):
    """Resident megabytes of a process and its children."""
    pids = [str(pid), *subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()]
    rss = subprocess.run(["ps", "-o", "rss=", "-p", ",".join(pids)], capture_output=True, text=True).stdout.split()
    return sum(map(int, rss)) / 1024


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--seconds", type=int, default=600)
    p.add_argument("--threads", type=int, default=3)
    a = p.parse_args()
    files = sorted((f for f in FILES.rglob("*") if f.is_file() and f.suffix[1:].lower() in KINDS and f.stat().st_size < SIZE - 20_000),
                   key=lambda f: hashlib.sha256(f.name.encode()).digest())
    files = [f for f in files if f.read_bytes()[:2] == b"PK"][:2000]
    with workspace() as tmp:
        tmp = Path(tmp)
        source, out = tmp / "in", tmp / "out"
        source.mkdir()
        for k, f in enumerate(files):
            target = source / f"{k:04}{f.suffix}"
            damage((f, target, k)) if k % 10 == 0 else shutil.copyfile(f, target)
            data = target.read_bytes()
            target.write_bytes(bytes(max(0, SIZE - len(data))) + data)
        command = [EXE, "--num-threads", str(a.threads), "--to", "md", "--to", "json", "--to", "html", "--image-export-mode", "placeholder", "--output", out]
        first = subprocess.run([*command, source], capture_output=True, text=True, timeout=120)
        expected = {f.name: digest(f) for f in out.iterdir()}
        refused = len(files) - len(expected) // 3
        # The first round fills the file cache and says little about the pace of the others.
        shutil.rmtree(out)
        began = time.monotonic()
        subprocess.run([*command, *[source] * 10], capture_output=True, timeout=300)
        took = (time.monotonic() - began) / 10
        assert first.returncode == (1 if refused else 0), first.stderr[-500:]
        shutil.rmtree(out)
        rounds = max(2, round(a.seconds / took))
        print(f"{len(files)} files, {refused} refused, {took:.1f} s for one round; now {rounds} rounds", flush=True)

        wrong, seen, samples = [], 0, []
        with tempfile.TemporaryFile("w+", dir=tmp) as errors:
            began = last = looked = time.monotonic()
            run = subprocess.Popen([*command, *[source] * rounds], stdout=subprocess.DEVNULL, stderr=errors, start_new_session=True)
            try:
                done = False
                while True:
                    # Look once more after the end, for the last outputs. Until then take a few at a time, because
                    # this script can be slower than the program, and the memory is looked at in between.
                    ended = run.poll() is not None
                    for f in list(itertools.islice(out.iterdir(), None if ended else 1000)) if out.exists() else []:
                        # The same name comes once for each round: 0001, 0001-2, 0001-3 and so on.
                        name = re.fullmatch(r"(\d{4})(?:\.\w+)?(?:-\d+)?\.(md|json|html)", f.name)
                        if not name:
                            continue  # being written
                        if expected.get(f"{name[1]}.{name[2]}") != digest(f):
                            wrong.append(f.name)
                        f.unlink()
                        seen += 1
                        last = time.monotonic()
                    if done:
                        break
                    done = ended
                    now = time.monotonic()
                    if now - looked >= 1 and not ended:
                        samples.append(round(memory(run.pid), 1) or samples[-1])
                        looked = now
                        if len(samples) % 60 == 0:
                            print(f"{now - began:5.0f} s: {samples[-1]:.0f} MB, {seen:,} outputs", flush=True)
                    if now - last > 30 and not ended:
                        sys.exit(f"stuck: no file finished for 30 seconds, after {seen} files")
                    time.sleep(0.05)
            finally:
                if run.poll() is None:
                    os.killpg(run.pid, 15)
                    run.wait(timeout=10)
            wall = time.monotonic() - began
            errors.seek(0)
            lines = errors.read().splitlines()
        # The first seconds are for reading the folders. After them the memory should stay where it is.
        steady = samples[min(10, len(samples) // 4):]
        third = max(1, len(steady) // 3)
        result = {
            "seconds": round(wall), "files": rounds * len(files), "outputs": seen, "refused": rounds * refused, "exit_code": run.returncode,
            "summary": lines[-1] if lines else "", "wrong_outputs": len(wrong), "crashed": sum("crashed" in x for x in lines),
            "first_mb": steady[0], "last_mb": steady[-1], "peak_mb": max(samples),
            "first_third_mean_mb": round(sum(steady[:third]) / third, 1), "last_third_mean_mb": round(sum(steady[-third:]) / third, 1),
        }
        print(json.dumps(result, indent=1))
        ok = (run.returncode == (1 if refused else 0) and not wrong and not result["crashed"] and seen == rounds * len(expected)
              and len(lines) == rounds * refused + 1)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
