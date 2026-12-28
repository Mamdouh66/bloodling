"""Compare bloodling with upstream on saved, random and mutated documents.

usage: .venv/bin/python tests/compat/fuzz.py html|md|epub [--cases DIR] [--fuzz N] [--seed S] [--no-build] [--show N]

--cases DIR   run over DIR/*.html and compare with DIR/*.json (see save_cases.py)
--fuzz N      make N documents, convert them with both, and compare
"""
import argparse
import json
import random
import re
import subprocess
import sys
import tempfile
import warnings
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jobs import DATA, ROOT  # noqa: E402
from scratch import scratch  # noqa: E402

warnings.filterwarnings("ignore")
EXE = ROOT / "build" / "tojson"

WORDS = ["a", "b", "word", "two words", "é", "日本", " ", "  ", "\n", " x", "y ", "1", "&amp;", "&nbsp;", "…", "“q”", "x.", "-", "*s*", "_u_"]
INLINE = ["b", "strong", "i", "em", "s", "u", "sub", "sup", "code", "kbd", "span", "a", "a", "label", "small", "q", "var", "del", "font", "x-y"]
BLOCK = ["p", "div", "section", "ul", "ol", "li", "dl", "dt", "dd", "table", "tr", "td", "th", "thead", "tbody", "tfoot", "h1", "h2", "h3", "h5",
         "pre", "figure", "figcaption", "caption", "details", "summary", "footer", "header", "blockquote", "address", "form", "article", "menu",
         "select", "option", "textarea", "button", "fieldset", "stamp", "signature", "body", "center", "inline-formula"]
VOID = ["br", "br", "br", "img", "img", "input", "hr"]
HREFS = ["http://a.b/c", "x.html", "#f", "", " http://e.org ", "mailto:a@b.c", "file:///x/y", "http://é.fr/ü?q=1 2", "javascript:x", "//h/p", "http://"]
ATTRS = {
    "": ['class="info-text"', 'class="checkbox"', 'class="checkbox-container"', 'class="checkbox-label"', 'class="option"', 'class="x checked"',
         'hidden', 'aria-hidden="true"', 'style="display:none"', 'style="display: inline"', 'style="list-style-type: none"', 'id="key1"',
         "style=\"list-style-type: '3) '\"", 'id="key1_value1"', 'id="key1_marker"', 'id="key2"', 'id="key2_value1"', 'class="form_region"', 'lang="de"',
         'class="row_section"', 'data-docling-id="7"', 'id="z"', 'style="visibility: hidden"'],
    "a": [f'href="{h}"' for h in HREFS],
    "img": ['alt="pic"', 'alt=" two  words "', 'src="a.png"', 'alt=""'],
    "input": ['type="checkbox"', 'type="checkbox" checked', 'type="radio"', 'type="hidden"', 'value="v"', 'placeholder="p h"', 'name="n"', 'id="z"',
              'type="text" value="1"', 'aria-labelledby="z key1"'],
    "label": ['for="z"'], "ol": ['start="3"', 'start="0"', 'start="x"'],
    "td": ['colspan="2"', 'rowspan="2"', 'rowspan="3" colspan="2"', 'colspan="0"', 'rowspan="99"'],
    "th": ['colspan="2"', 'rowspan="2"', 'scope="row"', 'scope="col"', 'rowspan="3"'],
    "span": ['data-math-tex="x^2"', 'data-math-tex=" "'], "pre": ['class="language-python"'], "code": ['class="lang-js"', 'class="rust"'],
    "li": ["style=\"list-style-type: 'a.'\"", 'style="list-style-type:none"'],
}
INSIDE = {"ul": ["li"] * 6 + ["ul", "p", "b"], "ol": ["li"] * 6 + ["ol", "div"], "dl": ["dt", "dd", "dt", "dd", "div"],
          "table": ["tr"] * 5 + ["thead", "tbody", "tfoot", "caption"], "thead": ["tr"], "tbody": ["tr", "tr"], "tfoot": ["tr"],
          "tr": ["td", "td", "td", "th", "th"], "figure": ["img", "figcaption", "table", "p"], "select": ["option"], "details": ["summary", "p", "ul"]}


