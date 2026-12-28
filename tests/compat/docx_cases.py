"""Generate small DOCX documents for tests/compat/cli.py.

Run with the reference Python, then run cli.py --diff 12 on the output folder.
Each file is independent and can be reproduced with --only NAME.
"""
import argparse
import io
import random
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Pt

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
FORMATS = ("lowerLetter", "upperRoman", "decimal", "bullet", "decimalZero",
           "chineseCounting", "japaneseCounting", "decimalEnclosedCircle",
           "none", "ordinal", "lowerRoman", "ideographTraditional")


def run(s, props=""):
    return f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{s}</w:t></w:r>'


def para(s, props=""):
    return f"<w:p><w:pPr>{props}</w:pPr>{s}</w:p>"


def num(n, i):
    return f'<w:numPr><w:ilvl w:val="{i}"/><w:numId w:val="{n}"/></w:numPr>'


def style(name):
    return f'<w:pStyle w:val="{name}"/>'


HEADING_NAMES = ("Heading ٣", "４ Heading", "Heading ०५", "Heading 𝟠", "Heading:٢", "Heading 014")


def template():
    d = Document()
    d.add_paragraph("BODY")
    link = d.part.relate_to("https://example.org/hello?q=one", RT.HYPERLINK, is_external=True)
    for base in ("Heading 2", "Normal", "List Number", "Title", "Caption"):
        parent = d.styles[base]
        for j in range(3):
            s = d.styles.add_style("Custom" + base.replace(" ", "") + str(j), WD_STYLE_TYPE.PARAGRAPH)
            s.base_style = parent
            s.font.bold = j == 0
            if j == 1:
                s.font.name = "Courier New"
            parent = s
    for name in HEADING_NAMES:
        d.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    out = io.BytesIO()
    d.save(out)
    with zipfile.ZipFile(out) as z:
        return {k: z.read(k) for k in z.namelist()}, link


def write(parts, dest, body, levels="", override="", notes=False):
    files = parts.copy()
    xml = files["word/document.xml"].decode()
    start = xml.index("<w:p>")
    files["word/document.xml"] = xml[:start] + body + xml[xml.index("</w:p>") + 6:]
    if levels:
        abstract = '<w:abstractNum w:abstractNumId="99">' + levels + '</w:abstractNum>'
        instance = '<w:num w:numId="99"><w:abstractNumId w:val="99"/>' + override + '</w:num>'
        key = "word/numbering.xml"
        files[key] = files[key].decode().replace("<w:num ", abstract + "<w:num ", 1).replace(
            "</w:numbering>", instance + "</w:numbering>")
    if notes:
        key = "word/_rels/document.xml.rels"
        rel = f'<Relationship Id="rIdNotes" Type="{REL}/footnotes" Target="footnotes.xml"/>'
        files[key] = files[key].decode().replace("</Relationships>", rel + "</Relationships>")
        key = "[Content_Types].xml"
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
        part = f'<Override PartName="/word/footnotes.xml" ContentType="{mime}"/>'
        files[key] = files[key].decode().replace("</Types>", part + "</Types>")
        files["word/footnotes.xml"] = (
            f'<w:footnotes xmlns:w="{W}"><w:footnote w:id="1">'
            + para('<w:r><w:footnoteRef/></w:r>' + run("note", "<w:b/>"))
            + para(run("second")) + '</w:footnote></w:footnotes>')
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for path, data in files.items():
            z.writestr(path, data)


def inline(link):
    a, b = run("a"), run("b", "<w:b/>")
    field = lambda kind: f'<w:r><w:fldChar w:fldCharType="{kind}"/></w:r>'
    yield "field", (field("begin") + '<w:r><w:instrText>HYPER</w:instrText></w:r>'
                    '<w:r><w:instrText>LINK "https://example.org/"</w:instrText></w:r>'
                    + field("separate") + a + b + field("end"))
    yield "simple", f'<w:fldSimple w:instr="DATE">{a}{b}</w:fldSimple>'
    yield "link", f'<w:hyperlink r:id="{link}">{a}{b}</w:hyperlink>'
    yield "anchor", f'<w:hyperlink w:anchor="top">{a}{b}</w:hyperlink>'
    yield "insert", f'<w:ins w:id="1" w:author="Pat">{a}{b}</w:ins>'
    yield "delete", '<w:del w:id="2" w:author="Pat"><w:r><w:delText>was</w:delText></w:r></w:del>'
    yield "sdt", f'<w:sdt><w:sdtPr/><w:sdtContent>{a}{b}</w:sdtContent></w:sdt>'
    yield "box", (f'<w:r><w:pict><v:shape style="width:80pt;height:30pt"><v:textbox>'
                  f'<w:txbxContent>{para(a+b)}</w:txbxContent></v:textbox></v:shape></w:pict></w:r>')
    yield "note", '<w:r><w:footnoteReference w:id="1"/></w:r>'
    yield "math", '<m:oMath><m:r><m:t>𝛼+β</m:t></m:r></m:oMath>'
    for font in ("Symbol", "Wingdings", "Arial"):
        yield font, f'<w:r><w:sym w:font="{font}" w:char="F061"/></w:r>'
    for name in ("noBreakHyphen", "softHyphen", "cr", "tab", "br"):
        yield name, f'<w:r><w:t>one</w:t><w:{name}/><w:t>two</w:t></w:r>'


