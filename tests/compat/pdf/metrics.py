"""Independent comparisons of DoclingDocument content, tree order and structure."""
import re
from collections import Counter, defaultdict

from rapidfuzz.distance import LCSseq, Levenshtein


def clean(text):
    return " ".join(text.split())


def page(item):
    return item.get("prov", [{}])[0]["page_no"] if item.get("prov") else 0


def resolve(doc, ref):
    _, kind, index = ref["$ref"].split("/")
    return doc[kind][int(index)]


def body(doc, include_tables=False):
    """Follow references in tree order. Optionally include tables and captions."""
    stack = [doc["body"]]
    seen = set()
    while stack:
        node = stack.pop()
        if id(node) in seen:
            raise ValueError("repeated node in body")
        seen.add(id(node))
        if node.get("content_layer", "body") != "body":
            continue
        if node.get("self_ref", "").startswith("#/texts/"):
            yield node
        if node["label"] in ("table", "document_index", "picture"):
            if include_tables:
                for ref in node.get("captions", []):
                    yield resolve(doc, ref)
                if node["label"] != "picture":
                    yield node
                for ref in node.get("footnotes", []):
                    yield resolve(doc, ref)
        else:
            stack.extend(resolve(doc, r) for r in reversed(node.get("children", [])))


def value(node):
    if node["label"] in ("table", "document_index"):
        cells = sorted(node["data"]["table_cells"],
                       key=lambda c: (c["start_row_offset_idx"], c["start_col_offset_idx"]))
        return " ".join(c.get("text", "") for c in cells)
    return node["text"]


def all_text(doc):
    return clean(" ".join(value(node) for node in body(doc, include_tables=True)))


def retention(expected, actual, doc):
    """Diagnose text placement without giving credit for a bag of characters."""
    def words(text):
        return Counter(re.findall(r"\w+|[^\w\s]", text))

    def letters(text):
        return Counter(c for c in text if c.isalnum())

    stored = " ".join([n["text"] for n in doc["texts"]] + [value(t) for t in doc["tables"]])
    reference = words(expected)
    return dict(tokens=reference.total(), absent_from_body=(reference - words(actual)).total(),
                absent_from_storage=(reference - words(stored)).total(),
                absent_alphanumeric=(letters(expected) - letters(stored)).total())


def prose(doc):
    # Compare the same reachable text in two orders. A tree-only swap must not
    # change character recognition. Keep pages separate to bound edit distance.
    nodes = list(body(doc))
    ids = {id(node) for node in nodes}
    text, order = defaultdict(list), defaultdict(list)
    for item in doc["texts"]:
        if id(item) in ids:
            text[page(item)].append(item["text"])
    for node in nodes:
        order[page(node)].extend(re.findall(r"\w+|[^\w\s]", node["text"]))
    return {k: clean(" ".join(v)) for k, v in text.items()}, order


def f1(hits, expected, actual):
    return 2 * hits / (expected + actual) if expected + actual else None


def overlap(a, b):
    return sum((Counter(a) & Counter(b)).values())


def match(a, b):
    return f1(overlap(a, b), len(a), len(b))


def features(doc):
    groups = defaultdict(list)
    for item in doc["texts"]:
        label = item["label"]
        key = (page(item), clean(item["text"]))
        if label in ("title", "section_header"):
            groups["heading"].append(key)
            groups["level"].append((*key, item.get("level", 0)))
        elif label == "list_item":
            groups["lists"].append((*key, item.get("enumerated", False), item.get("marker")))
        elif label in ("page_header", "page_footer"):
            groups[label].append(key)
    return groups


