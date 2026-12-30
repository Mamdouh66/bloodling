"""Hand-made hostile files and growing inputs for build/bloodling.

usage: python3 tests/compat/limits.py [--exe PATH] [--only TEXT] [--keep DIR]

Prints status, seconds and memory of every fixed case, then the time of every growing input at sizes 1, 2, 4 and 8.
A line that starts with "!!" is a finding: a crash, over 10 s, over 2 GB, or a time that grows like the square.
hostile.py damages real files at random; this one has the values and sizes that random damage seldom finds. Outputs go
to /dev/null, and each input is deleted after its run. Run it under `heavy`.
"""
import argparse
import io
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OFFICE = 'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0" xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"'
MIME = {"odt": "text", "ods": "spreadsheet", "odp": "presentation"}
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PML = "http://schemas.openxmlformats.org/presentationml/2006/main"


def pack(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


def odf(kind, body, styles="", auto=""):
    mime = f"application/vnd.oasis.opendocument.{MIME[kind]}"
    return pack({
        "mimetype": mime,
        "META-INF/manifest.xml": f'{HEAD}<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2"><manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/><manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/></manifest:manifest>',
        "content.xml": f'{HEAD}<office:document-content {OFFICE} office:version="1.2"><office:automatic-styles>{auto}</office:automatic-styles><office:body><office:{MIME[kind]}>{body}</office:{MIME[kind]}></office:body></office:document-content>',
        "styles.xml": f'{HEAD}<office:document-styles {OFFICE} office:version="1.2"><office:styles>{styles}</office:styles></office:document-styles>',
    })


def xlsx(sheet, shared="", styles="", extra=None, sheets=1):
    names = range(1, sheets + 1)
    return pack({
        "[Content_Types].xml": f'{HEAD}<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>' + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in names) + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/><Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>',
        "_rels/.rels": f'{HEAD}<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'{HEAD}<workbook xmlns="{S}" xmlns:r="{R}"><sheets>' + "".join(f'<sheet name="S{i}" sheetId="{i}" r:id="rId{i}"/>' for i in names) + '</sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'{HEAD}<Relationships xmlns="{P}">' + "".join(f'<Relationship Id="rId{i}" Type="{R}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in names) + f'<Relationship Id="rId9001" Type="{R}/styles" Target="styles.xml"/><Relationship Id="rId9002" Type="{R}/sharedStrings" Target="sharedStrings.xml"/></Relationships>',
        "xl/styles.xml": styles or f'{HEAD}<styleSheet xmlns="{S}"><fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts><fills count="1"><fill><patternFill patternType="none"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs></styleSheet>',
        "xl/sharedStrings.xml": f'{HEAD}<sst xmlns="{S}">{shared}</sst>',
        **{f"xl/worksheets/sheet{i}.xml": f'{HEAD}<worksheet xmlns="{S}" xmlns:r="{R}">{sheet}</worksheet>' for i in names},
        **(extra or {}),
    })


def pptx(shapes, slides=1, layout="", xfrm=""):
    tree = f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>%s</p:spTree></p:cSld>'
    ns = f'xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{PML}"'
    names = range(1, slides + 1)
    over = "application/vnd.openxmlformats-officedocument.presentationml."
    return pack({
        "[Content_Types].xml": f'{HEAD}<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="{over}presentation.main+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{over}slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{over}slideLayout+xml"/>' + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{over}slide+xml"/>' for i in names) + "</Types>",
        "_rels/.rels": f'{HEAD}<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/officeDocument" Target="ppt/presentation.xml"/></Relationships>',
        "ppt/presentation.xml": f'{HEAD}<p:presentation {ns}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId9001"/></p:sldMasterIdLst><p:sldIdLst>' + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i}"/>' for i in names) + '</p:sldIdLst><p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',
        "ppt/_rels/presentation.xml.rels": f'{HEAD}<Relationships xmlns="{P}">' + "".join(f'<Relationship Id="rId{i}" Type="{R}/slide" Target="slides/slide{i}.xml"/>' for i in names) + f'<Relationship Id="rId9001" Type="{R}/slideMaster" Target="slideMasters/slideMaster1.xml"/></Relationships>',
        "ppt/slideMasters/slideMaster1.xml": f'{HEAD}<p:sldMaster {ns}>{tree % layout}<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>',
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": f'{HEAD}<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>',
        "ppt/slideLayouts/slideLayout1.xml": f'{HEAD}<p:sldLayout {ns}>{tree % layout}</p:sldLayout>',
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": f'{HEAD}<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>',
        **{f"ppt/slides/slide{i}.xml": f"{HEAD}<p:sld {ns}>{tree % shapes}</p:sld>" for i in names},
        **{f"ppt/slides/_rels/slide{i}.xml.rels": f'{HEAD}<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>' for i in names},
    })


def shape(body, xfrm='<a:xfrm><a:off x="1000" y="1000"/><a:ext cx="5000000" cy="500000"/></a:xfrm>', nv="", n=2):
    return f'<p:sp><p:nvSpPr><p:cNvPr id="{n}" name="s{n}"/><p:cNvSpPr/><p:nvPr>{nv}</p:nvPr></p:nvSpPr><p:spPr>{xfrm}</p:spPr><p:txBody><a:bodyPr/><a:lstStyle/>{body}</p:txBody></p:sp>'


