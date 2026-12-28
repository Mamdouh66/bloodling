"""Generate HTML, Markdown and EPUB inputs for cli.py --diff 10 DIR."""
import argparse
import random
from itertools import product
from pathlib import Path
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

LINKS = [
    "https://example.org", "https://münchen.de/straße", "mailto:something@example.org", "#top", "ref.docx#part",
    "https://example.org/foo_(bar)?a=1&amp;b=2", "tel:+123", "https://例子.测试/中文", "https://example.org:443/a%20b",
]
CARET_LINKS = [
    "https://example.org/a^b/zQcaretQz?q=zQcaretQz", "https://example.org/a%5E^b#zQcaretQz",
    "https://example.org/a^b?x=%5E", "https://example.org/a^b/../c", "https://example.org/a^b/c!!",
    "https://example.org/a!^b?y=!^",
]
INLINE = [
    "", " ", " x\ny ", "one <b>two <em>three</em></b> four", "<code> a &lt; b </code>", "before<br>after",
    " a <s>old</s> <ins>new</ins>", "<math><mi>x</mi><mo>=</mo><mn>3</mn></math>", "<span hidden>gone</span>here",
    "<input type=checkbox checked>item", "one <sup>2</sup> <sub>x</sub>", "مرحبا <b>世界</b>",
    "<ruby>字<rt>じ</rt></ruby>", '<span style="font-weight:bold">bold</span>',
] + [f'<a href="{u}">a_b <b>bold</b></a>' for u in LINKS]


def html_cases(count):
    wrappers = [
        "<p>{}</p>", "<h3>{}</h3>", "<pre>{}</pre>", "<figure><p>fig</p><figcaption>{}</figcaption></figure>",
        '<ol start="3"><li>{}</li><li>next<ul><li>nested</li></ul>last</li></ol>',
        "<table><caption>cap</caption><tr><th>head</th></tr><tr><td>{}</td></tr></table>",
        "<dl><dt>{}</dt><dd>def</dd></dl>", "<details><summary>{}</summary><p>info</p></details>",
    ]
    for i, (x, fmt) in enumerate(product(INLINE, wrappers)):
        yield f"inline-{i}", fmt.format(x)
    for seed in range(count):
        rng = random.Random(seed)

        def pick():
            return rng.choice(INLINE)

        body = ""
        for _ in range(3):
            body += rng.choice([
                f"<p>{pick()}</p>", f"<article><header>{pick()}</header><p>{pick()}</p></article>",
                f"<h2>{pick()}</h2>", f"<ol><li><p>{pick()}</p><ul><li>{pick()}</li></ul>{pick()}</li><li>{pick()}</li></ol>",
                f'<table><tr><th>{pick()}</th><th>{pick()}</th></tr><tr><td colspan="2"><p>{pick()}</p><p>{pick()}</p></td></tr></table>',
                f"<blockquote><p>{pick()}</p></blockquote>",
            ])
        yield f"mix-{seed}", body
    for i, url in enumerate(CARET_LINKS):
        yield f"url{i}", f'<p><a href="{url}">link</a></p>'


def markdown_cases():
    runs = [
        "*em*", "a  \nb", "**bold *it***", "***both***", "__a_b__", r"a\_b", "`a_b`",
        "[a *b*](https://example.org/a_b)", "~~gone~~", "a &amp; b", "$x+y$", r"\(x+y\)", "a[^1]",
        "a <sub>x</sub>", "a | b", "**世界**", "\xa0文\xa0", r"\[z\]", "<https://example.org/a_b>",
    ]
    wrappers = [
        "# {}", "- {}\n  - child\n\n  cont", "1. {}\n2. next", "> {}\n> next", "| h | b |\n|---|---|\n| {} | c |",
        "before {} after", "- [x] {}", "{}\n----",
    ]
    for i, (s, fmt) in enumerate(product(runs, wrappers)):
        yield f"mark-{i}", fmt.format(s) + ("\n\n[^1]: footnote" if "[^1]" in s else "")


def books(out):
    container = ('<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles>'
                 '<rootfile full-path="OPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    names = ["a.xhtml", "café.xhtml", "a b.html", "الكتاب.xht", "章節.xhtml"]
    bodies = ["<h1>Start</h1>", "<p>مرحبا 世界</p>", "<ol><li>first</li><li>last</li></ol>",
              '<p>one<a href="n.xhtml#x">[1]</a></p>', "<table><tr><td>cell</td></tr></table>"]
    for i, (name, enc, content) in enumerate(product(names, ["utf8", "utf-16"], bodies)):
        opf = ('<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">'
               '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
               f'<dc:identifier id="bookid">id{i}</dc:identifier><dc:title>Book</dc:title><dc:language>en</dc:language>'
               f'</metadata><manifest><item id="ch1" href="{quote(name)}" media-type="application/xhtml+xml"/>'
               '<item id="n" href="n.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest>'
               '<spine><itemref idref="ch1"/><itemref idref="n"/></spine></package>')
        chapter = ('<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Page</title></head>'
                   f'<body>{content}</body></html>')
        notes = ('<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
                 '<head><title>End</title></head><body><nav epub:type="toc"><ol>'
                 f'<li><a href="{quote(name)}">Start</a></li></ol></nav><p id="x">note</p></body></html>')
        with ZipFile(out / f"book{i}.epub", "w", ZIP_DEFLATED) as z:
            z.writestr("mimetype", "application/epub+zip", compress_type=ZIP_STORED)
            z.writestr("META-INF/container.xml", container)
            z.writestr("OPS/book.opf", opf)
            z.writestr("OPS/" + name, chapter.encode(enc))
            z.writestr("OPS/n.xhtml", notes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--count", type=int, default=150, help="number of mixed HTML documents")
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    for name, body in html_cases(args.count):
        head = "" if name.startswith("url") else "<head><title>Parity</title></head>"
        (args.out / f"{name}.html").write_text(f"<!DOCTYPE html><html>{head}<body>{body}</body></html>", encoding="utf-8")
    for name, body in markdown_cases():
        (args.out / f"{name}.md").write_text(body + "\n", encoding="utf-8")
    books(args.out)


if __name__ == "__main__":
    main()