def html_node(rng, depth, inside=None):
    r = rng.random()
    if inside not in INSIDE or r > 0.9:
        if depth <= 0 or r < 0.4:
            return rng.choice(WORDS)
        tag = rng.choice(VOID if r < 0.5 else INLINE if r < 0.75 else BLOCK)
    else:
        tag = rng.choice(INSIDE[inside])
        if depth <= 0:
            return "" if tag not in VOID else f"<{tag}>"
    attrs = ""
    for name, chance in ((tag, 0.45), ("", 0.1)):
        if name in ATTRS:
            while rng.random() < chance:
                attrs += " " + rng.choice(ATTRS[name])
    if tag in VOID:
        return f"<{tag}{attrs}>"
    body = "".join(html_node(rng, depth - 1, tag) for _ in range(rng.choice([0, 1, 1, 2, 3, 4])))
    sep = rng.choice(["", "", "", "\n", " "])
    end = f"</{tag}>" if rng.random() > 0.03 else ""
    return f"<{tag}{attrs}>{sep}{body}{end}{sep}"


def html_doc(rng):
    return "".join(html_node(rng, rng.randint(1, 6)) for _ in range(rng.randint(1, 5)))


def mutate(rng, texts, bits):
    t = rng.choice(texts)
    a = rng.randrange(len(t) + 1)
    t = t[a:a + rng.randint(1, 1500)] if rng.random() < 0.7 else t[:4000]
    for _ in range(rng.randint(0, 5)):
        i = rng.randrange(len(t) + 1)
        k = rng.random()
        if k < 0.4:
            t = t[:i] + rng.choice(bits) + t[i:]
        elif k < 0.7:
            t = t[:i] + t[i + rng.randint(1, 20):]
        else:
            j = rng.randrange(len(t) + 1)
            t = t[:i] + t[j:j + rng.randint(1, 60)] + t[i:]
    return t


MD_BITS = ["\n", "\n\n", "  \n", "\\\n", "*", "**", "_", "__", "`", "``", "```\n", "~~~\n", "> ", "- ", "* ", "+ ", "1. ", "3) ", "    ", "\t", "# ", "## ",
           "### x #\n", "===\n", "---\n", "***\n", "| a | b |\n", "|---|:-:|\n", "| c \\| d | `e|f` |\n", "[x](y)", "[x](<y z> \"t\")", "![i](j.png)", "[r]", "[r][s]",
           "[r]: /u 'v'\n", "<b>", "</b>", "<div>", "</div>\n", "<br>", "<!-- c -->", "<http://a.b>", "http://c.d/e", "www.f.g", "a@b.c", "~~", "\\*", "\\_", "&amp;", "&copy;",
           "&#35;", "$x$", "$$\n", "word", " ", "two words", "é", "日本", "- [ ] ", "- [x] ", "!", "[", "]", "(", ")", "<", ">", "\"", "'", "|", "_a_b", "---", "a_b_c", "<p>x</p>\n",
           "<table><tr><td>1</td></tr></table>\n", "\\", "  - ", "   1. ", "\n    code\n", "<img src=q alt=w>", "\u00a0", "\\(", "\\)", "\\[", "\\]",
           "***", "____", "~~~", "[r]: <", "[r]:", "[R]", "http", "://", "www.", ".b", "@", "&#x41;", "&nbsp;", "\u3000", "1.", "-", "\t- ", "      ", "|-|", "\\|", "<a href='", "/>", "</", "<!--",
           "-->", "<pre>", "</pre>", "\\`", "\u2028", "\x0b", "٣. ", "---\na: 1\n---\n", "- " * 12, "_" * 12, "(b 't')", "[]"]


def md_doc(rng):
    # Half of the documents use only a few of the pieces, so that these meet each other in many ways.
    bits = MD_BITS if rng.random() < 0.5 else [*rng.sample(MD_BITS, rng.randint(2, 8)), "a", "\n"]
    return "".join(rng.choice(bits) + rng.choice(["", "", "", " ", "\n", "x"]) for _ in range(rng.randint(1, 30)))


def upstream(fmt, data):
    import logging

    logging.disable(logging.CRITICAL)
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.document import InputDocument
    if fmt == "html":
        from docling.backend.html_backend import HTMLDocumentBackend as cls
        kind = InputFormat.HTML
    elif fmt == "md":
        from docling.backend.md_backend import MarkdownDocumentBackend as cls
        kind = InputFormat.MD
    else:
        from docling.backend.epub_backend import EpubDocumentBackend as cls
        kind = InputFormat.EPUB
    try:
        d = InputDocument(path_or_stream=BytesIO(data), format=kind, backend=cls, filename="test")
        return cls(in_doc=d, path_or_stream=BytesIO(data)).convert().export_to_dict()
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {str(e)[:100]}"