def grid(rows, cols="", merges=""):
    return f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="t"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="0" y="0"/><a:ext cx="100" cy="100"/></p:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr/><a:tblGrid>{cols}</a:tblGrid>{rows}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'


def tc(text, props=""):
    return f"<a:tc {props}><a:txBody><a:bodyPr/><a:p><a:r><a:t>{text}</a:t></a:r></a:p></a:txBody><a:tcPr/></a:tc>"


def jats(body):
    return ('<?xml version="1.0"?>\n<!DOCTYPE article PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Archiving and Interchange DTD v1.2 20190208//EN" "JATS-archivearticle1.dtd">\n'
            f'<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><title-group><article-title>T</article-title></title-group></article-meta></front><body><sec><title>S</title>{body}</sec></body></article>').encode()


def docx(body, links="", folder="word", **parts):
    ns = f'xmlns:w="{W}" xmlns:a="{A}" xmlns:r="{R}" xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"'
    return pack({
        "[Content_Types].xml": f'{HEAD}<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/{folder}/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": f'{HEAD}<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/officeDocument" Target="{folder}/document.xml"/></Relationships>',
        f"{folder}/_rels/document.xml.rels": f'{HEAD}<Relationships xmlns="{P}">' + "".join(f'<Relationship Id="{k}" Type="{R}/{k}" Target="{k}.xml"/>' for k in parts) + links + "</Relationships>",
        f"{folder}/document.xml": f"{HEAD}<w:document {ns}><w:body>{body}</w:body></w:document>",
        **{f"{folder}/{k}.xml": HEAD + v.replace(">", f" {ns}>", 1) for k, v in parts.items()},
    })


def numbered(num, level):
    return f'<w:p><w:pPr><w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{num}"/></w:numPr></w:pPr><w:r><w:t>x</w:t></w:r></w:p>'


def numbering(n, level):
    """N lists with one definition, which comes after N others."""
    return ("<w:numbering>" + "<w:abstractNum/>" * n + f'<w:abstractNum w:abstractNumId="7"><w:lvl w:ilvl="{level}"><w:start w:val="1"/></w:lvl></w:abstractNum>'
            + "".join(f'<w:num w:numId="{i}"><w:abstractNumId w:val="7"/></w:num>' for i in range(n)) + "</w:numbering>")


def chart(n):
    points = "".join(f'<c:pt idx="{i}"><c:v>{i}</c:v></c:pt>' for i in range(n))
    return f"<c:chartSpace><c:chart><c:plotArea><c:barChart><c:ser><c:cat><c:strLit>{points}</c:strLit></c:cat><c:val><c:numLit>{points}</c:numLit></c:val></c:ser></c:barChart></c:plotArea></c:chart></c:chartSpace>"


def picture(field, entry, n):
    """A DoclingDocument with a picture that has N times the same entry in a list."""
    return ('{"schema_name": "DoclingDocument", "name": "x", "body": {"self_ref": "#/body", "children": [{"$ref": "#/texts/0"}, {"$ref": "#/pictures/0"}]}, '
            '"texts": [{"self_ref": "#/texts/0", "parent": {"$ref": "#/body"}, "label": "text", "orig": "a", "text": "a"}], '
            '"pictures": [{"self_ref": "#/pictures/0", "parent": {"$ref": "#/body"}, "label": "picture", "%s": [%s]}]}' % (field, ", ".join([entry] * n))).encode()


def masters(n):
    """N paragraphs with the last one of N page styles."""
    pages = "".join(f'<style:master-page style:name="m{i}"/>' for i in range(n))
    file = odf("odt", '<text:p text:style-name="p">a</text:p>' * n, "", f'<style:style style:name="p" style:family="paragraph" style:master-page-name="m{n - 1}"/>')
    with zipfile.ZipFile(io.BytesIO(file)) as z:
        files = {name: z.read(name).decode() for name in z.namelist()}
    files["styles.xml"] = files["styles.xml"].replace("</office:styles>", f"</office:styles><office:master-styles>{pages}</office:master-styles>")
    return pack(files)


def uspto(body):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE us-patent-application SYSTEM "us-patent-application-v46-2022-02-17.dtd" [ ]>\n'
            '<us-patent-application lang="EN"><us-bibliographic-data-application><invention-title id="d2e43">T</invention-title></us-bibliographic-data-application>'
            f'<abstract id="abstract"><p id="p-0001">abs</p></abstract><description id="description">{body}</description><claims id="claims"><claim id="CLM-1" num="1"><claim-text>1. A thing.</claim-text></claim></claims></us-patent-application>').encode()


def cals(rows, cols=2):
    return f'<p id="p"><tables id="T"><table frame="none"><tgroup cols="{cols}"><colspec colname="c1"/><colspec colname="c2"/><tbody>{rows}</tbody></tgroup></table></tables></p>'


def html_table(rows):
    return f"<table-wrap id='t'><table>{rows}</table></table-wrap>"


def cell(text, attrs=""):
    return f'<table:table-cell office:value-type="string" {attrs}><text:p>{text}</text:p></table:table-cell>'


def table(rows, head=""):
    return f'<table:table table:name="T">{head}{rows}</table:table>'


def row(cells, attrs=""):
    return f"<table:table-row {attrs}>{cells}</table:table-row>"


def nest(tag, n, inner="x", attrs=""):
    return f"<{tag}{attrs}>" * n + inner + f"</{tag.split()[0]}>" * n


BIG = ("1048576", "2147483647", "4294967296", "9223372036854775807", "18446744073709551615", "-1", "0", "1e9", "x", "")


