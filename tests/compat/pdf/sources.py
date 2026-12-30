"""Read the public article text and grids directly from the publisher's JATS."""
import csv
import unicodedata
from collections import Counter
from pathlib import Path

from defusedxml import ElementTree as ET

import corpus
from metrics import clean

LIST = Path(__file__).with_name("sources.tsv")
ROOT = corpus.DOWNLOAD.parent / "truth"
FROZEN = "4092e9f242263f9764faa6ded41ca1ca3c6295f4f11bf6b303dcaaca3af980c0"
LIGATURES = str.maketrans(dict(zip("ﬀﬁﬂﬃﬄﬅﬆ", ("ff", "fi", "fl", "ffi", "ffl", "st", "st"))))


def pairs(part, fetch=False):
    if corpus.sha(LIST.read_bytes()) != FROZEN:
        raise ValueError("sources.tsv differs from the frozen list")
    with LIST.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    old = {r["sha256"] for side in ("open", "held") for r in corpus.listed(side)}
    for key in ("id", "pdf_sha256", "xml_sha256"):
        if len({r[key] for r in rows}) != 60 or len(rows) != 60:
            raise ValueError("expected 60 unique source pairs")
    if rows != sorted(rows, key=lambda r: (r["kind"], r["pdf_sha256"])):
        raise ValueError("unexpected order")
    if set(Counter(r["kind"] for r in rows).values()) != {10}:
        raise ValueError("expected ten pairs of each kind")
    for i, row in enumerate(rows):
        if row["set"] != ("open", "held")[i % 2] or row["pdf_sha256"] in old:
            raise ValueError(f"bad row {i + 2}")
        if row["set"] == part:
            for ext in ("pdf", "xml"):
                path = ROOT / (row["id"] + "." + ext)
                corpus.verified(path, row[ext], row[ext + "_sha256"], fetch)
            yield row["kind"], path.with_suffix(".pdf"), path


def normalize(text):
    # The PDF may use presentation ligatures even for Latin source letters.
    return clean(unicodedata.normalize("NFC", text).translate(LIGATURES))


def inline(element):
    parts = [element.text or ""]
    for child in element:
        if child.tag == "alternatives":
            parts.append(inline(child[0]))
        elif child.tag not in ("fig", "table-wrap", "list", "label", "supplementary-material"):
            parts.append(inline(child))
        parts.append(child.tail or "")
    return "".join(parts)


def grid(table):
    occupied = set()
    cells = []
    rows = table.findall(".//tr")
    width = 0
    for r, row in enumerate(rows):
        c = 0
        for cell in row:
            if cell.tag not in ("td", "th"):
                continue
            while (r, c) in occupied:
                c += 1
            end = c + int(cell.get("colspan", 1))
            bottom = r + int(cell.get("rowspan", 1))
            if not (r < bottom <= len(rows) and c < end <= 1000):
                raise ValueError("invalid table span")
            for y in range(r, bottom):
                for x in range(c, end):
                    if (y, x) in occupied:
                        raise ValueError("overlap in source")
                    occupied.add((y, x))
            cells.append(dict(text=normalize(inline(cell)), start_row_offset_idx=r,
                              end_row_offset_idx=bottom, start_col_offset_idx=c, end_col_offset_idx=end))
            c = end
        width = max(width, c)
    if not cells:
        raise ValueError("empty source table")
    return dict(data=dict(num_rows=len(rows), num_cols=width, table_cells=cells))


def article(path):
    root = ET.parse(path).getroot()
    body = root.find("body")
    if body is None:
        raise ValueError(f"missing body in {path.name}")
    text, heads, items = [], [], []

    def visit(node, level):
        if node.tag in ("fig", "table-wrap", "supplementary-material", "ref-list"):
            return
        if node.tag == "sec":
            level += 1
            if (title := node.find("title")) is not None:
                heading = normalize(inline(title))
                if heading:
                    heads.append((heading, level))
                    text.append(heading)
        if node.tag in ("p", "code", "preformat", "disp-formula"):
            text.append(normalize(inline(node)))
            for child in node.findall("./list"):
                visit(child, level)
            return
        if node.tag == "list-item":
            items.append(normalize(inline(node)))
        for child in node:
            visit(child, level)

    visit(body, 0)
    if not heads or not (set(text) - {h for h, _ in heads} - {""}):
        raise ValueError(f"no usable article body in {path.name}")
    return dict(text=normalize(" ".join(text)), headings=heads, lists=items,
                tables=[grid(table) for table in body.findall(".//table")])