def level(i, fmt, start, pattern):
    return (f'<w:lvl w:ilvl="{i}"><w:start w:val="{start}"/><w:numFmt w:val="{fmt}"/>'
            f'<w:lvlText w:val="{pattern}"/><w:pPr><w:ind w:left="{720*(i+1)}"/></w:pPr></w:lvl>')


def mixed_runs(link, seed):
    """Combine different run formatting, hidden text, and inline structures."""
    props = ["", "<w:b/>", '<w:b w:val="0"/>', '<w:u w:val="double"/>', '<w:vanish/>',
             '<w:rFonts w:ascii="Symbol"/>', '<w:rFonts w:ascii="Courier New"/>',
             '<w:rStyle w:val="Emphasis"/>', '<w:vertAlign w:val="superscript"/>', '<w:strike/><w:i/>']
    texts = ["abc", " ", "  ", "![](_)", " ", " 文 ", "A_a", "foo()", "\xa0", "\xa0α\xa0",
             "ß", "x+y", "é", "مرحبا", "Z"]
    rng = random.Random(seed)
    body = ""
    for j in range(4):
        s = ""
        for k in range(6):
            r = run(rng.choice(texts), rng.choice(props))
            if rng.randrange(3) == 0:
                r = rng.choice([
                    f'<w:hyperlink r:id="{link}">{r}</w:hyperlink>',
                    f'<w:sdt><w:sdtContent>{r}</w:sdtContent></w:sdt>',
                    f'<w:ins w:id="{k+6*j}" w:author="A">{r}</w:ins>',
                    '<m:oMath><m:r><m:t>x</m:t></m:r></m:oMath>', '<w:r><w:br/></w:r>', '<w:r><w:tab/></w:r>',
                ])
            s += r
        body += para(s, rng.choice(["", "", "", style("Heading2"), style("ListNumber"),
                                    style("Caption"), style("CustomNormal1"), num(1, 0)]))
    return body


def cases(link, count):
    for i, name in enumerate(HEADING_NAMES):
        yield f"localized-{i}", (para(run("Section"), style(name.replace(" ", ""))),)
    for name, item in inline(link):
        for context, props in (("plain", ""), ("head", style("Heading2")), ("list", num(5, 0))):
            yield f"{name}-{context}", (para(run("before ") + item + run(" after"), props),)
        yield f"{name}-alone", (para(item),)
    for base in ("Heading2", "Normal", "ListNumber", "Title", "Caption"):
        for j in range(3):
            for text in ("Heading", "def foo():", "A sentence of ordinary prose."):
                yield f"style-{base}-{j}-{text[0]}", (para(run(text), style(f"Custom{base}{j}")),)
    for fmt in FORMATS:
        for start in (0, 1, 27, 101, 1001):
            levels = level(0, fmt, start, "%1)") + level(1, "lowerLetter", 3, "%1.%2.")
            body = "".join(para(run("text"), num(99, i)) for i in (0, 1, 1, 0))
            yield f"num-{fmt}-{start}", (body, levels)
    for seed in range(count):
        yield f"runs-{seed}", (mixed_runs(link, seed),)
        rng = random.Random(seed)
        levels = "".join(level(i, rng.choice(FORMATS), rng.choice((1, 3, 10)),
                               ".".join(f"%{j+1}" for j in range(i+1)) + ")") for i in range(3))
        override = f'<w:lvlOverride w:ilvl="1"><w:startOverride w:val="{seed%5}"/></w:lvlOverride>'
        body = ""
        for j in range(9):
            props = rng.choice(["", "", "", style("Heading1"), style("Caption")])
            n = rng.choice([None, 1, 5, 99, 99, 99])
            if n:
                props += num(n, rng.randrange(3) if n == 99 else 0)
            body += para(run(chr(65+j)) if rng.randrange(5) else "", props)
        yield f"mixed-{seed}", (body, levels, override)


