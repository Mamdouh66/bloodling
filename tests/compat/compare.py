"""Compare outputs against upstream's ground truth files, and against what upstream writes today.

usage: compare.py DIR [--ref] [--diff N] [format ...]

DIR holds <format>/<name>.{md,itxt,json,html} (as written by reference.py or run_blood.py).
--ref compares with .local-ref/ (upstream's current output) instead of the ground truth files.
--diff N prints the first N lines of each difference.

A file matches only if it is equal. Base64 image payloads are left out, as in upstream's own check
(tests/verify_utils.py), because they depend on the zlib build. JSON is compared as parsed values, without the schema version, because
the ground truth files were written by several releases (1.10.0 to 1.13.0).
"""
import difflib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jobs import EXTS, REF, jobs  # noqa: E402

IMG = re.compile(r"(data:image/[^;,]+;base64,)[A-Za-z0-9+/]+={0,2}")


def load(path, ext):
    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    text = text.replace("\r\n", "\n") if ext != "json" else text
    text = IMG.sub(r"\1", text)
    if ext == "json":
        d = json.loads(text)
        d.pop("version", None)
        return d
    return text


def main():
    args = sys.argv[1:]
    ref = "--ref" in args
    if ref:
        args.remove("--ref")
    n = 0
    if "--diff" in args:
        i = args.index("--diff")
        n = int(args[i + 1])
        del args[i : i + 2]
    only = [a for a in args[1:] if a.startswith("name=")]
    exts = [a[4:] for a in args[1:] if a.startswith("ext=")] or EXTS
    fmts = [a for a in args[1:] if "=" not in a] or None
    got_dir = Path(args[0])
    tally = defaultdict(lambda: [0, 0])
    for fmt, src, base, gts in jobs(fmts):
        if only and not any(o[5:] in base for o in only):
            continue
        want = {e: REF / fmt / f"{base}.{e}" for e in EXTS} if ref else gts
        for ext in exts:
            if ext not in want:
                continue
            t = tally[(fmt, ext)]
            t[1] += 1
            got = got_dir / fmt / f"{base}.{ext}"
            if not got.exists():
                print(f"MISSING {fmt} {base}.{ext}")
                continue
            try:
                a, b = load(want[ext], ext), load(got, ext)
            except Exception as e:  # noqa: BLE001
                print(f"BAD {fmt} {base}.{ext}: {e}")
                continue
            if fmt == "md" and ext == "md" and not ref:
                a = a.rstrip()
            if a == b:
                t[0] += 1
                continue
            print(f"DIFF {fmt} {base}.{ext}")
            if n:
                if ext == "json":
                    a = json.dumps(a, ensure_ascii=False, indent=1)
                    b = json.dumps(b, ensure_ascii=False, indent=1)
                d = difflib.unified_diff(a.split("\n"), b.split("\n"), "want", "got", lineterm="", n=2)
                for k, line in enumerate(d):
                    if k >= n:
                        break
                    print("   ", line[:220])
    ok = total = 0
    for (fmt, ext), (a, b) in tally.items():
        print(f"{fmt:9} {ext:5} {a:3}/{b}")
        ok += a
        total += b
    print(f"TOTAL {ok}/{total}")


main()