def fixed():
    for v in BIG:
        for kind in ("ods", "odt"):
            yield f"rows-{v}.{kind}", odf(kind, table(row(cell("a") + cell("b"), f'table:number-rows-repeated="{v}"') + row(cell("c"))))
            yield f"cols-{v}.{kind}", odf(kind, table(row(cell("a", f'table:number-columns-repeated="{v}"') + cell("b")) + row(cell("c"))))
            yield f"span-{v}.{kind}", odf(kind, table(row(cell("a", f'table:number-columns-spanned="{v}" table:number-rows-spanned="{v}"') + cell("b")) + row(cell("c"))))
            yield f"both-{v}.{kind}", odf(kind, table(row(cell("a", f'table:number-columns-repeated="{v}"'), f'table:number-rows-repeated="{v}"') + row(cell("c"))))
        yield f"space-{v}.odt", odf("odt", f'<text:p>a<text:s text:c="{v}"/>b</text:p><text:h text:outline-level="{v}">H</text:h><text:list text:start-value="{v}"><text:list-item text:start-value="{v}"><text:p>i</text:p></text:list-item></text:list>')
        yield f"column-{v}.ods", odf("ods", table(row(cell("a")), f'<table:table-column table:number-columns-repeated="{v}"/>'))
        yield f"ref-{v}.xlsx", xlsx(f'<dimension ref="A1:XFD{v}"/><sheetData><row r="{v}"><c r="A{v}"><v>1</v></c><c r="B{v}"><v>2</v></c></row><row r="1"><c r="A1"><v>{v}</v></c></row></sheetData><mergeCells><mergeCell ref="A1:XFD{v}"/></mergeCells>')
        yield f"index-{v}.xlsx", xlsx(f'<sheetData><row r="1"><c r="A1" t="s"><v>{v}</v></c><c r="B1" s="{v}"><v>1</v></c><c r="C1" t="d"><v>{v}</v></c><c r="D1" t="b"><v>{v}</v></c></row></sheetData>')
        yield f"grid-{v}.pptx", pptx(grid(f'<a:tr h="1">{tc("a", chr(103) + "ridSpan=" + chr(34) + v + chr(34) + " rowSpan=" + chr(34) + v + chr(34))}{tc("b")}</a:tr>', "<a:gridCol w='1'/>" * 2))
        yield f"xfrm-{v}.pptx", pptx(shape("<a:p><a:r><a:t>x</a:t></a:r></a:p>", f'<a:xfrm rot="{v}"><a:off x="{v}" y="{v}"/><a:ext cx="{v}" cy="{v}"/></a:xfrm>') + shape(f'<a:p><a:pPr lvl="{v}"><a:buAutoNum type="arabicPeriod" startAt="{v}"/></a:pPr><a:r><a:t>y</a:t></a:r></a:p>', n=3))
        yield f"span-{v}.nxml", jats(html_table(f'<tr><td colspan="{v}" rowspan="{v}">a</td><td>b</td></tr><tr><td>c</td></tr>'))
        yield f"cals-{v}.xml", uspto(cals(f'<row><entry morerows="{v}" namest="c1" nameend="c2">a</entry><entry colname="c{v}">b</entry></row><row><entry>c</entry></row>', v))
        yield f"adoc-{v}.asciidoc", f'= T\n\n[cols="{v}*"]\n|===\n|a |b\n{v}+|c\n.{v}+|d\n{v}*|e\n|===\n\n[start={v}]\n. one\n'.encode()
        yield f"tex-{v}.tex", (r"\begin{document}\begin{tabular}{*{%s}{l}}\multicolumn{%s}{c}{a} & \multirow{%s}{*}{b}\\ c & d\\\end{tabular}\begin{enumerate}\setcounter{enumi}{%s}\item[%s] x\item y\end{enumerate}\end{document}" % (v, v, v, v, v)).encode()
        yield f"time-{v}.vtt", f"WEBVTT\n\n{v}:00:00.000 --> {v}:00:01.000 position:{v}% line:{v}\n<v A>x</v>\n\n00:00.000 --> 00:01.000\ny\n".encode()
    # many full-size tables in a small file
    full = table(row(cell("a", 'table:number-columns-repeated="1000"'), 'table:number-rows-repeated="1000"'))
    yield "many-full.ods", odf("ods", full * 60)
    yield "many-full.odt", odf("odt", full * 60)
    yield "many-merge.xlsx", xlsx('<sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData><mergeCells>' + '<mergeCell ref="A1:XFD1048576"/>' * 2000 + "</mergeCells>")
    yield "corners.xlsx", xlsx('<sheetData><row r="1"><c r="A1"><v>1</v></c></row><row r="1048576"><c r="XFD1048576"><v>1</v></c></row></sheetData>')
    yield "diagonal.xlsx", xlsx("<sheetData>" + "".join(f'<row r="{i}"><c r="{col(i)}{i}"><v>{i}</v></c></row>' for i in range(1, 16000)) + "</sheetData>")
    yield "wide-merge.xlsx", xlsx('<sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData><mergeCells>' + "".join(f'<mergeCell ref="A{i}:XFD{i + 900}"/>' for i in range(1, 100000, 1000)) + "</mergeCells>", sheets=20)
    # repeated text: a few hundred bytes of ZIP that ask for gigabytes
    long = '<table:table-cell office:value-type="string"><text:p>%s</text:p></table:table-cell>'
    for kind in ("ods", "odt"):
        yield f"repeat-text.{kind}", odf(kind, table(row(long % ("x" * 60000), 'table:number-rows-repeated="100000"')))
        yield f"repeat-rich.{kind}", odf(kind, table(row(long % f'<text:a xlink:href="u">{"x" * 20000}</text:a>', 'table:number-rows-repeated="100000"')))
    yield "shared-text.xlsx", xlsx("<sheetData>" + "".join(f'<row r="{i}"><c r="A{i}" t="s"><v>0</v></c></row>' for i in range(1, 100000)) + "</sheetData>", f"<si><t>{'x' * 32000}</t></si>")
    # cycles
    cyc = "".join(f'<style:style style:name="s{i}" style:family="paragraph" style:parent-style-name="s{(i + 1) % 5}"/>' for i in range(5))
    yield "cycle.odt", odf("odt", '<text:p text:style-name="s0">a</text:p>', cyc)
    yield "self.odt", odf("odt", '<text:p text:style-name="a">a</text:p><text:p text:style-name="b"><text:span text:style-name="b">a</text:span></text:p>',
                          '<style:style style:name="b" style:family="text" style:parent-style-name="b"/>', '<style:style style:name="a" style:family="paragraph" style:parent-style-name="a"/>')
    yield "macro-cycle.tex", rb"\newcommand{\a}{\b\b}\newcommand{\b}{\a\a}\def\c{\c x}\begin{document}\a \b \c\end{document}"
    yield "macro-bomb.tex", ("".join(f"\\newcommand{{\\m{chr(97 + i)}}}{{{(chr(92) + 'm' + chr(98 + i)) * 10}}}\n" for i in range(12)) + r"\newcommand{\mm}{lots}\begin{document}\ma\end{document}").encode()
    yield "macro-env.tex", (r"\def\be{\begin{x}}" * 400 + r"\begin{document}" + r"\be " * 5000 + r"\end{document}").encode()
    yield "attr-cycle.asciidoc", b"= T\n:a: {b}{b}\n:b: {a}{a}\n\n{a} {b}\n"
    # nesting
    for n in (90, 300, 3000, 100000):
        yield f"nest-{n}.nxml", jats(nest("sec", n, "<title>x</title><p>y</p>"))
        yield f"nest-list-{n}.nxml", jats(nest("list><list-item", n, "<p>y</p>").replace("</list>", "</list-item></list>"))
        yield f"nest-inline-{n}.nxml", jats("<p>" + nest("italic", n) + "</p>")
        yield f"nest-table-{n}.nxml", jats(html_table("<tr><td>" + "<table><tr><td>" * n + "x" + "</td></tr></table>" * n + "</td></tr>"))
        yield f"nest-math-{n}.nxml", jats('<disp-formula><mml:math xmlns:mml="http://www.w3.org/1998/Math/MathML">' + nest("mml:mrow", n, "<mml:mi>x</mml:mi>") + "</mml:math></disp-formula>")
        yield f"nest-math-{n}.xml", uspto('<p id="p"><maths><math>' + nest("msqrt", n, "<mi>x</mi>") + "</math></maths></p>")
        yield f"nest-{n}.xml", uspto('<p id="p">' + nest("b", n) + "</p>" + nest("ul><li", n).replace("</ul>", "</li></ul>"))
        yield f"nest-span-{n}.odt", odf("odt", "<text:p>" + nest("text:span", n) + "</text:p>")
        yield f"nest-list-{n}.odt", odf("odt", "<text:list><text:list-item>" * n + "<text:p>x</text:p>" + "</text:list-item></text:list>" * n)
        yield f"nest-section-{n}.odt", odf("odt", nest("text:section", n, "<text:p>x</text:p>"))
        yield f"nest-table-{n}.odt", odf("odt", "<table:table><table:table-row><table:table-cell>" * n + "<text:p>x</text:p>" + "</table:table-cell></table:table-row></table:table>" * n)
        yield f"nest-group-{n}.odp", odf("odp", '<draw:page draw:name="p">' + nest("draw:g", n, "<draw:frame><draw:text-box><text:p>x</text:p></draw:text-box></draw:frame>") + "</draw:page>")
        yield f"nest-group-{n}.pptx", pptx(nest("p:grpSp", n, shape("<a:p><a:r><a:t>x</a:t></a:r></a:p>")))
        yield f"nest-{n}.tex", (r"\begin{document}" + r"\begin{itemize}\item " * n + "x" + r"\end{itemize}" * n + "{" * n + "y" + "}" * n + "$" + r"\frac{" * n + "$" + r"\end{document}").encode()
        yield f"nest-{n}.asciidoc", ("= T\n\n" + "".join("*" * i + f" x{i}\n" for i in range(1, min(n, 2000))) + "\n" + "*_" * n + "x" + "_*" * n + "\n\n" + "====\n" * n).encode()
        yield f"nest-{n}.vtt", ("WEBVTT\n\n00:00.000 --> 00:01.000\n" + "<b><i>" * n + "x" + "</i></b>" * n + "\n").encode()
    for ext in ("tex", "xlsx", "csv", "vtt", "pptx", "asciidoc", "nxml", "xml", "odt", "ods", "odp", "txt"):
        yield f"empty.{ext}", b""
        yield f"nul.{ext}", b"\0" * 5000
        yield f"ff.{ext}", b"\xff" * 5000
        yield f"bom.{ext}", b"\xef\xbb\xbf"
        yield f"u16.{ext}", "a,b\n1,2\n".encode("utf-16")


