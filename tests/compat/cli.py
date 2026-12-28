"""Compare bloodling with the exports used by the Docling CLI.

usage: .venv/bin/python tests/compat/cli.py [--diff N] [--save FILE] PATH...

Converts every file (folders are searched) to Markdown, JSON, HTML and text on both sides, with the default options of
both commands. Ignore base64 image data and the padding it affects in Markdown tables. For bench/run.py,
--save also checks nonempty Markdown with image placeholders byte for byte. Needs build/bloodling.
"""
import difflib
import filecmp
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import warnings
from collections import defaultdict
from pathlib import Path

warnings.filterwarnings("ignore")
logging.disable(logging.CRITICAL)
from docling.datamodel.base_models import ConversionStatus  # noqa: E402
from docling.document_converter import DocumentConverter  # noqa: E402
from docling_core.types.doc import ImageRefMode  # noqa: E402
from scratch import scratch  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
IMG = re.compile(r"(data:image/[^;,]+;base64,)[A-Za-z0-9+/]+={0,2}")
EXTS = ["md", "json", "html", "txt"]


def upstream(conv, src, out):
    result = conv.convert(src)
    if result.status != ConversionStatus.SUCCESS:
        raise ValueError(f"conversion status {result.status}")
    doc = result.document
    doc.save_as_json(out / "a.json", image_mode=ImageRefMode.EMBEDDED)
    doc.save_as_markdown(out / "a.md", image_mode=ImageRefMode.EMBEDDED)
    doc.save_as_html(out / "a.html", image_mode=ImageRefMode.EMBEDDED)
    (out / "a.txt").write_text(doc.export_to_text(), encoding="utf-8")
    return doc


def image_table(match):
    table = match[0]
    rows = table.split("\n")
    if not IMG.search(table) or len(rows) < 2 or not re.fullmatch(r"\|(?:-{3,}\|)+", rows[1]):
        return table
    rows[1] = re.sub(r"-{3,}", "---", rows[1])
    return "\n".join(re.sub(r" +(?=\|)", "", row) for row in rows)


def load(path):
    return path.read_bytes().decode("utf-8", errors="surrogateescape")


def normalize(text):
    if IMG.search(text):
        text = re.sub(r"(?m)^\|[^\n]*\|(?:\n\|[^\n]*\|)*$", image_table, text)
    return IMG.sub(r"\1", text)


def main():
    args = sys.argv[1:]
    show = 0
    save = None
    if "--diff" in args:
        i = args.index("--diff")
        show = int(args[i + 1])
        del args[i:i + 2]
    if "--save" in args:
        i = args.index("--save")
        save = Path(args[i + 1])
        del args[i:i + 2]
    files = []
    for a in map(Path, args):
        files += sorted(p for p in a.rglob("*") if p.is_file()) if a.is_dir() else [a]
    conv = DocumentConverter()
    tally = defaultdict(lambda: [0, 0])
    good = []
    exact = without_images = matched = compared = 0
    exe = os.environ.get("DOCLING_EXE", ROOT / "build/bloodling")
    for src in files:
        with tempfile.TemporaryDirectory(dir=scratch()) as t:
            t = Path(t)
            run = subprocess.run([exe, src, "--output", t / "b", "-q",
                                  *(x for e in ["md", "json", "html", "text"] for x in ("--to", e))],
                                 capture_output=True, text=True)
            try:
                doc = upstream(conv, src, t)
                theirs = None
            except Exception as e:  # noqa: BLE001
                theirs = f"{type(e).__name__}: {e}"[:120]
            if run.returncode or theirs:
                if bool(run.returncode) != bool(theirs):
                    print(f"{src}: bloodling: {run.stderr.strip()[-160:] or 'ok'}; docling: {theirs or 'ok'}")
                    tally[src.suffix + " converts"][1] += 1
                continue
            compared += 1
            identical = same_text = same = True
            for ext in EXTS:
                paths = t / f"a.{ext}", t / "b" / f"{src.stem}.{ext}"
                if filecmp.cmp(*paths, shallow=False):  # without loading them: a JSON file can have 700 MB
                    tally[f"{src.suffix} {ext}"][0] += 1
                    tally[f"{src.suffix} {ext}"][1] += 1
                    continue
                a, b = map(load, paths)
                if a != b:
                    identical = False
                    x, y = IMG.sub(r"\1", a), IMG.sub(r"\1", b)
                    if x != y:
                        same_text = False
                    if x != y and ext == "md":
                        x, y = normalize(a), normalize(b)
                    a, b = x, y
                n = tally[f"{src.suffix} {ext}"]
                n[1] += 1
                if a == b:
                    n[0] += 1
                    continue
                same = False
                print(f"DIFF {src} {ext}")
                lines = difflib.unified_diff(a.split("\n"), b.split("\n"), "docling", "bloodling", lineterm="", n=1)
                for k, line in enumerate(lines):
                    if k >= show:
                        break
                    print("   ", line[:200])
            exact += identical
            without_images += same_text
            matched += same
            if save and same:
                expected = doc.export_to_markdown().encode("utf-8")
                if not expected:
                    continue
                actual = subprocess.check_output([exe, src, "--output", "-", "--image-export-mode", "placeholder", "-q"])
                if actual != expected:
                    print(f"DIFF {src} md (placeholder)")
                    continue
                good.append(str(src))
            del doc
    for k, (a, b) in sorted(tally.items()):
        print(f"{k:12} {a}/{b}")
    if save:
        save.write_text(json.dumps(good, indent=1) + "\n")
    print(f"TOTAL {compared} inputs both converted, {exact} byte for byte, {without_images} ignoring image data, "
          f"{matched} also ignoring image table padding"
          + (f", {len(good)} with nonempty equal placeholder Markdown" if save else ""))


main()
