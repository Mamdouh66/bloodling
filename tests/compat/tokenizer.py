"""Compare WordPiece counts against a local transformers tokenizer, offline.

blood build docling.tools.token_probe.main -o build/token_probe
.venv/bin/python tests/compat/tokenizer.py .local-tokenizer
"""
import argparse
import os
import random
import subprocess
import sys
from pathlib import Path

from scratch import workspace

ROOT = Path(__file__).resolve().parents[2]


def cases(rng, count):
    yield from ["", " ", "\x00", "Testing élève!", "résumé", "e\u0301cole", "naïve", "[CLS][MASK][SEP]",
                "foo[MASK]bar", "hi[mask]x", "漢字中文", "ΣΣ", "한국어", "Γειά σου!", "\x00\x1a\n",
                "hello\N{ZERO WIDTH JOINER}there", "Καλημέρα κόσμε", "hello\ufffdworld", "1😀2"]
    yield from ["<|endoftext|>", "before<|endoftext|>after", "foo\n\n<|endoftext|>bar",
                "it's true. I'm fine, they'd been; we'll see!", "A.\n\n B\r\n", "9.3 한글 😃 aaaaaa"]
    for n in [98, 99, 100, 101, 102, 255, 1024, 10000]:
        for word in ["a", "é", "나", "Å\u0301", "א", "文"]:
            yield word*n
    # Probe boundaries of ASCII, controls, accents, punctuation and CJK blocks.
    for start, end in [(0, 0x400), (0x1E00, 0x2100), (0x3000, 0x3100), (0xFF00, 0x10000)]:
        for cp in range(start, end):
            yield "day" + chr(cp) + "dreaming"
    pools = ["abcdeABCde' -)([]*&%23_:?X.Y", "éïǹĒÊøñáßỆėĐΣΩσАБВÃñ", "سلامٌ한글사람中國府連仮名漢字",
             "".join(map(chr, range(32))) + "\u200b\u200d\u200f\uFEFF\x85\xA0\u2028\ufffd",
             "\u0300\u0301\u0308\u030C\u036C\u0F71\uFE0F", ["[CLS]", "[SEP]", "[PAD]", "[UNK]", "[MASK]", "[mask]"]]
    for _ in range(count):
        parts = []
        for _ in range(rng.randrange(1, 18)):
            k = rng.randrange(len(pools)+1)
            if k == len(pools):
                cp = rng.randrange(0x110000)
                if not 0xD800 <= cp <= 0xDFFF:
                    parts.append(chr(cp))
            else:
                parts.append("".join(rng.choices(pools[k], k=rng.randrange(1, 10))))
        yield "".join(parts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--random", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=2406)
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    with workspace() as tmp:
        os.environ["HF_HOME"] = tmp
        from transformers import AutoTokenizer
        hf = AutoTokenizer.from_pretrained(args.folder, local_files_only=True)
        texts = list(cases(random.Random(args.seed), args.random))
        path = Path(tmp) / "inputs"
        with path.open("wb") as f:
            for text in texts:
                data = text.encode()
                if f.tell() + len(data) > 128_000_000:
                    raise ValueError("Reduce --random")
                f.write(len(data).to_bytes(4, "big") + data)
        want = [len(hf.tokenize(s)) for s in texts]
        ok = True
        seen = False
        for name in ["tokenizer.json", "vocab.txt"]:
            model = args.folder / name
            if not model.exists():
                continue
            seen = True
            result = subprocess.check_output([ROOT / "build/token_probe", model, path], timeout=60)
            got = list(map(int, result.splitlines()))
            assert len(got) == len(want)
            bad = [i for i, (a, b) in enumerate(zip(want, got)) if a != b]
            for i in bad[:8]:
                print(f"{i} want {want[i]}, got {got[i]} for {texts[i][:160]!r}")
            print(f"{name} {len(want)-len(bad)}/{len(want)} counts equal")
            ok &= not bad
        if not seen:
            raise SystemExit("Expected tokenizer.json or vocab.txt in the model folder")
    return not ok


if __name__ == "__main__":
    sys.exit(main())
