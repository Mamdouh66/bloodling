"""Mutate CSV, VTT and Office inputs and run the converters and exporters.

Run from the repository root. The executable accepts a batch and returns
the number of accepted inputs. A trap, timeout or bad document is a failure. Reproduce a batch with --start and the printed seed.
"""
import argparse
import io
import random
import re
import subprocess
import zipfile
from pathlib import Path

from scratch import workspace
from jobs import ROOT, jobs

FORMATS = ("csv", "webvtt", "xlsx", "pptx")
VALUES = (
    b"", b"0", b"-1", b"1e999", b"1e-999", b"9" * 120, b"4294967295",
    b"100000000000", b"#REF!", b"\x00", b"<", b"\xff", b"&#xD800;",
    b"</row>", b"XFD1048576", b"A1:XFD1048576", b"<>", b"<i>" * 201,
    b"\n", b"\r\n", b",", b'"', b"'", b"\xef\xbb\xbf", b"\xf0\x9f\x98\x80",
)
ATTR = re.compile(rb'(?<==")([^"]{0,1024})(?=")|(?<=>)([^<>]{1,1024})(?=<)')


def mutate(rng, data, xml=False):
    if xml and rng.randrange(2):
        matches = list(ATTR.finditer(data))
        if matches:
            start, stop = rng.choice(matches).span()
            return data[:start] + rng.choice(VALUES) + data[stop:]
    for _ in range(1 + rng.randrange(4)):
        if not data:
            return rng.choice(VALUES)
        i = rng.randrange(len(data))
        j = min(len(data), i + rng.randint(1, 16))
        mode = rng.randrange(6)
        if mode == 0:
            data = data[:i] + bytes([data[i] ^ (1 << rng.randrange(8))]) + data[i+1:]
        elif mode == 1:
            data = data[:i] + data[j:]
        elif mode == 2:
            data = data[:i] + data[i:j] * rng.randint(2, 12) + data[j:]
        elif mode == 3:
            data = data[:i]
        else:
            data = data[:i] + rng.choice(VALUES) + data[i:]
    return data


def package(rng, source):
    # Preserve the ZIP directory, member sizes and CRCs so malformed XML
    # reaches the streaming scanner and Office walkers.
    if rng.randrange(10) == 0:
        return mutate(rng, source)
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(source)) as original, zipfile.ZipFile(buffer, "w") as out:
        files = original.namelist()
        xml = [f for f in files if f.endswith((".xml", ".rels"))]
        focus = [f for f in xml if re.search(r"/(slides/slide|worksheets/sheet|sharedStrings|charts/chart|styles|drawings/drawing|comments)", f)]
        name = rng.choice(focus if focus and rng.randrange(3) else xml)
        for path in files:
            b = original.read(path)
            out.writestr(path, mutate(rng, b, xml=True) if path == name else b)
    return buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=482731)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=1000, help="per format")
    parser.add_argument("--format", choices=FORMATS, nargs="+", default=FORMATS)
    args = parser.parse_args()
    exe = ROOT / "build" / "office_fuzz"
    subprocess.run(["blood", "build", "docling.tools.office_fuzz.main", "-o", str(exe)], check=True)
    with workspace() as tmp:
        batch = Path(tmp) / "cases"
        for fmt in args.format:
            inputs = [src.read_bytes() for _, src, _, _ in jobs([fmt])]
            accepted = 0
            for start in range(args.start, args.start + args.count, 64):
                with batch.open("wb") as stream:
                    for index in range(start, min(start + 64, args.start + args.count)):
                        rng = random.Random(f"{args.seed}:{fmt}:{index}")
                        source = rng.choice(inputs)
                        content = package(rng, source) if fmt in ("xlsx", "pptx") else mutate(rng, source)
                        if stream.tell() + len(content) > 128_000_000:
                            raise ValueError("Reduce the size of the mutation batch")
                        stream.write(len(content).to_bytes(4, "big"))
                        stream.write(content)
                try:
                    result = subprocess.run([exe, fmt, batch], check=True, stdout=subprocess.PIPE, timeout=20)
                    accepted += int(result.stdout)
                    batch.unlink()
                except (subprocess.TimeoutExpired, subprocess.CalledProcessError, ValueError):
                    print(f"Replay --format {fmt} --seed {args.seed} --start {start} --count 64")
                    raise
            print(f"{fmt} completed {args.count} cases, {accepted} accepted (seed {args.seed})", flush=True)


if __name__ == "__main__":
    main()
