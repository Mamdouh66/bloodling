"""The list of upstream test inputs with ground truth, and how upstream's own tests export them.

Shared by reference.py (runs upstream) and compare.py (checks bloodling).
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if (ROOT / ".upstream").exists():
    MAIN = ROOT
else:  # a Git worktree: the ignored folders are in the main checkout
    MAIN = Path(subprocess.check_output(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, text=True).strip()).parent
DATA = MAIN / ".upstream" / "tests" / "data"
REF = MAIN / ".local-ref"

PATTERNS = {
    "docx": ["*.docx"],
    "pptx": ["*.pptx"],
    "xlsx": ["*.xlsx", "*.xlsm"],
    "html": ["*.html"],
    "md": ["*.md"],
    "csv": ["*.csv"],
    "asciidoc": ["*.asciidoc"],
    "webvtt": ["*.vtt"],
    "epub": ["*.epub"],
    "jats": ["*.nxml", "*.xml"],
    "uspto": ["*.xml", "*.txt"],
    "odf": ["*.odt", "*.ods", "*.odp"],
    "latex": ["*.tex"],
    "email": ["*.eml"],
    "calendar": ["*.ics"],
    "json": ["*.json"],
    "boxnote": ["*.boxnote"],
    "ebcdic": ["*.ebc"],
    "mhtml": ["*.mhtml", "*.mht"],
}
EXTS = ["md", "itxt", "json", "html"]


def jobs(formats=None):
    """Yield (format, source path, {ext: ground truth path})."""
    for fmt, pats in PATTERNS.items():
        if formats and fmt not in formats:
            continue
        gt_dir = DATA / fmt / "groundtruth"
        seen = set()
        srcs = DATA / fmt / "sources"
        if fmt == "json":
            p = DATA / "pdf" / "groundtruth" / "2206.01062.json"
            if p.exists():
                yield fmt, p, p.name, {"json": p}
            continue
        if fmt == "latex":
            files = []
            for gt in sorted(gt_dir.glob("*.tex.json")):
                stem = gt.name[: -len(".json")]
                if (srcs / stem).exists():
                    files.append((srcs / stem, stem))
                else:
                    files.append((srcs / stem[: -len("_main.tex")] / "main.tex", stem))
        else:
            files = []
            for pat in pats:
                for p in sorted(srcs.rglob(pat)):
                    if fmt == "jats" and p.suffix == ".xml" and p.with_suffix(".nxml").exists():
                        continue
                    if p in seen:
                        continue
                    seen.add(p)
                    files.append((p, p.stem if fmt == "uspto" else p.name))
        if fmt == "html":  # the same page, with its pictures loaded
            files.append((srcs / "example_01.html", "example_01_images.html"))
        for p, base in files:
            gts = {}
            for ext in EXTS:
                g = gt_dir / f"{base}.{ext}"
                if g.exists():
                    gts[ext] = g
            if gts or fmt in ("email", "mhtml"):
                yield fmt, p, base, gts


def all_layers(base):
    """Upstream's tests export every content layer for these two files."""
    return base in ("powerpoint_comments.pptx", "xlsx_comments.xlsx")
