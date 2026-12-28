"""Compare hand-built Blood models with docling-core, independent of converters.

Run from the repository root with the reference Python and blood on PATH.
Build the same trees independently in Blood and Python so an omitted node
or field will show up even when it is missing from every Blood export.
"""
import argparse
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from chunks import ROOT, records  # noqa: E402
from docling_core.transforms.chunker.hierarchical_chunker import HierarchicalChunker  # noqa: E402
from docling_core.types.doc import (
    ContentLayer, DocItemLabel as Label, DoclingDocument, Formatting, GroupLabel, RichTableCell, TableData,
)
from pydantic import AnyUrl
from docling_core.types.doc.items.key_value import GraphData


def groups(doc, i):
    root = doc.body
    if i & 1:
        table = doc.add_table(data=TableData(num_rows=1, num_cols=1))
        root = doc.add_group(parent=table, name="cell")
        table.data.table_cells.append(RichTableCell(
            start_row_offset_idx=0, end_row_offset_idx=1, start_col_offset_idx=0, end_col_offset_idx=1,
            text="", ref=root.get_ref(),
        ))
    if i & 2:
        items = doc.add_list_group(parent=root, name="group")
        root = doc.add_list_item("" if i & 4 else "top", enumerated=True, parent=items)
        doc.add_list_item("last", enumerated=True, parent=items)
    if i & 8:
        root = doc.add_inline_group(parent=root, name="group")
    if i & 16:
        root = doc.add_group(parent=root, label=GroupLabel.SECTION, name="group")
    if i & 32:
        root.content_layer = ContentLayer.NOTES
    inline = doc.add_inline_group(parent=root, name="group")
    doc.add_text(Label.TEXT, " x_y & ", parent=inline, formatting=Formatting(bold=True, italic=True),
                 hyperlink=AnyUrl("https://example.org/"))
    doc.add_text(Label.TEXT, "", parent=inline)
    doc.add_text(Label.FORMULA, "z", parent=inline)
    items = doc.add_list_group(parent=root, name="group")
    a = doc.add_list_item("alpha", marker="(a)", parent=items)
    doc.add_list_item("", marker="-", parent=items)
    doc.add_text(Label.TEXT, "body", parent=a)
    doc.add_text(Label.TEXT, "end", parent=root)


def floats(doc, i):
    root = doc.add_inline_group(name="group") if i & 1 else doc.body
    item = doc.add_table(data=TableData(num_rows=0, num_cols=0), parent=root) if i & 2 else doc.add_picture(parent=root)
    parent = item if i & 4 else root
    if i & 8:
        item.content_layer = ContentLayer.FURNITURE
    caption = doc.add_text(Label.CAPTION, "cap_one", parent=parent)
    note = doc.add_text(Label.FOOTNOTE, "note", parent=parent)
    item.captions.append(caption.get_ref())
    item.footnotes.append(note.get_ref())
    if i & 16:
        g = doc.add_inline_group(parent=caption, name="group")
        doc.add_text(Label.TEXT, "bold", parent=g, formatting=Formatting(bold=True))
        doc.add_text(Label.TEXT, "more", parent=note)
    if i & 32:
        item.captions.append(doc.add_text(Label.CAPTION, "second", parent=parent).get_ref())
        item.footnotes.append(doc.add_text(Label.FOOTNOTE, "other", parent=parent).get_ref())
    doc.add_text(Label.TEXT, "end", parent=root)


def texts(doc, i):
    root = doc.add_inline_group(name="group") if i & 1 else doc.body
    labels = (Label.TITLE, Label.SECTION_HEADER, Label.TEXT, Label.CODE, Label.FORMULA, Label.CAPTION,
              Label.FOOTNOTE, Label.CHECKBOX_SELECTED, Label.CHECKBOX_UNSELECTED, Label.PAGE_HEADER,
              Label.PARAGRAPH, Label.REFERENCE)
    fmt = Formatting(bold=True, strikethrough=True, underline=True) if i & 2 else None
    link = AnyUrl("https://example.org/one(two)") if i & 4 else None
    for s in ["", " ", " a_b & <x> ", "a\n\nb\nc", "مرحبا", "a\n\n\nb", "a\r\nb", r"a\_b", "![a_b](x_y)", "a`b"]:
        t = doc.add_text(labels[i // 16], s, parent=root, formatting=fmt, hyperlink=link)
        if i & 8:
            doc.add_text(Label.TEXT, "child", parent=t)


def compare(path, chunker):
    doc = DoclingDocument(name="case")
    if path.stem == "graphs":
        doc.add_key_values(graph=GraphData())
        doc.add_form(graph=GraphData())
    else:
        kind, idx = path.stem.split("-")
        {"groups": groups, "floats": floats, "texts": texts}[kind](doc, int(idx))
    want = {
        "json": json.dumps(doc.export_to_dict(), ensure_ascii=False, indent=2),
        "txt": doc.export_to_text(),
        "html": doc.export_to_html(),
        "md": doc.export_to_markdown(),
        "chunks": "".join(records(chunker, doc, "case")),
    }
    for ext, expected in want.items():
        got = path.with_suffix("." + ext).read_bytes().decode()
        if got != expected:
            i = next((i for i, (a, b) in enumerate(zip(expected, got)) if a != b), min(len(expected), len(got)))
            print(f"{path.stem} {ext} at {i}: want {expected[max(i-25,0):i+65]!r}, got {got[max(i-25,0):i+65]!r}")
            yield ext


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read", type=Path, help="reuse the files in DIR from a previous probe run")
    args = parser.parse_args()
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    chunker = HierarchicalChunker()
    with tempfile.TemporaryDirectory(dir=build) as tmp:
        if not args.read:
            exe = build / "export_cases"
            subprocess.run(["blood", "build", "docling.tools.export_cases.main", "-o", exe], check=True)
            subprocess.run([exe, tmp], check=True)
        files = sorted((args.read or Path(tmp)).glob("*.json"))
        if not files:
            parser.error("no probe outputs")
        failures = Counter()
        for path in files:
            failures.update(compare(path, chunker))
        for ext in ("json", "md", "html", "txt", "chunks"):
            print(f"{ext}: {len(files)-failures[ext]}/{len(files)}")
        return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