def tables(doc):
    """Compare cell rectangles and directed contacts, including merged cells."""
    structure, text = [], []
    per_page = Counter()
    for table in doc["tables"]:
        p = page(table)
        key = (p, per_page[p])
        per_page[p] += 1
        data = table["data"]
        structure.append((key, "shape", data["num_rows"], data["num_cols"]))
        top, left = defaultdict(list), defaultdict(list)
        cells = []
        for cell in data["table_cells"]:
            rect = tuple(cell[f"{edge}_{axis}_offset_idx"] for axis in ("row", "col") for edge in ("start", "end"))
            cells.append(rect)
            top[rect[0]].append(rect)
            left[rect[2]].append(rect)
            structure.append((key, "cell", rect))
            if value := clean(cell.get("text", "")):
                text.append((key, rect, value))
        for rect in cells:
            r, b, c, d = rect
            for other in top[b]:
                if max(c, other[2]) < min(d, other[3]):
                    structure.append((key, "down", rect, other))
            for other in left[d]:
                if max(r, other[0]) < min(b, other[1]):
                    structure.append((key, "right", rect, other))
    return structure, text


def box(doc, picture):
    if not picture.get("prov"):
        return None
    b = picture["prov"][0]["bbox"]
    y, z = b["t"], b["b"]
    if b["coord_origin"] == "BOTTOMLEFT":
        height = doc["pages"][str(page(picture))]["size"]["height"]
        y, z = height - y, height - z
    return b["l"], y, b["r"], z


def iou(a, b):
    if a == b:
        return 1
    if a is None or b is None:
        return 0
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])
    common = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return common / (area(a) + area(b) - common) if common else 0


def pictures(a, b):
    def entries(doc):
        for pic in doc["pictures"]:
            yield page(pic), box(doc, pic), [clean(resolve(doc, x)["text"]) for x in pic.get("captions", [])]

    ref, got = list(entries(a)), list(entries(b))
    pairs = [(iou(x[1], y[1]), i, j) for i, x in enumerate(ref) for j, y in enumerate(got) if x[0] == y[0]]
    used, taken, captions = set(), set(), 0
    for score, i, j in sorted(pairs, reverse=True):
        if score >= .5 and i not in used and j not in taken:
            used.add(i)
            taken.add(j)
            captions += overlap(ref[i][2], got[j][2])
    return (f1(len(used), len(ref), len(got)),
            f1(captions, sum(len(x[2]) for x in ref), sum(len(x[2]) for x in got)))


METRICS = ("text", "all_text", "equal_ws", "order", "heading_p", "heading_r", "level", "lists", "grid",
           "table_text", "pictures", "captions", "page_header", "page_footer", "pages")


def compare(ref, got):
    a, x = prose(ref)
    b, y = prose(got)
    edits = sum(Levenshtein.distance(a.get(k, ""), b.get(k, "")) for k in a.keys() | b.keys())
    chars = sum(map(len, a.values()))
    cer = edits / chars if chars else None
    same = sum(LCSseq.similarity(x[k], y[k]) for k in x.keys() & y.keys())
    tokens = max(sum(map(len, x.values())), sum(map(len, y.values())))
    heads, other = features(ref), features(got)
    hits = overlap(heads["heading"], other["heading"])
    n, m = len(heads["heading"]), len(other["heading"])
    grid_a, text_a = tables(ref)
    grid_b, text_b = tables(got)
    pics, caps = pictures(ref, got)
    text = max(0, 1 - cer) if chars else (0 if edits else None)
    full_a, full_b = all_text(ref), all_text(got)
    full_edits = Levenshtein.distance(full_a, full_b)
    full_cer = full_edits / len(full_a) if full_a else None
    full = max(0, 1 - full_cer) if full_a else (0 if full_b else None)
    scores = dict(text=text, all_text=full, equal_ws=int(a == b) if chars or edits else None,
                  order=same / tokens if tokens else None,
                  heading_p=hits / max(m, 1) if n or m else None, heading_r=hits / max(n, 1) if n or m else None,
                  grid=match(grid_a, grid_b), table_text=match(text_a, text_b), pictures=pics, captions=caps,
                  pages=match(list(ref["pages"]), list(got["pages"])))
    for name in ("lists", "level", "page_header", "page_footer"):
        scores[name] = match(heads[name], other[name])
    return dict(scores=scores, cer=cer, edits=edits, chars=chars, all_cer=full_cer,
                all_edits=full_edits, all_chars=len(full_a),
                retention=retention(full_a, full_b, got),
                headings=[n, m, hits], tables=[len(ref["tables"]), len(got["tables"])],
                page_count=[len(ref["pages"]), len(got["pages"])])
