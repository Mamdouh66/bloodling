"""Compare the words and lines that src/pdf finds with those of docling-parse, Docling's default PDF parser.

usage: python -I pdf_cells.py record OUT FILE...             needs docling, writes OUT/<name>.json
       python -I pdf_cells.py compare OUT TOOL BLOODLING PDFIUM FILE...

TOOL is `docling.tools.pdf_cells.main`. A word or line counts if both sides have it with the same text on the same page.
"""

import collections
import json
import pathlib
import subprocess
import sys


def record(out, paths):
    from docling.backend.docling_parse_backend import ThreadedDoclingParseDocumentBackend
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.document import InputDocument

    def cells(found):
        boxes = [(c.rect.to_bounding_box(), c.text) for c in found]
        return [{"box": [round(v, 3) for v in (b.l, b.t, b.r, b.b)], "text": text} for b, text in boxes]

    for path in paths:
        doc = InputDocument(path_or_stream=path, format=InputFormat.PDF, backend=ThreadedDoclingParseDocumentBackend)
        pages = {}
        for page in doc._backend.iter_pages():
            found = page.get_segmented_page() if page.is_valid() else None
            pages[page.page_no] = found and {"lines": cells(found.textline_cells), "words": cells(found.word_cells)}
        (out / f"{path.stem}.json").write_text(json.dumps([pages[k] for k in sorted(pages)], ensure_ascii=False))


def compare(out, tool, exe, library, paths):
    total = collections.Counter()
    for path in paths:
        run = subprocess.run([tool, exe, library, path], capture_output=True, check=True, timeout=300)
        theirs = json.loads((out / f"{path.stem}.json").read_bytes())
        ours = json.loads(run.stdout)
        assert len(ours) == len(theirs), path
        count = collections.Counter()
        for a, b in zip(ours, theirs):
            for kind in ("lines", "words"):
                x, y = (collections.Counter(c["text"].strip() for c in side[kind]) for side in (a, b or {kind: []}))
                count.update({f"{kind} same": (x & y).total(), f"{kind} ours": x.total(), f"{kind} theirs": y.total()})
        print(f"{path.stem:32} " + ", ".join(f"{k} {n}" for k, n in count.items()))
        total += count
    print(f"{'all':32} " + ", ".join(f"{k} {n}" for k, n in total.items()))


def main():
    mode, out, *rest = sys.argv[1:]
    out = pathlib.Path(out)
    if mode == "record":
        record(out, map(pathlib.Path, rest))
    else:
        compare(out, *rest[:3], map(pathlib.Path, rest[3:]))


if __name__ == "__main__":
    main()
