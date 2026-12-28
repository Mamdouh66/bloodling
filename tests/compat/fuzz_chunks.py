"""Mutate a local tokenizer and generate hostile texts for hybrid chunking.

blood build docling.tools.chunk_fuzz.main -o build/chunk_fuzz
.venv/bin/python tests/compat/fuzz_chunks.py .local-tokenizer/tokenizer.json
"""
import argparse
import json
import random
import subprocess
from pathlib import Path

from scratch import workspace

ROOT = Path(__file__).resolve().parents[2]


def mutations(rng, tokenizer, count):
    obj = json.loads(tokenizer.read_bytes())
    obj["model"]["vocab"] = {"[UNK]": 0, "a": 1, "##a": 2, "z": 3, "猫": 4}
    seed = json.dumps(obj).encode()
    for n in [0, 1, 128, 256, 1024, 10**5, 2**65, -1]:
        obj["model"]["max_input_chars_per_word"] = n
        yield 0, json.dumps(obj).encode()
    for _ in range(count):
        buf = bytearray(seed)
        for _ in range(rng.randint(1, 6)):
            p = rng.randrange(len(buf))
            if rng.random() < .6:
                buf[p] = rng.randrange(256)
            else:
                buf[p:p+rng.randrange(20)] = rng.randbytes(rng.randrange(20))
        yield 0, buf
    alphabet = ["aaaaaa", "猫", "臺灣", "한", "©", "hëllö", "hello", "…", "a", "!",
                ".", "?", " ", "\t", " \t", "\u0301", "[MASK]", "\x00", "\r\n", "\n", "|", "\\|", "|||"]
    for n in (1, 2, 3, 4, 5, 8, 32):
        for pattern in ("!", "a", "a ", "x | ", "猫", "a" + "\n"*99, "[]\t"):
            yield n, (pattern*1024).encode()
    for _ in range(count):
        text = "".join(rng.choices(alphabet, k=rng.randrange(2, 256)))
        yield rng.choice([1, 2, 3, 4, 5, 7, 9, 16, 32, 64]), text.encode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tokenizer", type=Path)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=913)
    args = parser.parse_args()
    with workspace() as tmp:
        path = Path(tmp) / "records"
        with path.open("wb") as f:
            for n, record in mutations(random.Random(args.seed), args.tokenizer, args.count):
                if f.tell() + len(record) > 128_000_000:
                    raise ValueError("Reduce --count")
                f.write(len(record).to_bytes(4, "big") + bytes([n]) + record)
        subprocess.run([ROOT / "build/chunk_fuzz", args.tokenizer, path], check=True, timeout=180)


if __name__ == "__main__":
    main()
