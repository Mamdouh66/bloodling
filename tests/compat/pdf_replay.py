"""Run the steps after the models on Docling's own cells and regions, and compare each result with Docling's.

usage: python -I pdf_replay.py TOOL STAGE.json...

TOOL is `docling.tools.pdf_replay.main`. The stage files are in `tests/compat/pdf/stages/`. Two runs of Docling are
identical, so every difference is ours. Numbers may differ by 0.02: we have 32 bits for a position, Docling 64.
"""

import json
import pathlib
import subprocess
import sys
import tempfile


def box(b, height=None):
    if b["coord_origin"] == "BOTTOMLEFT":
        return [b["l"], height - b["t"], b["r"], height - b["b"]]
    return [b["l"], b["t"], b["r"], b["b"]]


def line(cell):
    r = cell["rect"]
    xs, ys = [r[f"r_x{i}"] for i in range(4)], [r[f"r_y{i}"] for i in range(4)]
    # Modes 3 and 7 paint nothing.
    return {"box": [min(xs), min(ys), max(xs), max(ys)], "text": cell["text"], "confidence": cell["confidence"],
            "hidden": cell.get("rendering_mode") in (3, 7)}


def page_input(no, p):
    boxes = {c["id"]: box(c["bbox"]) for c in p["clusters"]}
    tables = [{"box": boxes[t["id"]], "rows": t["num_rows"], "cols": t["num_cols"], "cells": [{
        "box": box(c["bbox"]), "row": c["start_row_offset_idx"], "col": c["start_col_offset_idx"],
        "row_span": c["row_span"], "col_span": c["col_span"], "text": c["text"],
        **{k: c[k] for k in ("column_header", "row_header", "row_section")},
    } for c in t["table_cells"]]} for t in p["tables"]]
    return {
        "no": no, "width": p["size"]["width"], "height": p["size"]["height"],
        "cells": [line(c) for c in p["cells"]], "ocr": [line(c) for c in p["ocr"]],
        "raw": [{"label": c["label"], "box": box(c["bbox"]), "score": c["confidence"]} for c in p["raw"]],
        "tables": tables, "rules": p.get("rules", []), "shapes": p.get("shapes", []), "links": p.get("links", []),
    }


def differences(ours, theirs, path=""):
    if isinstance(ours, dict) and isinstance(theirs, dict):
        for key in ours.keys() | theirs.keys():
            if key not in ours or key not in theirs:
                yield f"{path}/{key}", ours.get(key, "missing"), theirs.get(key, "missing")
            else:
                yield from differences(ours[key], theirs[key], f"{path}/{key}")
    elif isinstance(ours, list) and isinstance(theirs, list):
        if len(ours) != len(theirs):
            yield f"{path} length", len(ours), len(theirs)
        for i, (a, b) in enumerate(zip(ours, theirs)):
            yield from differences(a, b, f"{path}/{i}")
    elif isinstance(ours, float) or isinstance(theirs, float):
        if abs(ours - theirs) > 0.02:
            yield path, ours, theirs
    elif ours != theirs:
        yield path, ours, theirs


def main():
    tool, *paths = sys.argv[1:]
    failed = 0
    for path in map(pathlib.Path, paths):
        stage = json.loads(path.read_bytes())
        pages = [(int(no), p) for no, p in sorted(stage["pages"].items(), key=lambda x: int(x[0]))]
        origin = stage["document"]["origin"]
        data = {"name": origin["filename"], "mime": origin["mimetype"], "pages": [page_input(no, p) for no, p in pages]}
        with tempfile.TemporaryDirectory() as folder:
            given, result = pathlib.Path(folder, "in.json"), pathlib.Path(folder, "out.json")
            given.write_text(json.dumps(data))
            subprocess.run([tool, given, result], check=True, timeout=60)
            ours = json.loads(result.read_bytes())
        part = lambda c: {"label": c["label"], "box": box(c["bbox"]), "cells": [x["index"] for x in c["cells"]], "children": len(c["children"])}
        by_ref = {f"#/{no}/{c['id']}": c for no, p in pages for c in p["clusters"]}
        document = json.loads(ours["document"])
        # The hash is that of the file, which is not read here.
        del document["origin"]["binary_hash"], stage["document"]["origin"]["binary_hash"]
        found = {
            "clusters": list(differences(ours["clusters"], [[part(c) for c in p["clusters"]] for _, p in pages])),
            "order": list(differences(ours["order"], [part(by_ref[r]) | {"cells": [], "children": 0} for r in stage["reading_order"]])),
            "document": list(differences(document, stage["document"])),
        }
        print(f"{path.name:44} " + ", ".join(f"{k} {len(v) or 'equal'}" for k, v in found.items()))
        for kind, rows in found.items():
            for where, a, b in rows[:4]:
                print(f"    {kind}{where}: {str(a)[:90]!r}, Docling {str(b)[:90]!r}")
        failed += any(found.values())
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