def col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def growing():
    """name, base count, and a function from a count to a file. Eight times the base is a few MB."""
    def lines(unit, before="", after=""):
        return lambda n: (before + unit * n + after).encode()
    yield "csv-quotes.csv", 100000, lines('"a""b",')
    yield "csv-open.csv", 100000, lines('"a\n')
    yield "csv-wide.csv", 100000, lines("a;b|c\t")
    yield "csv-rows.csv", 60000, lines("a,b,c\n")
    yield "csv-sniff.csv", 60000, lines("'a',\n")
    yield "vtt-cues.vtt", 20000, lines("00:00.000 --> 00:01.000\n<v A>x</v> <b>y</b>\n\n", "WEBVTT\n\n")
    yield "vtt-open.vtt", 100000, lines("<b>", "WEBVTT\n\n00:00.000 --> 00:01.000\n")
    yield "vtt-lt.vtt", 200000, lines("<", "WEBVTT\n\n00:00.000 --> 00:01.000\n")
    yield "vtt-note.vtt", 50000, lines("NOTE x\n\n", "WEBVTT\n\n")
    for name, unit in {"para": "a *b* _c_ `d` #e# x\n\n", "star": "*a ", "under": "_", "tick": "`a", "caret": "^a~", "bracket": "[", "link": "http://a[", "linkx": "link:a[b ",
                       "attr": "{a", "xref": "<<a", "anchor": "[[a", "list": "* a\n", "deflist": "a:: b\n", "olist": ". a\n+\nb\n", "head": "== a\n\n", "sep": "----\n", "tab": "|===\n",
                       "cells": "|a ", "img": "image::a[\n", "plus": "+a", "hash": "#a", "pass": "+++a", "quote": "\"`a", "macro": "footnote:[a", "comment": "////\n", "attrs": ":a: b\n", "cont": "a\n+\n"}.items():
        yield f"adoc-{name}.asciidoc", 40000, lines(unit, "= T\n\n")
    yield "adoc-table.asciidoc", 20000, lines("|a |b\n", "= T\n\n|===\n", "|===\n")
    yield "adoc-use.asciidoc", 4000, lambda n: ("= T\n" + "".join(f":a{i}: v{i}\n" for i in range(n)) + "\n" + "".join(f"{{a{i}}} " for i in range(n))).encode()
    for name, unit in {"open": "{", "bopen": "[", "sq": r"\sqrt[", "frac": r"\frac{a", "newenv": r"\newenvironment{a}{\begin{b}}", "begin": r"\begin{a}", "end": r"\end{a}", "dollar": "$a", "ddollar": "$$a$",
                       "item": r"\item a ", "verb": r"\verb|a", "input": r"\input{", "inopt": r"\includegraphics[", "def": r"\def\a", "newc": r"\newcommand{\a}{", "sec": "\\section{a}\n\nb\n\n", "comment": "%a\n",
                       "href": r"\href{a}{b", "cite": r"\cite{a} ", "foot": r"\footnote{a} ", "ref": r"\ref{a}", "par": "a\n\n", "accent": r"\'e", "text": r"\textbf{a} ", "ens": r"\ensuremath{a} "}.items():
        yield f"tex-{name}.tex", 8000, lines(unit, r"\begin{document}")
    yield "tex-table.tex", 10000, lines("a & b \\\\\n", r"\begin{document}\begin{tabular}{ll}", r"\end{tabular}\end{document}")
    yield "tex-bib.tex", 5000, lines("\\bibitem{a} b\n", r"\begin{document}\begin{thebibliography}{9}", r"\end{thebibliography}\end{document}")
    yield "tex-defs.tex", 500, lambda n: ("".join(f"\\newcommand{{\\{letters(i)}}}{{x{i}}}\n" for i in range(n)) + r"\begin{document}" + "".join(f"\\{letters(i)} " for i in range(n)) + r"\end{document}").encode()
    yield "tex-gls.tex", 1000, lambda n: ("".join(f"\\newacronym{{k{i}}}{{A}}{{B}}\n" for i in range(n)) + r"\begin{document}" + "".join(f"\\gls{{k{i}}} " for i in range(n)) + r"\end{document}").encode()
    yield "tex-list.tex", 5000, lines("\\item a\n\nb\n", r"\begin{document}\begin{enumerate}", r"\end{enumerate}\end{document}")
    for name, unit in {"p": "<p>a <italic>b</italic> <xref ref-type='bibr' rid='b1'>1</xref></p>", "sec": "<sec><title>a</title><p>b</p></sec>", "fig": "<fig id='f'><label>1</label><caption><p>c</p></caption></fig>",
                       "tab": html_table("<tr><td>a</td></tr>"), "list": "<list><list-item><p>a</p></list-item></list>", "eq": "<disp-formula><tex-math>a</tex-math></disp-formula>", "fn": "<fn-group><fn><p>a</p></fn></fn-group>"}.items():
        yield f"jats-{name}.nxml", 4000, lambda n, unit=unit: jats(unit * n)
    yield "jats-inline.nxml", 20000, lambda n: jats("<p>" + "a <bold>b</bold> <ext-link xlink:href='u'>c</ext-link> " * n + "</p>")
    yield "jats-rows.nxml", 10000, lambda n: jats(html_table("<tr><td>a</td><td rowspan='2'>b</td></tr>" * n))
    yield "jats-rowspan.nxml", 1500, lambda n: jats(html_table("<tr><td rowspan='1500'>b</td></tr>" * n))
    yield "jats-refs.nxml", 4000, lambda n: jats("<p>a</p>").replace(b"</body>", b"</body><back><ref-list>" + b"".join(b"<ref id='b%d'><mixed-citation>x <year>1999</year></mixed-citation></ref>" % i for i in range(n)) + b"</ref-list></back>")
    yield "jats-authors.nxml", 3000, lambda n: jats("<p>a</p>").replace(b"</title-group>", b"</title-group><contrib-group>" + b"".join(b"<contrib contrib-type='author'><name><surname>A%d</surname><given-names>B</given-names></name><xref ref-type='aff' rid='a%d'/></contrib>" % (i, i) for i in range(n)) + b"".join(b"<aff id='a%d'>U</aff>" % i for i in range(n)) + b"</contrib-group>")
    yield "uspto-p.xml", 10000, lambda n: uspto('<heading level="1">H</heading><p id="p">a <b>b</b> <figref idref="d">1</figref></p>' * n)
    yield "uspto-rows.xml", 8000, lambda n: uspto(cals("<row><entry>a</entry><entry>b</entry></row>" * n))
    yield "uspto-tables.xml", 1500, lambda n: uspto(cals("<row><entry>a</entry><entry>b</entry></row>") * n)
    yield "uspto-cols.xml", 100, lambda n: uspto('<p id="p"><tables id="T">\n<table frame="none"><tgroup cols="1">' + '<colspec colwidth="7pt"/>' * 1000 + "<tbody><row>" + ('<entry namest="1" nameend="1000">' + "t" * 1000 + "</entry>") * n + "</row></tbody></tgroup></table></tables></p>")
    yield "jats-rowspans.nxml", 2000, lambda n: jats(html_table("<tr><td rowspan='65534'>b</td></tr>" * n))
    yield "adoc-copies.adoc", 10, lambda n: ("= T\n\n|===\n" + ("1000*|" + "y" * 10000 + "\n") * n + "|===\n").encode()
    yield "adoc-rowspans.adoc", 2000, lambda n: ('= T\n\n[cols="1"]\n|===\n' + ".65534+|x\n" * n + "|===\n").encode()
    yield "uspto-more.xml", 1000, lambda n: uspto(cals('<row><entry morerows="900">a</entry></row>' * n))
    yield "uspto-math.xml", 2000, lambda n: uspto('<p id="p"><maths><math><mi>x</mi><mo>=</mo><mfrac><mi>a</mi><mi>b</mi></mfrac></math></maths></p>' * n)
    yield "uspto-ent.xml", 40000, lambda n: uspto('<p id="p">' + "&#x3b1; &amp; &lt;" * n + "</p>")
    yield "aps.txt", 20000, lambda n: b"PATN\nWKU  039305848\nTTL  T\nABST\nPAL  a\nBSUM\nPAC  H\n" + b"PAR  a b c\n     d\n" * n + b"CLMS\nNUM  1.\nPAR  1. x\n"
    yield "aps-tbl.txt", 20000, lambda n: b"PATN\nWKU  039305848\nTTL  T\nBSUM\nPAC  H\nTBL  ______\n" + b"     a  b   c\n" * n + b"CLMS\nNUM  1.\nPAR  1. x\n"
    for name, unit in {"p": '<text:p>a<text:span text:style-name="b">b</text:span></text:p>', "h": '<text:h text:outline-level="2">a</text:h>', "list": "<text:list><text:list-item><text:p>a</text:p></text:list-item></text:list>",
                       "tab": table(row(cell("a"))), "note": '<text:p>a<text:note text:note-class="footnote"><text:note-citation>1</text:note-citation><text:note-body><text:p>n</text:p></text:note-body></text:note></text:p>', "frame": "<text:p><draw:frame><draw:text-box><text:p>a</text:p></draw:text-box></draw:frame></text:p>"}.items():
        yield f"odt-{name}.odt", 5000, lambda n, unit=unit: odf("odt", unit * n)
    yield "odt-items.odt", 10000, lambda n: odf("odt", "<text:list>" + "<text:list-item><text:p>a</text:p></text:list-item>" * n + "</text:list>")
    yield "odt-runs.odt", 20000, lambda n: odf("odt", "<text:p>" + 'a<text:span text:style-name="b">b</text:span><text:s/><text:tab/>' * n + "</text:p>")
    yield "odt-styles.odt", 3000, lambda n: odf("odt", "".join(f'<text:p text:style-name="s{i}">a</text:p>' for i in range(n)), "".join(f'<style:style style:name="s{i}" style:family="paragraph" style:parent-style-name="s{i + 1}"/>' for i in range(n)))
    yield "ods-rows.ods", 10000, lambda n: odf("ods", table(row(cell("a") + cell("b")) * n))
    yield "ods-islands.ods", 5000, lambda n: odf("ods", table((row(cell("a")) + row("<table:table-cell/>")) * n))
    yield "ods-checker.ods", 100, lambda n: odf("ods", table((row((cell("a") + "<table:table-cell/>") * 200) + row(("<table:table-cell/>" + cell("a")) * 200)) * n))
    yield "ods-gaps.ods", 5000, lambda n: odf("ods", table((row(cell("a")) + row("<table:table-cell/>")) * n))
    yield "odt-comments.odt", 5000, lambda n: odf("odt", "<text:p>a<office:annotation><text:p>c</text:p></office:annotation></text:p>" * n)
    yield "ods-sheets.ods", 1000, lambda n: odf("ods", table(row(cell("a"))) * n)
    yield "odp-pages.odp", 2000, lambda n: odf("odp", '<draw:page draw:name="p"><draw:frame presentation:class="title"><draw:text-box><text:p>a</text:p></draw:text-box></draw:frame></draw:page>' * n)
    yield "xlsx-rows.xlsx", 10000, lambda n: xlsx("<sheetData>" + "".join(f'<row r="{i}"><c r="A{i}"><v>1</v></c><c r="B{i}" t="inlineStr"><is><t>x</t></is></c></row>' for i in range(1, n + 1)) + "</sheetData>")
    yield "xlsx-islands.xlsx", 5000, lambda n: xlsx("<sheetData>" + "".join(f'<row r="{i * 2}"><c r="A{i * 2}"><v>1</v></c></row>' for i in range(1, n + 1)) + "</sheetData>")
    yield "xlsx-checker.xlsx", 100, lambda n: xlsx("<sheetData>" + "".join(f'<row r="{i}">' + "".join(f'<c r="{col(j)}{i}"><v>1</v></c>' for j in range(1 + i % 2, 300, 2)) + "</row>" for i in range(1, n + 1)) + "</sheetData>")
    yield "xlsx-merges.xlsx", 3000, lambda n: xlsx("<sheetData>" + "".join(f'<row r="{i}"><c r="A{i}"><v>1</v></c></row>' for i in range(1, n + 1)) + "</sheetData><mergeCells>" + "".join(f'<mergeCell ref="A{i}:C{i}"/>' for i in range(1, n + 1)) + "</mergeCells>")
    yield "xlsx-strings.xlsx", 10000, lambda n: xlsx("<sheetData>" + "".join(f'<row r="{i}"><c r="A{i}" t="s"><v>{i - 1}</v></c></row>' for i in range(1, n + 1)) + "</sheetData>", "<si><r><t>a</t></r><r><rPr><b/></rPr><t>b</t></r></si>" * n)
    yield "xlsx-sheets.xlsx", 250, lambda n: xlsx('<sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData>', sheets=n)
    yield "pptx-slides.pptx", 200, lambda n: pptx(shape("<a:p><a:r><a:t>x</a:t></a:r></a:p>"), n)
    yield "pptx-shapes.pptx", 2000, lambda n: pptx("".join(shape("<a:p><a:r><a:t>x</a:t></a:r></a:p>", f'<a:xfrm><a:off x="{i * 7919 % 9000000}" y="{i * 104729 % 6000000}"/><a:ext cx="9000" cy="9000"/></a:xfrm>', n=i + 2) for i in range(n)))
    yield "pptx-runs.pptx", 20000, lambda n: pptx(shape("<a:p>" + "<a:r><a:rPr b='1'/><a:t>x</a:t></a:r><a:r><a:t>y </a:t></a:r>" * n + "</a:p>"))
    yield "pptx-paras.pptx", 10000, lambda n: pptx(shape("<a:p><a:pPr><a:buChar char='-'/></a:pPr><a:r><a:t>x</a:t></a:r></a:p>" * n))
    yield "pptx-table.pptx", 4000, lambda n: pptx(grid(f'<a:tr h="1">{tc("a")}{tc("b")}</a:tr>' * n, "<a:gridCol w='1'/>" * 2))

    yield "adoc-wrap.adoc", 1500, lambda n: ("= T\n\n* item\n" + "some more text of the same item, forty-seven long\n" * n).encode()
    yield "adoc-breaks.adoc", 1500, lambda n: ("= T\n\n* item +\n" + "some more text of the same item, forty-seven long +\n" * n).encode()
    yield "aps-claim.txt", 3000, lambda n: b"PATN\nTTL  T\nCLMS\nNUM  1.\n" + b"PAR  some more text of the same claim\n" * n
    yield "aps-claims.txt", 8000, lambda n: b"PATN\nTTL  T\nCLMS\n" + b"NUM  1.\nPAR  a\n" * n
    yield "uspto-wide.xml", 700, lambda n: uspto('<p id="p"><tables id="T">\n<table frame="none"><tgroup cols="1">' + '<colspec colwidth="1pt"/>' * n + "<tbody>" + "<row><entry>a</entry></row>" * n + "</tbody></tgroup></table></tables></p>")
    for field, entry in ("references", '{"$ref": "#/texts/0"}'), ("comments", '{"$ref": "#/texts/0"}'), ("prov", '{"page_no": 1, "bbox": {"l": 0, "t": 0, "r": 1, "b": 1}, "charspan": [0, 1]}'):
        yield f"json-{field}.json", 8000, lambda n, field=field, entry=entry: picture(field, entry, n)
    yield "docx-levels.docx", 10000, lambda n: docx(numbered(1, 64) * (n // 40), numbering=numbering(n, 64))
    yield "docx-lists.docx", 5000, lambda n: docx("".join(numbered(i, 3) for i in range(n)), numbering=numbering(n, 3))
    yield "docx-folder.docx", 2500, lambda n: docx("<w:p/>", "".join(f'<Relationship Id="x{i}" Type="{R}/image" Target="x"/>' for i in range(n)), folder="f" * 60000)
    yield "docx-charts.docx", 50, lambda n: docx('<w:p><w:r><w:drawing><c:chart r:id="chart"/></w:drawing></w:r></w:p>' * n, chart=chart(40000))
    yield "docx-shapes.docx", 6000, lambda n: docx("<w:p><w:r><a:bodyPr/><w:t>a</w:t></w:r></w:p>" * n)
    yield "docx-cells.docx", 6000, lambda n: docx("<w:tbl>" + "<w:tr><w:tc><w:p><w:r><a:bodyPr/></w:r></w:p></w:tc></w:tr>" * n + "</w:tbl>")
    yield "eml-events.eml", 6000, lambda n: ("Content-Type: text/calendar\n\nBEGIN:VCALENDAR\n" + "".join(f"BEGIN:VEVENT\nUID:{i}\nEND:VEVENT\n" for i in range(n)) + "END:VCALENDAR\n").encode()
    yield "eml-params.eml", 5000, lambda n: ("Content-Type: text/plain" + "".join(f";a{i}=1" for i in range(n)) + "\n\nbody\n").encode()
    yield "eml-parts.eml", 5000, lambda n: ("Content-Type: text/plain" + "".join(f";a{i}*0=1" for i in range(n)) + "\n\nbody\n").encode()
    yield "html-q.html", 6000, lambda n: b"<q>" * n
    yield "html-formula.html", 5000, lambda n: b"<table><tr><td>" + b"<inline-formula>" * n
    yield "html-widths.html", 4, lambda n: ("<table>" + "".join(f"<tr><td>a<td colspan=1000 rowspan={31 - i}>b" for i in range(31)) + "</table>").encode() * n
    yield "odt-masters.odt", 5000, masters

def letters(i):
    s = "q"
    while True:
        s += chr(97 + i % 26)
        i //= 26
        if not i:
            return s


def convert(exe, name, data, folder, seconds=10):
    """Run the converter on one file: mark, processor seconds, memory in MB, and what it said."""
    src = folder / name
    src.write_bytes(data)
    p = subprocess.Popen([exe, src, "--output", "-", "--to", "md", "--to", "json", "--to", "html", "-q"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    ended, why = threading.Event(), []

    def watch():
        begin = time.time()
        while not ended.wait(0.05):
            rss = subprocess.run(["ps", "-o", "rss=", "-p", str(p.pid)], capture_output=True, text=True).stdout.strip()
            if rss and int(rss) > 2 << 20:
                why.append("over 2 GB")
            elif time.time() - begin > seconds + 5:
                why.append("timeout")
            if why:
                p.kill()
                return
    watcher = threading.Thread(target=watch)
    watcher.start()
    err = p.stderr.read().decode("utf-8", "replace")
    _, status, usage = os.wait4(p.pid, 0)
    p.returncode = os.waitstatus_to_exitcode(status)
    ended.set()
    watcher.join()
    src.unlink()
    cpu = usage.ru_utime + usage.ru_stime
    mem = usage.ru_maxrss >> (20 if sys.platform == "darwin" else 10)
    bad = why or p.returncode not in (0, 1) or cpu > seconds or mem > 2048
    say = why[0] if why else err.splitlines()[0][-90:] if p.returncode and err else "ok"
    return "!!" if bad else "  ", cpu, mem, f"{p.returncode} {say}"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--exe", type=Path, default=ROOT / "build/bloodling")
    ap.add_argument("--only", default="")
    ap.add_argument("--keep", type=Path, help="write the files here and stop")
    ap.add_argument("--all", action="store_true", help="print the good cases too")
    args = ap.parse_args()
    bad = count = 0
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(130))  # so that the temporary folder goes away
    (ROOT / ".local-out").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".local-out") as t, ThreadPoolExecutor(4) as pool:
        t = Path(t)
        cases = [c for c in fixed() if args.only in c[0]]
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for name, data in cases:
                (args.keep / name).write_bytes(data)
            return
        for (name, _), (mark, cpu, mem, say) in zip(cases, pool.map(lambda c: convert(args.exe, c[0], c[1], t), cases)):
            count += 1
            if mark == "!!" or args.all:
                bad += mark == "!!"
                print(mark, f"{name:28} {cpu:6.2f} s {mem:5} MB  {say}", flush=True)
        print(f"{count} fixed cases, {bad} bad", flush=True)

        def scale(case):
            name, base, make = case
            res = []
            for k in (1, 2, 4, 8):
                data = make(base * k)
                res.append((len(data), *convert(args.exe, f"{k}-{name}", data, t)))
                if res[-1][2] > 10:
                    break
            return res
        grow = [g for g in growing() if args.only in g[0]]
        for (name, *_), res in zip(grow, pool.map(scale, grow)):
            cpu = [r[2] for r in res]
            square = len(cpu) == 4 and cpu[3] > 0.4 and cpu[3] > 3 * cpu[2] or cpu[-1] > 10
            wrong = square or any(r[1] == "!!" for r in res)
            bad += wrong
            if wrong or args.all:
                print("!!" if wrong else "  ", f"{name:24} {res[-1][0] >> 10:6} KB ", " ".join(f"{c:.2f}" for c in cpu), f"{res[-1][3]} MB ", res[-1][4], flush=True)
        print(f"{len(grow)} growing cases, {bad} bad in all")
    raise SystemExit(bad > 0)


if __name__ == "__main__":
    main()