def structured(i):
    d = Document()
    if i < 12:
        t = d.add_table(rows=3, cols=3)
        for j, cell in enumerate(t._cells):
            cell.text = str(j)
        t.cell(0, 0).merge(t.cell(i % 3, 1))
        c = t.cell(0, 0) if i < 6 else t.cell(2, 2)
        c.add_paragraph("one", "List Number")
        c.add_paragraph("two", "List Number")
        t2 = c.add_table(rows=2, cols=2)
        t2.cell(0, 0).merge(t2.cell(1, i % 2)).text = "inner"
    elif i < 18:
        p = d.add_paragraph("before ")
        runs = [p.add_run("α"), p.add_run("two"), p.add_run("三")]
        runs[1].bold = True
        d.add_comment(runs[i % 3:], text="first\nsecond", author="Pat", initials="P")
        p.add_run(" after")
        if i >= 15:
            d.add_comment(runs[:1], text="another", author="Lee")
    else:
        for j in range(3):
            s = d.sections[0] if not j else d.add_section()
            s.different_first_page_header_footer = bool(i % 2)
            s.header.is_linked_to_previous = bool(j and i % 3)
            s.header.paragraphs[0].text = f"Header {j}"
            s.first_page_footer.paragraphs[0].text = "First"
            s.footer.add_table(rows=1, cols=1, width=Pt(100)).cell(0, 0).text = str(j)
            d.add_paragraph("body", style="List Number" if i % 4 else "Normal")
    return d


def sections(write_case):
    """Documents with sections in odd places. Each header has its own text, so the output shows which ones count."""
    d = Document()
    d.add_paragraph("BODY")
    ids = []
    for i in range(3):
        section = d.sections[0] if not i else d.add_section()
        section.header.is_linked_to_previous = False
        section.header.paragraphs[0].text = f"Header {i}"
        ids.append(section._sectPr.headerReference_lst[0].rId)
    out = io.BytesIO()
    d.save(out)
    with zipfile.ZipFile(out) as z:
        parts = {k: z.read(k) for k in z.namelist()}
    text = para(run("text"))

    def save(name, *body):
        files = parts.copy()
        xml = files["word/document.xml"].decode()
        files["word/document.xml"] = xml[:xml.index("<w:body>") + 8] + "".join(body) + "</w:body></w:document>"
        write_case(name, files)

    def sect(i=None, inner="", kind="default"):
        ref = "" if i is None else f'<w:headerReference w:type="{kind}" r:id="{ids[i]}"/>'
        return f"<w:sectPr>{ref}{inner}</w:sectPr>"

    def change(i=None):
        return f'<w:sectPrChange w:id="9" w:author="Pat">{sect(i)}</w:sectPrChange>'

    def control(s):
        return f"<w:sdt><w:sdtContent>{s}</w:sdtContent></w:sdt>"

    def table(s):
        return f"<w:tbl><w:tr><w:tc>{s}</w:tc></w:tr></w:tbl>"

    title = "<w:titlePg/>"
    save("change", text, para("", sect(0, change())), text, sect())
    save("change-refs", text, para("", sect(0, change(1))), text, sect())
    save("change-last", text, para("", sect(0)), text, sect(1, change(2)))
    save("change-twice", para("", sect(0)), para("", sect(1, change())), text, sect(None, change()))
    save("control", control(para("", sect(0))), text, sect())
    save("control-own", control(para("", sect(0))), text, sect(1))
    save("control-title", control(para("", sect(0, title, "first"))), text, sect(1))
    save("control-first", control(para("", sect(0, "", "first"))), text, sect(1, title))
    save("table", table(para("", sect(0))), text, sect())
    save("table-between", para("", sect(0)), table(para("", sect(1))), text, sect())
    save("insert", "<w:ins>" + para("", sect(0)) + "</w:ins>", text, sect(2))
    save("types", para("", sect(0, "", "odd")), text, sect(1, f'<w:headerReference w:type="default" r:id="{ids[2]}"/>'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--count", type=int, default=100, help="number of seeds per mixed case type")
    p.add_argument("--only", help="one file stem")
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    parts, link = template()
    for name, params in cases(link, args.count):
        if not args.only or name == args.only:
            write(parts, args.out / f"{name}.docx", *params, notes=name.startswith("note-"))
    for i in range(30):
        name = f"structured-{i}"
        if not args.only or name == args.only:
            structured(i).save(args.out / f"{name}.docx")

    def write_case(name, files):
        name = f"sections-{name}"
        if not args.only or name == args.only:
            with zipfile.ZipFile(args.out / f"{name}.docx", "w", zipfile.ZIP_DEFLATED) as z:
                for path, data in files.items():
                    z.writestr(path, data)

    sections(write_case)


if __name__ == "__main__":
    main()