def ours(fmt, cases):
    """The JSON of each case, or a string that says what went wrong."""
    out = []
    with tempfile.TemporaryDirectory(dir=scratch()) as tmp:
        names = []
        for i, c in enumerate(cases):
            f = Path(tmp) / f"{i}.{fmt}"
            f.write_bytes(c)
            names.append(str(f))
        while len(out) < len(cases):
            r = subprocess.run([str(EXE), fmt, *names[len(out):]], capture_output=True, timeout=120)
            parts = r.stdout.split(b"\n==END==\n")
            for x in parts[:-1]:
                out.append(x.decode() if x.startswith(b"ERROR") else json.loads(x))
            if len(out) < len(cases):
                # The program stopped here, so go on with the next one.
                out.append("CRASH " + r.stderr.decode("utf-8", "replace")[-600:])
    return out


def strip(d):
    if isinstance(d, dict):
        d = {k: v for k, v in d.items() if k not in ("version", "name", "origin")}
    return d


def where(a, b, path=""):
    """The first place where two values differ."""
    if type(a) is not type(b):
        return path, a, b
    if isinstance(a, dict):
        for k in a.keys() | b.keys():
            if a.get(k) != b.get(k):
                return where(a.get(k), b.get(k), f"{path}/{k}")
    if isinstance(a, list):
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return where(x, y, f"{path}/{i}")
        return f"{path} length", len(a), len(b)
    return path, a, b


def is_unsupported(got):
    return isinstance(got, str) and got.startswith("ERROR Error.Unsupported")


def shrink(fmt, data):
    """Take pieces out of a document for as long as both still differ."""
    parts = re.findall(rb"<[^<>]*>|[^<>\s]+|\s+|[<>]", data)
    size = max(len(parts) // 2, 1)
    while True:
        tries = [parts[:i] + parts[i + size:] for i in range(0, len(parts), size)]
        docs = [b"".join(t) for t in tries]
        for t, d, got in zip(tries, docs, ours(fmt, docs)):
            want = upstream(fmt, d)
            if not isinstance(want, str) and not is_unsupported(got) and strip(want) != strip(got):
                parts = t
                break
        else:
            if size == 1:
                return b"".join(parts)
            size = max(size // 2, 1)
        size = min(size, max(len(parts), 1))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("format")
    p.add_argument("--cases", action="append", default=[])
    p.add_argument("--fuzz", type=int, default=0)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--show", type=int, default=5)
    p.add_argument("--shrink", action="store_true", help="cut the documents that differ down to what matters")
    p.add_argument("--no-build", action="store_true")
    o = p.parse_args()
    if not o.no_build:
        subprocess.run(["blood", "build", "docling.tools.tojson.main", "-o", str(EXE)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    shown = 0

    def compare(cases, wants, names):
        nonlocal shown
        same = failed = missing = 0
        for c, want, got, name in zip(cases, wants, ours(o.format, cases), names):
            crash = isinstance(got, str) and got.startswith("CRASH")
            if isinstance(want, str) and not crash:
                failed += 1
                continue
            if is_unsupported(got):
                missing += 1
                continue
            a, b = strip(want), strip(got)
            if a == b:
                same += 1
            elif shown < o.show:
                shown += 1
                if o.shrink:
                    c = shrink(o.format, c)
                    a, b = strip(upstream(o.format, c)), strip(ours(o.format, [c])[0])
                at, x, y = where(a, b) if not isinstance(b, str) else ("", "a document", b)
                print(f"--- {name}: {at}\n  want {str(x)[:300]!r}\n  got  {str(y)[-500:]!r}\n  input {c[:1200]!r}")
        if missing:
            print(f"{missing} need something that is unsupported")
        return same, failed

    for d in o.cases:
        files = sorted(Path(d).glob(f"*.{o.format}"))
        wants = [json.loads(f.with_suffix(".json").read_text()) for f in files]
        same, _ = compare([f.read_bytes() for f in files], wants, [f.name for f in files])
        print(f"{d}: {same}/{len(files)} equal")
    if not o.fuzz:
        return
    rng = random.Random(o.seed)
    texts = [f.read_text("utf-8", "replace") for f in sorted((DATA / o.format / "sources").glob(f"*.{o.format}"))]
    for d in o.cases:
        texts += [f.read_text("utf-8", "replace") for f in sorted(Path(d).glob(f"*.{o.format}"))]
    make = html_doc if o.format == "html" else md_doc
    bits = [html_node(random.Random(i), 1) for i in range(300)] if o.format == "html" else MD_BITS
    cases = [(make(rng) if rng.random() < 0.7 else mutate(rng, texts, bits)).encode("utf-8", "replace") for _ in range(o.fuzz)]
    wants = [upstream(o.format, c) for c in cases]
    same, failed = compare(cases, wants, [f"seed {o.seed} #{i}" for i in range(len(cases))])
    print(f"seed {o.seed}: {same}/{len(cases)} equal, upstream failed on {failed}")


main()
