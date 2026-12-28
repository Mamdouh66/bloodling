"""Shorten a LaTeX file for as long as docling and bloodling still disagree on its JSON. Environments stay balanced.

usage: python tests/compat/reduce_latex.py FILE [SECONDS]   (the reference Python; DOCLING_EXE names another binary)
"""
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import warnings
from io import BytesIO
from pathlib import Path

from docling.datamodel.base_models import DocumentStream
from docling.document_converter import DocumentConverter

sys.path.insert(0, str(Path(__file__).parent))
from jobs import ROOT  # noqa: E402
from scratch import scratch  # noqa: E402

warnings.filterwarnings("ignore")
logging.disable(50)
CONVERTER = DocumentConverter()
EXE = os.environ.get("DOCLING_EXE", ROOT / "build/bloodling")


def balanced(text):
    text = re.sub(r"(?<!\\)%.*", "", text)
    names = [sorted(re.findall(rf"\\{word}\{{(.*?)\}}", text)) for word in ("begin", "end")]
    return names[0] == names[1] and "\\begin{document}" in text


def partner(parts, i):
    """The token that closes the group or environment opened at i, or 0."""
    if parts[i] != "{" and not parts[i].startswith("\\begin{"):
        return 0
    up, down = ("{", "}") if parts[i] == "{" else (parts[i], parts[i].replace("\\begin", "\\end"))
    depth = 0
    for j in range(i, len(parts)):
        depth += (parts[j] == up) - (parts[j] == down)
        if not depth:
            return j
    return 0


def differ(text, src):
    if not balanced(text):
        return False
    src.write_text(text, encoding="utf-8")
    run = subprocess.run([EXE, src, "--to", "json", "--output", "-", "-q"], capture_output=True)
    try:
        doc = CONVERTER.convert(DocumentStream(name=src.name, stream=BytesIO(text.encode()))).document
    except Exception:
        return False
    if run.returncode:
        return False
    a, b = json.loads(json.dumps(doc.export_to_dict())), json.loads(run.stdout)
    return any(a.get(k) != b.get(k) for k in ("body", "groups", "texts", "tables", "pictures"))


def main():
    parts = re.findall(r"\\(?:begin|end)\{\w+\*?\}|\\[a-zA-Z]+\*?|\\.|\s+|\w+|.", Path(sys.argv[1]).read_text(encoding="utf-8"), re.S)
    stop = time.time() + float(sys.argv[2] if len(sys.argv) > 2 else 40)
    with tempfile.TemporaryDirectory(dir=scratch()) as t:
        src = Path(t) / "a.tex"
        if not differ("".join(parts), src):
            sys.exit("no difference")
        changed = True
        while changed and time.time() < stop:
            before = len(parts)
            size = len(parts) // 2
            while size:
                i = 0
                while i < len(parts) and time.time() < stop:
                    less = parts[:i] + parts[i + size:]
                    if differ("".join(less), src):
                        parts = less
                    else:
                        i += size
                size //= 2
            i = 0
            while i < len(parts) and time.time() < stop:
                j = partner(parts, i)
                for less in (parts[:i] + parts[j + 1:], parts[:i] + parts[i + 1:j] + parts[j + 1:]) if j else ():
                    if differ("".join(less), src):
                        parts = less
                        break
                else:
                    i += 1
            changed = len(parts) < before
    print(repr("".join(parts)))


main()
