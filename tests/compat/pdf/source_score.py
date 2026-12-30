"""Compare one converter's output with the text of the publishers."""
import argparse
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rapidfuzz.distance import LCSseq, Levenshtein

import metrics
import run
import sources
from sources import normalize

FEATURES = ("text", "words", "order", "heading_p", "heading_r", "level", "lists", "grid", "table_text")
BACK = {"references", "acknowledgments", "acknowledgements", "abbreviations",
        "supporting information", "supplementary information", "declarations", "author contributions"}


def tokens(text):
    """Words and signs. Chinese and Japanese have no spaces, so each of their characters counts as a word."""
    return re.findall(r"[\u3040-\u30ff\u3400-\u9fff]|[^\W\u3040-\u30ff\u3400-\u9fff]+|[^\w\s]", text)


def scope(article, doc):
    """Choose the main body, retaining all source text even if a boundary is missing."""
    nodes = [n for n in metrics.body(doc) if n["label"] not in ("caption", "footnote")]
    expected = article["text"]
    first = article["headings"][0][0]
    opener = first if expected.startswith(first + " ") else " ".join(expected.split()[:8])
    start = next((i for i, n in enumerate(nodes)
                  if normalize(n["text"]) == opener or normalize(n["text"]).startswith(opener + " ")), None)
    titles = {h.casefold() for h, _ in article["headings"]}
    end = next((i for i, n in enumerate(nodes) if i > (start or 0)
                and normalize(n["text"]).casefold() in BACK - titles), None)
    return nodes[start:end], dict(opener=start is not None, back=end is not None)


def artifacts(doc, nodes, expected):
    """Report candidates for inspection. These counts never delete output text."""
    edges = {"header": {}, "footer": {}}
    numbers = []
    for node in nodes:
        value = normalize(node["text"])
        if not value:
            continue
        if value.isdecimal() and len(value) <= 5:
            numbers.append(int(value))
        if not node.get("prov") or "bbox" not in node["prov"][0]:
            continue
        p = metrics.page(node)
        _, top, _, bottom = metrics.box(doc, node)
        h = doc["pages"][str(p)]["size"]["height"]
        side = "header" if bottom <= .12*h else "footer" if top >= .88*h else None
        if side and value not in expected:
            key = re.sub(r"\d+", "#", value)
            edges[side].setdefault(key, set()).add(p)
    result = {k: sum(len(p) for p in v.values() if len(p) >= 2) for k, v in edges.items()}
    result["number_runs"] = sum(a + 1 == b == c - 1 for a, b, c in zip(numbers, numbers[1:], numbers[2:]))
    words = set(tokens(expected))
    text = normalize(" ".join(n["text"] for n in nodes))
    result["hyphens"] = sum(a + b in words and a + "-" + b not in expected
                            for a, b in re.findall(r"\b([^\W\d_]+)[-‐\u00ad]\s*([^\W\d_]+)\b", text))
    return result


def grids(tables):
    # JATS gives article-wide order and no PDF page numbers.
    flat = []
    for table in tables:
        data = table["data"]
        cells = [dict(c, text=normalize(c.get("text", ""))) for c in data["table_cells"]]
        flat.append(dict(data=dict(data, table_cells=cells)))
    return metrics.tables({"tables": flat})


def compare_text(expected, nodes):
    """The same article body measures apply to a published page or a whole article."""
    actual = normalize(" ".join(n["text"] for n in nodes))
    a, b = tokens(expected), tokens(actual)
    cer = Levenshtein.distance(expected, actual) / len(expected)
    ordered = LCSseq.similarity(a, b)
    scores = dict(text=max(0, 1 - cer), words=metrics.match(a, b), order=ordered / max(len(a), len(b)))
    return scores, cer, [len(a), len(b), metrics.overlap(a, b), ordered]


def compare(article, result):
    state = run.status(result)
    if state != "success":
        return dict(outcome=state, scores=dict.fromkeys(FEATURES, 0), artifacts=None)
    doc = result["document"]
    nodes, bounds = scope(article, doc)
    expected = article["text"]
    scores, cer, counts = compare_text(expected, nodes)
    headings = [(normalize(n["text"]), n.get("level", 0)) for n in nodes
                if n["label"] in ("title", "section_header")]
    items = [normalize(n["text"]) for n in nodes if n["label"] == "list_item"]
    hits = metrics.overlap([h for h, _ in article["headings"]], [h for h, _ in headings])
    grid, cells = grids(article["tables"])
    other, values = grids(doc["tables"])
    scores.update(heading_p=hits / max(1, len(headings)), heading_r=hits / len(article["headings"]),
                  level=metrics.match(article["headings"], headings), lists=metrics.match(article["lists"], items),
                  grid=metrics.match(grid, other), table_text=metrics.match(cells, values))
    flags = artifacts(doc, nodes, expected)
    equal = all(v is None or v == 1 for v in scores.values()) and not any(flags.values())
    return dict(outcome="equal" if equal else "different", scores=scores, cer=cer, bounds=bounds,
                headings=[len(article["headings"]), len(headings), hits],
                lists=[len(article["lists"]), len(items)], tables=[len(article["tables"]), len(doc["tables"])],
                tokens=counts, artifacts=flags,
                wrong_level=hits - metrics.overlap(article["headings"], headings))


def summary(rows):
    if not rows:
        raise ValueError("no sources")
    scores = {k: [r["scores"][k] for r in rows if r["scores"][k] is not None] for k in FEATURES}
    errors = Counter(k for r in rows for k, v in r["scores"].items() if v is not None and v != 1)
    errors.update(k for r in rows for k, v in (r["artifacts"] or {}).items() if v)
    for r in rows:
        if "tokens" not in r:
            errors["no output"] += 1
            continue
        if r["wrong_level"]:
            errors["matched heading at wrong level"] += 1
        if r["lists"][0] and not r["lists"][1]:
            errors["no lists found"] += 1
        if r["tables"][0] > r["tables"][1]:
            errors["too few tables"] += 1
        if r["tables"][0] < r["tables"][1]:
            errors["too many tables"] += 1
    return dict(files=len(rows), outcomes=Counter(r["outcome"] for r in rows),
                means={k: statistics.mean(v) if v else None for k, v in scores.items()},
                counts={k: len(v) for k, v in scores.items()}, differences=dict(errors.most_common()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", choices=["docling", "no-ocr", "simple", "model"])
    parser.add_argument("--held", action="store_true")
    args = parser.parse_args()
    rows = []
    for kind, pdf, xml in sources.pairs("held" if args.held else "open"):
        result = run.read(run.output(args.candidate, pdf))
        row = compare(sources.article(xml), result)
        rows.append(dict(file=pdf.name, kind=kind, **row))
        if row["outcome"] != "equal":
            print(pdf.name, row["outcome"], row["scores"]["text"])
    totals = {k: summary([r for r in rows if r["kind"] == k]) for k in sorted({r["kind"] for r in rows})}
    totals["total"] = summary(rows)
    print(totals["total"])
    run.stages.write(run.LOCAL / f"sources{'-held' * args.held}-jats-{args.candidate}.json", dict(summary=totals, files=rows))
    return any(row["outcome"] != "equal" for row in rows)


if __name__ == "__main__":
    sys.exit(main())
