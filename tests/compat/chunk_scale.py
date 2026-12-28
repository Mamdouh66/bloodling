"""Local tuning check for hybrid chunks. Includes CLI, conversion, model loading and JSON Lines.

    python3 tests/compat/chunk_scale.py .local-tokenizer > .local-out/chunk-timing.json
"""
import argparse
import hashlib
import json
import statistics
import subprocess
import time
from pathlib import Path

from scratch import workspace

ROOT = Path(__file__).resolve().parents[2]
TEXT = ("Across the river, a fisherman casts a long line. Ducks drift past the floating reeds. "
        "Three herons watch the far bank. Étienne takes notes under the willow tree. ")


def trial(tmp, tokenizer, shape, copies):
    source = tmp / "long.md"
    para = TEXT * 5
    joiner = "\n\n" if shape == "paragraphs" else " "
    source.write_text("# Field notes\n\n" + joiner.join([para] * copies), encoding="utf-8")
    command = [ROOT / "build/bloodling", source, "--to", "chunks", "-q", "--output", tmp,
               "--chunks-tokenizer", tokenizer, "--chunks-max-tokens", "256", "--num-threads", "1"]
    path = tmp / "long.chunks.jsonl"
    runs = []
    for turn in range(6):
        start = time.perf_counter_ns()
        subprocess.run(command, check=True, timeout=120)
        elapsed = (time.perf_counter_ns()-start) / 1e6
        raw = path.read_bytes()
        if turn:
            assert digest == hashlib.sha256(raw).hexdigest()
            runs.append(elapsed)
        else:
            digest = hashlib.sha256(raw).hexdigest()
            chunks = raw.splitlines()
            assert chunks
            assert all(0 < json.loads(record)["num_tokens"] <= 256 for record in chunks)
        path.unlink()
    return dict(shape=shape, bytes=source.stat().st_size, records=len(chunks), sha256=digest, ms=runs,
                median=statistics.median(runs), minimum=min(runs), maximum=max(runs))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tokenizer", type=Path)
    args = parser.parse_args()
    with workspace() as tmp:
        rows = [trial(Path(tmp), args.tokenizer, shape, count)
                for shape in ["paragraphs", "single"] for count in [1250, 2500, 5000]]
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
