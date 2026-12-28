"""Generate valid but unusual files of nine formats, to compare with docling.

usage: .venv/bin/python tests/compat/more_cases.py OUT [--count N] [--seed N] [--format odt pptx ...]
then:  .venv/bin/python tests/compat/cli.py --diff 12 OUT

File FMT-SEED-I.ext only depends on its name. The archives are written by hand (see limits.py), because the usual
libraries can't make most of these cases.
"""
import argparse
import random
from pathlib import Path

import limits as h

WORDS = ("alpha", "beta", "42", "x_y", "a*b", "1. one", "- dash", "é", "日本", "a|b", "$5", "#tag", "3 < 4", "R&D", "(c)", "...", "I", "\u00a0nb", "a  b", "end.", "https://e.org/a_b", "\u200bz", "[1]", "50%")


class G:
    def __init__(self, name):
        self.r = random.Random(name)
        self.n = 0
        self.slides = False

    def pick(self, *a):
        return self.r.choice(a)

    def some(self, f, lo=1, hi=4):
        return "".join(f() for _ in range(self.r.randint(lo, hi)))

    def maybe(self, s, p=0.3):
        if self.r.random() >= p:
            return ""
        return s() if callable(s) else s

    def words(self, lo=1, hi=4):
        return " ".join(self.r.choice(WORDS) for _ in range(self.r.randint(lo, hi)))

    def text(self, lo=1, hi=4):
        return self.words(lo, hi).replace("&", "&amp;").replace("<", "&lt;")

    def id(self):
        self.n += 1
        return self.n


# ---------------------------------------------------------------- OpenDocument
def odf_styles(g):
    s = ""
    for i, p in enumerate(('fo:font-weight="bold"', 'fo:font-style="italic"', 'style:text-underline-style="solid"', 'style:text-line-through-style="solid"',
                           'style:text-position="super 58%"', 'style:text-position="sub 58%"', 'fo:font-weight="bold" fo:font-style="italic"', 'text:display="none"')):
        s += f'<style:style style:name="T{i}" style:family="text"><style:text-properties {p}/></style:style>'
        s += f'<style:style style:name="P{i}" style:family="paragraph" style:parent-style-name="{g.pick("Standard", "Heading_20_2", "Title", "Quotations", "Text_20_body")}"><style:text-properties {p}/></style:style>'
    for i in range(4):
        s += f'<text:list-style style:name="L{i}">'
        for lvl in range(1, 5):
            if g.r.random() < 0.4:
                s += f'<text:list-level-style-bullet text:level="{lvl}" text:bullet-char="{g.pick("•", "-", "◦", "–", "*")}"/>'
            else:
                s += f'<text:list-level-style-number text:level="{lvl}" style:num-format="{g.pick("1", "a", "A", "i", "I", "", "1")}" {g.maybe(chr(32) + "style:num-suffix=" + chr(34) + g.pick(".", ")", " -") + chr(34), .7)} {g.maybe("style:num-prefix=" + chr(34) + "(" + chr(34))} {g.maybe("text:start-value=" + chr(34) + str(g.pick(0, 3, 27)) + chr(34))} {g.maybe("text:display-levels=" + chr(34) + str(min(lvl, 2)) + chr(34))}/>'
        s += "</text:list-style>"
    for i, p in enumerate(('table:display="false"', 'table:display="true"')):
        s += f'<style:style style:name="ta{i}" style:family="table"><style:table-properties {p}/></style:style>'
    return s


def odf_inline(g, depth=0):
    k = g.r.randrange(16)
    if k == 12 and g.slides:  # docling can't read a note in a presentation
        k = 9
    t = g.text(1, 2)
    if k < 6 or depth > 2:
        return t + g.maybe(" ")
    inner = odf_inline(g, depth + 1)
    return {
        6: f'<text:span text:style-name="T{g.r.randrange(8)}">{inner}</text:span>', 7: f'<text:a xlink:href="{g.pick("https://e.org/?a=1", "#x", "", "mailto:a@b.c")}">{inner}</text:a>',
        8: "<text:s/>" + g.maybe('<text:s text:c="3"/>'), 9: "<text:tab/>", 10: "<text:line-break/>", 11: f'<text:bookmark-start text:name="b"/>{t}<text:bookmark-end text:name="b"/>',
        12: f'<text:note text:note-class="{g.pick("footnote", "endnote")}"><text:note-citation>{g.id()}</text:note-citation><text:note-body><text:p>note {inner}</text:p></text:note-body></text:note>',
        13: f'<office:annotation><dc:creator xmlns:dc="http://purl.org/dc/elements/1.1/">Ann</dc:creator><text:p>comment {t}</text:p></office:annotation>',
        14: f"<text:page-number>{g.id()}</text:page-number>", 15: f'<text:span text:style-name="T0">{t} </text:span><text:span text:style-name="T1">{inner}</text:span>'}[k]


def odf_p(g):
    return f'<text:p text:style-name="{g.pick("Standard", "P" + str(g.r.randrange(8)), "Title", "Subtitle", "Heading_20_1", "Quotations", "Preformatted_20_Text", "Caption")}">{g.some(lambda: odf_inline(g), 0, 4)}</text:p>'


def odf_list(g, depth=0):
    def item():
        body = g.maybe(odf_p(g), .9) + g.maybe(odf_p(g), .2)
        if depth < 3:
            body += g.maybe(lambda: odf_list(g, depth + 1), .35)
        tag = "text:list-header" if g.r.random() < .08 else "text:list-item"
        return f'<{tag}{g.maybe(" text:start-value=" + chr(34) + str(g.pick(0, 1, 5, 40)) + chr(34), .15) if tag.endswith("item") else ""}>{body}</{tag}>'
    return f'<text:list{g.maybe(" text:style-name=" + chr(34) + "L" + str(g.r.randrange(4)) + chr(34), .7)}{g.maybe(" text:continue-numbering=" + chr(34) + "true" + chr(34), .3)}>{g.some(item, 1, 4)}</text:list>'


def odf_cell(g, sheet, depth):
    a = g.maybe(f' table:number-columns-spanned="{g.pick(1, 2, 3)}" table:number-rows-spanned="{g.pick(1, 2, 3)}"', .15) + g.maybe(f' table:number-columns-repeated="{g.pick(1, 2, 3)}"', .12)
    if g.r.random() < .1:
        return "<table:covered-table-cell/>"
    if g.r.random() < .15:
        return f"<table:table-cell{a}/>"
    if sheet:
        k = g.r.randrange(9)
        p = f"<text:p>{g.text(1, 2)}</text:p>"
        v = {0: ('office:value-type="float" office:value="%s"' % g.pick("1", "1.50", "-0", "1e21", "0.1", "123456789012", "1E-7"), g.maybe("<text:p>1,5</text:p>", .5)),
             1: ('office:value-type="percentage" office:value="0.125"', g.maybe("<text:p>12.5%</text:p>", .5)), 2: ('office:value-type="currency" office:currency="EUR" office:value="3.5"', g.maybe("<text:p>€3.50</text:p>", .5)),
             3: ('office:value-type="date" office:date-value="%s"' % g.pick("2024-02-29", "2024-02-29T13:14:15", "1899-12-30"), g.maybe("<text:p>29.02.24</text:p>", .5)),
             4: ('office:value-type="time" office:time-value="%s"' % g.pick("PT12H30M00S", "PT0S", "PT36H00M01.5S"), g.maybe("<text:p>12:30</text:p>", .5)),
             5: ('office:value-type="boolean" office:boolean-value="%s"' % g.pick("true", "false"), g.maybe("<text:p>TRUE</text:p>", .5)),
             6: ('office:value-type="string" office:string-value="sv"', g.maybe(p, .5)), 7: ('office:value-type="string"', p + g.maybe(p)), 8: ('table:formula="of:=1+1" office:value-type="float" office:value="2"', "<text:p>2</text:p>")}[k]
        note = g.maybe("<office:annotation><text:p>cell note</text:p></office:annotation>", .1)
        return f"<table:table-cell{a} {v[0]}>{note}{v[1]}</table:table-cell>"
    body = g.some(lambda: odf_p(g), 0, 2) + g.maybe(lambda: odf_list(g, 2), .15)
    if depth < 2:
        body += g.maybe(lambda: odf_table(g, False, depth + 1), .08)
    return f'<table:table-cell{a} office:value-type="string">{body}</table:table-cell>'


def odf_table(g, sheet=False, depth=0):
    n = g.r.randint(1, 4)
    rows = [f'<table:table-row{g.maybe(" table:visibility=" + chr(34) + g.pick("collapse", "filter") + chr(34), .1)}{g.maybe(" table:number-rows-repeated=" + chr(34) + "2" + chr(34), .1)}>{"".join(odf_cell(g, sheet, depth) for _ in range(max(1, n + g.pick(0, 0, 0, -1, 1))))}</table:table-row>'
            for _ in range(g.r.randint(1, 5))]
    if g.r.random() < .3:
        rows[0] = f"<table:table-header-rows>{rows[0]}</table:table-header-rows>"
    if len(rows) > 2 and g.r.random() < .2:
        rows[1:] = ["<table:table-row-group>" + "".join(rows[1:]) + "</table:table-row-group>"]
    if sheet and g.r.random() < .3:
        rows.insert(len(rows) // 2, "<table:table-row><table:table-cell/></table:table-row>")
    col = f'<table:table-column table:number-columns-repeated="{n}"/>'
    return f'<table:table table:name="{g.text(1, 1)}"{g.maybe(" table:style-name=" + chr(34) + "ta" + str(g.r.randrange(2)) + chr(34), .25 if sheet else .1)}>{g.maybe("<table:table-header-columns>" + col + "</table:table-header-columns>", .1) or col}{"".join(rows)}</table:table>'


def odt(g):
    def block():
        k = g.r.randrange(14)
        if k < 5:
            return odf_p(g)
        if k < 7:
            return f'<text:h text:outline-level="{g.pick(1, 2, 3, 4, 7, 10)}"{g.maybe(" text:is-list-header=" + chr(34) + "true" + chr(34), .1)}>{g.some(lambda: odf_inline(g), 0, 2)}</text:h>'
        if k < 9:
            return odf_list(g)
        if k < 11:
            return odf_table(g)
        return {11: lambda: f'<text:section text:name="s"{g.maybe(" text:display=" + chr(34) + "none" + chr(34))}>{odf_p(g)}{odf_list(g)}</text:section>',
                12: lambda: f'<text:p><draw:frame draw:name="f"{g.maybe(" svg:width=" + chr(34) + "2cm" + chr(34))}><draw:text-box>{odf_p(g)}{g.maybe(odf_table(g))}</draw:text-box>{g.maybe("<svg:title>t</svg:title><svg:desc>alt</svg:desc>")}</draw:frame>{g.text()}</text:p>',
                13: lambda: f'<text:table-of-content text:name="c"><text:index-body><text:index-title text:name="i"><text:p>Contents</text:p></text:index-title>{odf_p(g)}</text:index-body></text:table-of-content>'}[k]()
    track = ""
    body = g.some(block, 2, 7)
    if g.r.random() < .3:
        track = f'<text:tracked-changes><text:changed-region xml:id="c1" text:id="c1"><text:deletion><office:change-info/><text:p>gone</text:p></text:deletion></text:changed-region><text:changed-region xml:id="c2" text:id="c2"><text:insertion><office:change-info/></text:insertion></text:changed-region></text:tracked-changes>'
        body += f'<text:p>a<text:change text:change-id="c1"/>b<text:change-start text:change-id="c2"/>new<text:change-end text:change-id="c2"/>c</text:p>'
    return h.odf("odt", track + body, "", odf_styles(g))


def ods(g):
    return h.odf("ods", g.some(lambda: odf_table(g, True), 1, 3), "", odf_styles(g))


def odp(g):
    g.slides = True
    def frame():
        k = g.r.randrange(8)
        at = f'svg:x="{g.r.randrange(20)}cm" svg:y="{g.r.randrange(15)}cm" svg:width="5cm" svg:height="2cm"'
        if k < 4:
            return f'<draw:frame {at}{g.maybe(" presentation:class=" + chr(34) + g.pick("title", "subtitle", "outline", "notes", "footer") + chr(34), .7)}{g.maybe(" presentation:placeholder=" + chr(34) + "true" + chr(34), .1)}><draw:text-box>{g.some(lambda: g.pick(odf_p, odf_list)(g), 1, 3)}</draw:text-box></draw:frame>'
        if k == 4:
            return f"<draw:frame {at}>{odf_table(g)}</draw:frame>"
        if k == 5:
            return f"<draw:g>{frame()}{frame()}</draw:g>"
        if k == 6:
            return f"<draw:custom-shape {at}>{odf_p(g)}</draw:custom-shape>"
        return f"<draw:rect {at}>{odf_p(g)}{odf_list(g)}</draw:rect>"

    def page():
        notes = f'<presentation:notes><draw:frame presentation:class="notes"><draw:text-box>{odf_p(g)}</draw:text-box></draw:frame></presentation:notes>'
        return f'<draw:page draw:name="p{g.id()}">{g.some(frame, 0, 4)}{g.maybe(notes)}</draw:page>'
    return h.odf("odp", g.some(page, 1, 3), "", odf_styles(g))


# ---------------------------------------------------------------- PowerPoint
def pp_run(g):
    k = g.r.randrange(12)
    pr = "".join(f' {a}' for a in ('b="1"', 'i="1"', 'u="sng"', 'strike="sngStrike"', f'baseline="{g.pick(30000, -25000)}"') if g.r.random() < .15)
    if k == 0:
        return "<a:br/>"
    if k == 1:
        return f'<a:fld id="{{1}}" type="{g.pick("slidenum", "datetime1")}"><a:rPr/><a:t>{g.id()}</a:t></a:fld>'
    return f"<a:r><a:rPr{pr}/><a:t>{g.text(1, 2)}{g.maybe(' ')}</a:t></a:r>"


def pp_bullet(g):
    return g.pick("", "", "", "<a:buNone/>", '<a:buChar char="•"/>', '<a:buChar char="-"/>', f'<a:buAutoNum type="{g.pick("arabicPeriod", "alphaLcParenR", "romanUcPeriod", "arabicParenBoth", "alphaUcPeriod", "circleNumDbPlain")}"{g.maybe(" startAt=" + chr(34) + str(g.pick(1, 3, 30)) + chr(34))}/>', "<a:buFont typeface='x'/>")


def pp_paras(g):
    return g.some(lambda: f'<a:p>{g.maybe("<a:pPr" + g.maybe(" lvl=" + chr(34) + str(g.r.randrange(5)) + chr(34), .5) + g.maybe(" marL=" + chr(34) + "342900" + chr(34) + " indent=" + chr(34) + "-342900" + chr(34)) + ">" + pp_bullet(g) + "</a:pPr>", .8)}{g.some(lambda: pp_run(g), 0, 3)}</a:p>', 1, 5)


def pp_shape(g, layout=False):
    ph = g.maybe(f'<p:ph{g.maybe(" type=" + chr(34) + g.pick("title", "ctrTitle", "subTitle", "body", "ftr", "sldNum", "dt", "obj", "pic", "hdr") + chr(34), .8)}{g.maybe(" idx=" + chr(34) + str(g.pick(0, 1, 2, 10, 13)) + chr(34), .6)}/>', .9 if layout else .5)
    xf = f'<a:xfrm{g.maybe(" rot=" + chr(34) + "5400000" + chr(34), .1)}><a:off x="{g.r.randrange(9) * 900000}" y="{g.r.randrange(7) * 800000}"/><a:ext cx="{g.pick(0, 900000, 4000000)}" cy="{g.pick(0, 400000, 900000)}"/></a:xfrm>'
    lst = g.maybe("<a:lstStyle>" + "".join(f"<a:lvl{i}pPr>{pp_bullet(g)}</a:lvl{i}pPr>" for i in range(1, 4)) + "</a:lstStyle>", .4 if layout else .15) or "<a:lstStyle/>"
    i = g.id() + 10
    return f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="s{i}"{g.maybe(" hidden=" + chr(34) + "1" + chr(34), .05)}{g.maybe(" descr=" + chr(34) + "alt" + chr(34), .1)}/><p:cNvSpPr{g.maybe(" txBox=" + chr(34) + "1" + chr(34))}/><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr>{g.maybe(xf, .75)}</p:spPr><p:txBody><a:bodyPr/>{lst}{pp_paras(g)}</p:txBody></p:sp>'


def pp_table(g):
    w, n = g.r.randint(1, 4), g.r.randint(1, 4)
    used = {}
    for r in range(n):
        for c in range(w):
            if (r, c) in used or g.r.random() > .15:
                continue
            cs, rs = g.r.randint(1, w - c), g.r.randint(1, n - r)
            if any((y, x) in used for y in range(r, r + rs) for x in range(c, c + cs)):
                continue
            for y in range(r, r + rs):
                for x in range(c, c + cs):
                    used[y, x] = g.maybe('hMerge="1" ', 1 if x > c else 0) + g.maybe('vMerge="1" ', 1 if y > r else 0) + (f'gridSpan="{cs}" ' if x == c and cs > 1 else "") + (f'rowSpan="{rs}" ' if y == r and rs > 1 else "")
    rows = "".join('<a:tr h="1">' + "".join(f'<a:tc {used.get((r, c), "")}><a:txBody><a:bodyPr/>{pp_paras(g)}</a:txBody><a:tcPr/></a:tc>' for c in range(w)) + "</a:tr>" for r in range(n))
    return h.grid(rows, "<a:gridCol w='1000'/>" * w).replace("<a:tblPr/>", f"<a:tblPr{g.maybe(' firstRow=' + chr(34) + '1' + chr(34))}/>")


def pptx(g):
    def item(depth=0):
        k = g.r.randrange(10)
        if k < 7:
            return pp_shape(g)
        if k == 7 or depth > 1:
            return pp_table(g)
        return f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="{g.id() + 10}" name="g"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>{g.maybe("<a:xfrm><a:off x=" + chr(34) + "100000" + chr(34) + " y=" + chr(34) + "3000000" + chr(34) + "/><a:ext cx=" + chr(34) + "2000000" + chr(34) + " cy=" + chr(34) + "2000000" + chr(34) + "/><a:chOff x=" + chr(34) + "0" + chr(34) + " y=" + chr(34) + "0" + chr(34) + "/><a:chExt cx=" + chr(34) + "4000000" + chr(34) + " cy=" + chr(34) + "4000000" + chr(34) + "/></a:xfrm>", .8)}</p:grpSpPr>{item(depth + 1)}{item(depth + 1)}</p:grpSp>'
    return h.pptx(g.some(item, 1, 5), g.r.randint(1, 2), g.some(lambda: pp_shape(g, True), 0, 4))


# ---------------------------------------------------------------- Excel
FMTS = ("General", "0.00", "0%", "#,##0", "yyyy-mm-dd", "d/m/yy h:mm", "[h]:mm:ss", "h:mm AM/PM", "$#,##0.00", "0.00E+00", "@", "mmm-yy", '0 "days"', "[Red]0", "# ?/?", ";;;", '"d"0', "mm:ss.0", "[$-409]d-mmm-yyyy", "yyyy", "0_);(0)")


def xlsx(g):
    styles = (f'{h.HEAD}<styleSheet xmlns="{h.S}"><numFmts count="{len(FMTS)}">' + "".join(f'<numFmt numFmtId="{200 + i}" formatCode="{f.replace(chr(38), chr(38) + "amp;").replace(chr(34), chr(38) + "quot;")}"/>' for i, f in enumerate(FMTS))
              + '</numFmts><fonts count="2"><font><sz val="11"/></font><font><b/><sz val="11"/></font></fonts><fills count="1"><fill><patternFill patternType="none"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
              + f'<cellXfs count="{len(FMTS) + 23}">' + "".join(f'<xf numFmtId="{i}" fontId="0" applyNumberFormat="1"/>' for i in range(23)) + "".join(f'<xf numFmtId="{200 + i}" fontId="{i % 2}" applyNumberFormat="1"/>' for i in range(len(FMTS))) + "</cellXfs></styleSheet>")
    shared = "".join(g.pick(f'<si><t xml:space="preserve">{g.text()}{g.maybe(" ")}</t></si>', f'<si><r><t>{g.text()}</t></r><r><rPr><b/></rPr><t xml:space="preserve"> {g.text()}</t></r></si>', "<si><t/></si>", "<si><t>a&#10;b_x000D_c</t></si>") for _ in range(6))

    def cell(r, c):
        ref = f'r="{h.col(c)}{r}"' + g.maybe(f' s="{g.r.randrange(len(FMTS) + 23)}"', .5)
        num = g.pick("1", "0", "-1.5", "45350.5", "0.5", "1e21", "1E-7", "123456789012345678", "59", "60", "61", "0.1", "-0", "2958465", "1.0", "100", "3.0000000000000004", "")
        return g.pick(f"<c {ref}><v>{num}</v></c>", f"<c {ref}><v>{num}</v></c>", f'<c {ref} t="s"><v>{g.r.randrange(6)}</v></c>', f'<c {ref} t="s"><v>{g.r.randrange(6)}</v></c>', f'<c {ref} t="b"><v>{g.pick(0, 1)}</v></c>',
                      f'<c {ref} t="e"><v>{g.pick("#REF!", "#N/A", "#DIV/0!")}</v></c>', f'<c {ref} t="inlineStr"><is><t>{g.text()}</t></is></c>', f'<c {ref} t="str"><f>A1&amp;"x"</f><v>{g.text()}</v></c>', f"<c {ref}><f>1+1</f></c>",
                      f"<c {ref}><f>SUM(A1:A2)</f><v>7</v></c>", f'<c {ref} t="d"><v>2024-02-29T01:02:03</v></c>', f"<c {ref}/>")

    def island(top, left):
        rows, w, n = {}, g.r.randint(1, 4), g.r.randint(1, 5)
        for r in range(top, top + n):
            rows[r] = "".join(cell(r, c) for c in range(left, left + w) if g.r.random() < .88)
        return rows, [f"{h.col(left)}{r}:{h.col(left + g.r.randint(0, 2))}{r + g.r.randint(0, 2)}" for r in rows if g.r.random() < .15]
    top, data, merges = g.pick(1, 1, 2, 5), "", []
    for _ in range(g.r.randint(1, 3)):
        rows, m = island(top, g.pick(1, 1, 2, 4))
        merges += m
        data += "".join(f'<row r="{r}"{g.maybe(" hidden=" + chr(34) + "1" + chr(34), .08)}>{c}</row>' for r, c in rows.items())
        top += len(rows) + g.pick(0, 1, 1, 2, 3)
    cols = g.maybe('<cols><col min="2" max="2" width="9" hidden="1"/></cols>', .15)
    merge = f'<mergeCells>{"".join(f"<mergeCell ref={chr(34)}{m}{chr(34)}/>" for m in merges)}</mergeCells>' if merges else ""
    n = g.pick(1, 1, 2, 3)
    book = h.xlsx(f"{cols}<sheetData>{data}</sheetData>{merge}", shared, styles, sheets=n)
    if g.r.random() < .3:  # the 1904 date system, or a hidden sheet
        import io
        import zipfile
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(book)) as z, zipfile.ZipFile(out, "w") as w:
            hide = g.pick("hidden", "veryHidden")
            for name in z.namelist():
                b = z.read(name)
                if name == "xl/workbook.xml":
                    b = b.replace(b"<sheets>", b'<workbookPr date1904="1"/><sheets>') if n == 1 or g.r.random() < .5 else b.replace(b'sheetId="2"', b'sheetId="2" state="%s"' % hide.encode())
                w.writestr(name, b)
        book = out.getvalue()
    return book


# ---------------------------------------------------------------- JATS and USPTO
def ja_inline(g, depth=0):
    t = g.text(1, 2)
    if depth > 2 or g.r.random() < .45:
        return t + g.maybe(" ", .6)
    x = ja_inline(g, depth + 1)
    return g.pick(f"<italic>{x}</italic>", f"<bold>{x}</bold> ", f"<sup>{x}</sup>", f"<sub>{x}</sub>", f'<xref ref-type="{g.pick("bibr", "fig", "table", "fn")}" rid="r1">{x}</xref>', f'<ext-link ext-link-type="uri" xlink:href="https://e.org">{x}</ext-link>',
                  f'<inline-formula><tex-math>\\begin{{document}}$x_{{1}}$\\end{{document}}</tex-math></inline-formula>', f"<named-content>{x}</named-content>", f"<uri>https://e.org/{g.id()}</uri>", f"<monospace>{x}</monospace>", f"<sc>{x}</sc>", f"<underline>{x}</underline>",
                  f"<styled-content>{x}</styled-content>", "<break/>", f"<!-- c -->{x}", f"<fn><p>{x}</p></fn>", f'<email>{t}</email>',
                  '<inline-formula><mml:math xmlns:mml="http://www.w3.org/1998/Math/MathML"><mml:msup><mml:mi>x</mml:mi><mml:mn>2</mml:mn></mml:msup></mml:math></inline-formula>')


def ja_p(g):
    return f"<p>{g.some(lambda: ja_inline(g), 1, 5)}{g.maybe(lambda: ja_list(g, 2), .06)}</p>\n"


def ja_list(g, depth=0):
    t = g.maybe(f' list-type="{g.pick("bullet", "order", "simple", "alpha-lower", "roman-upper")}"', .8)
    return f"<list{t}>{g.maybe('<title>LT</title>', .1)}" + g.some(lambda: f"<list-item>{g.maybe('<label>' + g.pick('1.', '(a)', '•') + '</label>')}{ja_p(g)}{g.maybe(ja_p(g), .15)}{g.maybe(lambda: ja_list(g, depth + 1), .25) if depth < 2 else ''}</list-item>", 1, 3) + "</list>"


def ja_table(g):
    def cells(tag, n):
        return "".join(f"<{tag}{g.maybe(f' colspan={chr(34)}{g.pick(1, 2, 3)}{chr(34)}', .15)}{g.maybe(f' rowspan={chr(34)}{g.pick(0, 1, 2, 3)}{chr(34)}', .15)}>{g.some(lambda: ja_inline(g), 0, 2)}</{tag}>" for _ in range(n))
    n = g.r.randint(1, 4)
    body = "".join(f"<tr>{cells(g.pick('td', 'td', 'td', 'th'), max(1, n + g.pick(0, 0, -1)))}</tr>" for _ in range(g.r.randint(1, 4)))
    head = g.maybe(f"<thead>{'<tr>' + cells('th', n) + '</tr>'}{g.maybe('<tr>' + cells('th', n) + '</tr>')}</thead>", .6)
    return f'<table-wrap id="t{g.id()}">{g.maybe("<label>Table 1</label>", .7)}{g.maybe("<caption><title>" + g.text() + "</title>" + ja_p(g) + "</caption>", .7)}<table>{head}{g.maybe("<colgroup><col/></colgroup>", .1)}{"<tbody>" + body + "</tbody>" if g.r.random() < .7 else body}</table>{g.maybe("<table-wrap-foot><fn><p>foot</p></fn></table-wrap-foot>")}</table-wrap>'


def jats(g):
    def block(depth):
        k = g.r.randrange(15)
        if k < 5:
            return ja_p(g)
        if k < 7 and depth < 4:
            return f"<sec{g.maybe(' sec-type=' + chr(34) + g.pick('methods', 'supplementary-material') + chr(34))}>{g.maybe('<label>' + str(g.id()) + '</label>')}{g.maybe('<title>' + ja_inline(g) + '</title>', .85)}{g.some(lambda: block(depth + 1), 0, 4)}</sec>"
        if k == 7 or k == 8:
            return ja_list(g)
        if k == 9 or k == 10:
            return ja_table(g)
        return g.pick(f'<fig id="f{g.id()}">{g.maybe("<label>Fig 1.</label>")}<caption>{g.maybe("<title>FT</title>")}{ja_p(g)}</caption><graphic xlink:href="a.jpg"/></fig>', f"<disp-formula>{g.maybe('<label>(1)</label>')}<tex-math>x = {g.id()}</tex-math></disp-formula>",
                      f"<disp-quote>{ja_p(g)}</disp-quote>", f"<boxed-text><title>B</title>{ja_p(g)}</boxed-text>", f"<def-list><def-item><term>{g.text()}</term><def>{ja_p(g)}</def></def-item></def-list>", f"<preformat>a\n  b {g.text()}</preformat>",
                      f"<supplementary-material><label>S1</label><caption>{ja_p(g)}</caption></supplementary-material>", f"<fig-group><caption>{ja_p(g)}</caption><fig><graphic/></fig></fig-group>", f"<verse-group><verse-line>{g.text()}</verse-line></verse-group>", f"<code>{g.text()}</code>",
                      f"<table-wrap-group><caption>{ja_p(g)}</caption>{ja_table(g)}</table-wrap-group>", f"<statement><label>L</label>{ja_p(g)}</statement>")
    names = lambda: g.some(lambda: f"<name><surname>{g.text(1, 1)}</surname>{g.maybe('<given-names>J K</given-names>', .8)}</name>", 0, 3)

    def refs():
        def one():
            tag = g.pick("mixed-citation", "element-citation")
            return f'<ref id="r{g.id()}">{g.maybe("<label>1</label>")}<{tag} publication-type="{g.pick("journal", "book", "other")}"><person-group>{names()}{g.maybe("<etal/>")}</person-group>{g.maybe("<article-title>" + ja_inline(g) + "</article-title>", .8)}{g.maybe("<source>Src</source>", .8)}{g.maybe("<year>1999</year>", .8)}{g.maybe("<volume>3</volume>")}{g.maybe("<issue>2</issue>")}{g.maybe("<fpage>1</fpage>")}{g.maybe("<lpage>9</lpage>")}{g.maybe("<pub-id pub-id-type=" + chr(34) + g.pick("doi", "pmid") + chr(34) + ">10.1/x</pub-id>")}{g.maybe("text")}</{tag}></ref>'
        return f"<ref-list>{g.maybe('<title>References</title>', .7)}{g.some(one, 0, 4)}</ref-list>"
    doc = h.jats(g.some(lambda: block(0), 1, 6)).decode()
    who = g.some(lambda: f'<contrib contrib-type="author">{g.pick("<name><surname>Doe</surname><given-names>J</given-names></name>", "<collab>Team</collab>", "<name><surname>Roe</surname></name>")}{g.maybe("<xref ref-type=" + chr(34) + "aff" + chr(34) + " rid=" + chr(34) + "a1" + chr(34) + "><sup>1</sup></xref>", .6)}</contrib>', 0, 3)
    front = f"</title-group>{g.maybe('<contrib-group>' + who + '</contrib-group>', .8)}{g.maybe('<aff id=' + chr(34) + 'a1' + chr(34) + '><label>1</label>Univ, <country>X</country></aff>', .6)}{g.maybe('<abstract>' + g.maybe('<title>Abstract</title>') + ja_p(g) + g.maybe('<sec><title>Aim</title>' + ja_p(g) + '</sec>') + '</abstract>', .7)}{g.maybe('<abstract abstract-type=' + chr(34) + 'graphical' + chr(34) + '>' + ja_p(g) + '</abstract>', .2)}"
    back = f"</body><back>{g.maybe('<ack><title>Thanks</title>' + ja_p(g) + '</ack>')}{g.maybe('<app-group><app><title>App</title>' + ja_p(g) + '</app></app-group>')}{g.maybe('<fn-group><fn><p>note</p></fn></fn-group>')}{g.maybe(refs(), .7)}</back>"
    return doc.replace("</title-group>", front).replace("</body>", back).encode()


def uspto(g):
    def inline(depth=0):
        t = g.text(1, 2)
        if depth > 2 or g.r.random() < .5:
            return t + g.maybe(" ", .6)
        x = inline(depth + 1)
        return g.pick(f"<b>{x}</b>", f"<i>{x}</i>", f"<sub>{x}</sub>", f"<sup>{x}</sup>", f'<figref idref="D">FIG. {x}</figref>', "&#x3b1;", f"<u style='single'>{x}</u>", "<sub2>2</sub2>", "<o>a</o>", "<br/>", f"<claim-ref idref='c'>claim 1</claim-ref>", "H<sub>2</sub>O", "<?in-line-formulae description='x' end='lead'?>")

    def tab():
        n = g.r.randint(1, 4)
        spec = "".join(f'<colspec colname="{g.pick("c", "")}{i}" colwidth="9pt" align="left"/>' for i in range(1, n + 1))

        def ent(i):
            a = g.maybe(f' namest="{min(i, n)}" nameend="{n}"', .12) + g.maybe(f' morerows="{g.pick(0, 1, 2)}"', .12) + g.maybe(' align="center"') + g.maybe(' rowsep="1"')
            return g.pick(f"<entry{a}>{inline()}</entry>", f"<entry{a}>{inline()}</entry>", f"<entry{a}/>")
        rows = lambda k: "".join(f"<row>{''.join(ent(i) for i in range(1, max(1, n + g.pick(0, 0, -1)) + 1))}</row>" for _ in range(k))
        group = lambda: f'<tgroup cols="{n}">{spec}{g.maybe("<thead>" + rows(g.pick(1, 2)) + "</thead>", .5)}<tbody>{rows(g.r.randint(1, 4))}</tbody></tgroup>'
        return f'<p id="q"><tables id="T"><table frame="none">{g.maybe("<title>TT</title>", .1)}{group()}{g.maybe(group(), .3)}</table></tables></p>'

    def block():
        k = g.r.randrange(10)
        if k < 4:
            return f'<p id="p-{g.id()}" num="0001">{g.some(inline, 1, 4)}</p>\n'
        if k < 6:
            return f'<heading id="h" level="{g.pick(1, 2, 3, 0, 9)}">{inline()}</heading>\n'
        if k < 8:
            return tab()
        return g.pick(f'<p id="m"><maths id="M" num="1"><math overflow="scroll"><mrow><mi>x</mi><mo>=</mo><mfrac><mn>1</mn><mi>y</mi></mfrac></mrow></math></maths></p>', f"<p id='u'>{inline()}<ul><li>{inline()}</li><li>{inline()}<ul><li>z</li></ul></li></ul></p>",
                      '<?brief-description-of-drawings description="Brief" end="lead"?>', '<p id="c"><chemistry id="C"><img id="i" file="a.tif"/></chemistry></p>', f"<p id='d'><dl><dt>a</dt><dd>{inline()}</dd></dl></p>")
    doc = h.uspto(g.some(block, 1, 8)).decode()
    claims = "".join(f'<claim id="C{i}" num="{i}"><claim-text>{i}. {inline()}{g.maybe("<claim-text>" + inline() + "</claim-text>")}</claim-text></claim>' for i in range(1, g.r.randint(1, 4)))
    return doc.replace("</claims>", claims + "</claims>").encode()


# ---------------------------------------------------------------- text formats
def asciidoc(g):
    def inline():
        t = g.words(1, 2)
        return g.pick(t, t, t, f"*{t}*", f"_{t}_", f"`{t}`", f"**{t}**", f"__{t}__", f"+{t}+", f"#{t}#", f"[red]#{t}#", f"^{t}^", f"~{t}~", f"link:u[{t}]", f"https://e.org[{t}]", f"<<id,{t}>>", f"footnote:[{t}]", f"image:i.png[{t}]", "{name}", "{nope}", f"*_{t}_*", f"\\*{t}*", "(C)", "a--b", f"kbd:[{t}]", f'"`{t}`"', f"[[an]]{t}", f"mailto:a@b.c[{t}]", f"+++{t}+++", f"xref:a.adoc[{t}]", "stem:[x^2]")

    def line():
        return " ".join(inline() for _ in range(g.r.randint(1, 3)))

    def items():
        out = ""
        for _ in range(g.r.randint(1, 6)):
            out += g.pick("", "", "", "  ", "\t") + g.pick("*", "*", "**", "***", "-", ".", ".", "..", "1.", "2)", "a.", "•", "* [ ]", "* [x]") + " " + line() + "\n"
            out += g.maybe(g.pick("+\n" + line() + "\n", "continued " + line() + "\n", "\n", "+\n----\ncode\n----\n", "// c\n"), .3)
        return out

    def tab():
        n = g.r.randint(1, 4)
        attr = g.maybe(g.pick(f'[cols="{n}*"]\n', '[cols="1,2a"]\n', '[%header]\n', '[options="header"]\n', '[%header,format=csv]\n', '[cols="1,1", options="header,footer"]\n', '[separator=!]\n'), .6)
        sep = "!" if "=!" in attr else "|"
        if "csv" in attr:
            return attr + "|===\n" + "\n".join(",".join(g.pick("a", '"b,c"', "", "d e") for _ in range(n)) for _ in range(3)) + "\n|===\n"
        cell = lambda: g.maybe(g.pick("2+", ".2+", "2*", "a", "s", "^", ".^", "h", "2.2+", "e", ">"), .15) + sep + g.pick("", " ") + line() + g.pick("", " ")
        rows = "".join(("".join(cell() for _ in range(max(1, n + g.pick(0, 0, 0, 1)))) if g.r.random() < .8 else "\n".join(cell() for _ in range(n))) + "\n" + g.maybe("\n", .25) for _ in range(g.r.randint(1, 4)))
        return attr + g.maybe(".Title " + line() + "\n", .3) + "|===\n" + rows + "|===\n"

    def block():
        return g.pick(lambda: line() + "\n" + g.maybe(line() + "\n"), lambda: line() + "\n", items, items, tab, tab, lambda: "=" * g.r.randint(1, 7) + " " + line() + g.maybe(" ==", .1) + "\n", lambda: g.pick("[source,python]\n", "[listing]\n", "") + "----\n" + line() + "\n\n  x\n----\n",
                      lambda: g.pick("....", "====", "****", "____", "--", "++++", "////").join(["", "\n" + line() + "\n", "\n"]), lambda: f".{line()}\n" + g.pick(f"image::a.png[{line()}]\n", items(), line() + "\n"), lambda: "image::a/b.png[Alt,100]\n", lambda: g.pick("NOTE: ", "TIP: ", "WARNING: ") + line() + "\n",
                      lambda: f"{g.words(1, 1)}:: {line()}\n", lambda: ":name: " + g.words(1, 1) + "\n", lambda: "'''\n", lambda: "<<<\n", lambda: "// comment\n", lambda: line() + "\n" + g.pick("----", "====", "~~~~~") + "\n", lambda: f"[start={g.pick(0, 4)}]\n. a\n. b\n",
                      lambda: "[quote, A, B]\n" + line() + "\n", lambda: " literal " + line() + "\n", lambda: "ifdef::x[]\n" + line() + "\nendif::[]\n", lambda: "include::a.adoc[]\n", lambda: "[[anchor]]\n", lambda: line() + " +\n" + line() + "\n", lambda: "toc::[]\n", lambda: "[.role]\n" + line() + "\n")()
    return (g.maybe("= " + line() + "\n" + g.maybe("A B <a@b.c>\nv1.0, 2020\n") + ":name: v\n\n", .7) + "".join(block() + g.pick("\n", "\n", "\n", "", "\n\n") for _ in range(g.r.randint(2, 9)))).encode()


def vtt(g):
    def ts(s):
        return g.maybe("%02d:" % (s // 3600), .7 if s < 3600 else 1) + "%02d:%02d.%03d" % (s // 60 % 60, s % 60, g.r.randrange(1000))

    def inline(depth=0):
        t = g.pick(g.words(1, 3), "a &amp; b", "&lt;x&gt;", "&nbsp;y", "a\nb", "&bogus;", "1 > 0")
        if depth > 2 or g.r.random() < .5:
            return t + g.maybe(" ", .5)
        x = inline(depth + 1)
        return g.pick(f"<b>{x}</b>", f"<i>{x}</i>", f"<u>{x}</u>", f"<c.red.bg>{x}</c>", f"<v Al B>{x}</v>", f"<v.loud Zed>{x}", f"<lang en>{x}</lang>", f"<ruby>{x}<rt>r</rt></ruby>", f"<00:00:01.000>{x}", f"<b.x>{x}</b>", f"<i>{x}", f"{x}</b>")
    out = g.pick("WEBVTT\n", "WEBVTT\n", "WEBVTT - title\n", "\ufeffWEBVTT\n", "WEBVTT\nKind: captions\n") + "\n"
    t = 0
    for _ in range(g.r.randint(1, 8)):
        k = g.r.randrange(10)
        if k == 0:
            out += g.pick("NOTE one\ntwo\n\n", "STYLE\n::cue { color: red }\n\n", "REGION\nid:a\n\n", "NOTE\n\n")
            continue
        a, t = t, t + g.r.randint(0, 2000)
        out += g.maybe(g.pick("1", "id x", "7f-1") + "\n") + f"{ts(a)} --> {ts(t)}" + g.maybe(g.pick(" align:start", " position:10%,line-left size:35%", " line:0"), .3) + "\n" + g.some(inline, 0, 4).replace("\n\n", "\n") + "\n" * g.pick(2, 2, 2, 3)
    return (out if g.r.random() < .85 else out.replace("\n", "\r\n")).encode()


def csv(g):
    d = g.pick(",", ",", ";", "\t", "|", ":")
    q = g.pick('"', '"', '"', "'")
    n = g.r.randint(1, 5)

    def field():
        t = g.pick("", "1", "2.5", "a b", " lead", "trail ", "x" + d + "y", "l1\nl2", "it" + q + "s", "2024-01-02", "12:30", "é", "a,b", "a;b", "|", "$1,000", g.words(1, 2))
        if d in t or q in t or "\n" in t or g.r.random() < .15:
            return q + t.replace(q, q * 2) + q
        return t
    rows = [d.join(field() for _ in range(max(1, n + g.pick(0, 0, 0, 0, 0, -1, 1)))) for _ in range(g.r.randint(1, 8))]
    end = g.pick("\n", "\n", "\r\n")
    return (g.maybe("\ufeff", .1) + g.maybe(f"sep={d}\n", .05) + end.join(rows) + g.maybe(end, .7) + g.maybe(end, .1)).encode(g.pick("utf-8", "utf-8", "utf-8", "utf-16") if g.r.random() < .3 else "utf-8")


def latex(g):
    def inline(depth=0):
        k = g.r.random()
        if depth > 2 or k < .35:
            return g.pick(g.words(1, 3), g.words(1, 2), "a--b", "``q''", r"5\%", "a~b", r"\LaTeX{}", r"\'e", r"\ss ", r"\ldots", r"x\,y", "{}", r"\\", r"\newline ", "% note\n", r"\today", r"\zz", r"\zz{}", r"\yy{" + g.words(1, 1) + "}", r"\noindent ")
        x = "".join(inline(depth + 1) + g.pick("", " ", " ", "\n") for _ in range(g.r.randint(1, 2)))
        return g.pick(rf"\textbf{{{x}}}", rf"\emph{{{x}}}", rf"\texttt{{{x}}}", rf"\underline{{{x}}}", rf"{{\bf {x}}}", rf"{{\it {x}}}", rf"{{\large {x}}}", rf"\textcolor{{red}}{{{x}}}", rf"\footnote{{{x}}}", rf"\mbox{{{x}}}", rf"\textsc{{{x}}}",
                      rf"\href{{https://e.org}}{{{x}}}", r"\url{https://e.org/a_b}", r"$a_1 + \frac{b}{2}$", r"\(x^2\)", r"\cite{k1}", r"\cite[p.~3]{k1,k2}", r"\ref{l}", r"\label{l}", rf"\unknown{{{x}}}", rf"{{{x}}}", rf"\textsuperscript{{{x}}}", r"\eqref{l}")

    def line(n=3):
        return "".join(inline() + g.pick(" ", " ", "", "\n") for _ in range(g.r.randint(1, n)))

    def items(depth=0):
        env = g.pick("itemize", "enumerate", "description")
        out = rf"\begin{{{env}}}" + (g.maybe(g.pick("[start=3]", "[label=(\\alph*)]", "[resume]", "[noitemsep]"), .3) if env == "enumerate" else "") + g.pick("\n", "", "\n\n")
        for _ in range(g.r.randint(0 if depth else 1, 4)):
            out += r"\item" + (g.pick("[lab] ", "[lab]", " ") if env == "description" or g.r.random() < .15 else " ") + line() + g.maybe("\n\n" + line(), .2) + (g.maybe(lambda: "\n" + g.pick(items, tab, math, fig)(depth + 1) if depth < 2 else "", .3)) + g.pick("\n", "\n", "\n\n")
        return out + rf"\end{{{env}}}" + "\n"

    def tab(depth=0):
        n = g.r.randint(1, 4)
        cell = lambda: g.pick(lambda: "", lambda: line(1), lambda: line(1), lambda: g.words(1, 2), lambda: rf"\multicolumn{{{g.pick(1, 2, 3)}}}{{c|}}{{{line(1)}}}", lambda: rf"\multirow{{{g.pick(1, 2, 3)}}}{{*}}{{{g.words(1, 1)}}}", lambda: "$x$")().replace("\\\\", " ").replace("\\newline ", " ")
        rows = "".join(g.maybe(g.pick(r"\hline ", r"\toprule ", r"\midrule ", r"\cline{1-2} "), .3) + " & ".join(cell() for _ in range(max(1, n + g.pick(0, 0, 0, -1, 1)))) + g.pick(r" \\", r"\\", r" \\[2pt]", r" \\ \hline") + "\n" for _ in range(g.r.randint(1, 4)))
        env = g.pick("tabular", "tabular", "tabular", "tabularx", "longtable", "array")
        t = rf"\begin{{{env}}}" + (r"{\textwidth}" if env == "tabularx" else "") + "{" + g.pick("l" * n, "|" + "c|" * n, "@{}" + "r" * n) + "}\n" + rows + rf"\end{{{env}}}" + "\n"
        if g.r.random() < .5:
            return t
        cap = rf"\caption{{{line(1)}}}" + g.maybe(r"\label{t}") + "\n"
        return r"\begin{table}" + g.maybe("[ht]") + "\n" + g.maybe("\\centering\n") + (cap + t if g.r.random() < .5 else t + cap) + "\\end{table}\n"

    def math(depth=0):
        return g.pick("$$a^2$$\n", "\\[ a = b \\]\n", "\\begin{equation}\\label{e}\na = b\n\\end{equation}\n", "\\begin{align*}a &= b \\\\ c &= d\\end{align*}\n", "\\begin{eqnarray}a\\end{eqnarray}\n")

    def fig(depth=0):
        return r"\begin{figure}" + g.maybe("[h]") + g.pick(r"\includegraphics{no.png}", r"\includegraphics[width=2cm]{no}", line(1), "") + g.maybe(rf"\caption{{{line(1)}}}", .8) + g.maybe(r"\label{f}") + "\\end{figure}\n"

    def block():
        return g.pick(lambda: line(5) + "\n", lambda: line(5) + "\n", lambda: line(5) + "\n", items, items, tab, tab, math, fig, lambda: "\\" + g.pick("section", "section*", "subsection", "subsubsection", "paragraph", "chapter", "part") + g.maybe("[s]", .1) + "{" + line(1) + "}" + g.maybe(r"\label{s}") + "\n",
                      lambda: "\\begin{" + (e := g.pick("quote", "center", "abstract", "theorem", "proof", "minipage", "flushleft", "frame", "multicols", "unknownenv")) + "}" + (r"{2cm}" if e in ("minipage", "multicols") else "") + "\n" + line() + g.maybe(items, .2) + "\n\\end{" + e + "}\n",
                      lambda: "\\begin{verbatim}\na  $b$ \\c\n\\end{verbatim}\n", lambda: "\\begin{lstlisting}[language=Python]\nx = 1\n\\end{lstlisting}\n", lambda: "\\verb|a_b| " + line(1) + "\n", lambda: "\\bigskip\n", lambda: "\\newpage\n", lambda: "% comment\n",
                      lambda: "\\renewcommand{\\zz}{" + line(1).replace("\\zz", "z") + "}\n", lambda: "\\begin{thebibliography}{9}\n\\bibitem{k1} " + line(1) + "\n\\bibitem[L]{k2} " + line(1) + "\n\\end{thebibliography}\n")()
    pre = g.maybe("\\documentclass{article}\n\\usepackage{graphicx}\n", .8) + g.maybe(rf"\title{{{line(1)}}}\author{{A \and B}}\date{{May}}" + "\n", .5) + g.maybe("\\newcommand{\\zz}{" + line(1).replace("\\zz", "z") + "}\n", .7) + g.maybe("\\newcommand{\\yy}[1]{<#1>}\n", .7) + g.maybe("\\newenvironment{mine}{\\begin{quote}}{\\end{quote}}\n", .2)
    return (pre + g.maybe("\\begin{document}\n", 1 if pre else .7) + g.maybe("\\maketitle\n") + "".join(block() + g.pick("", "\n", "\n") for _ in range(g.r.randint(2, 9))) + "\\end{document}\n").encode()


FORMATS = {"latex": (latex, "tex"), "odt": (odt, "odt"), "ods": (ods, "ods"), "odp": (odp, "odp"), "pptx": (pptx, "pptx"), "xlsx": (xlsx, "xlsx"), "jats": (jats, "nxml"), "uspto": (uspto, "xml"), "asciidoc": (asciidoc, "asciidoc"), "vtt": (vtt, "vtt"), "csv": (csv, "csv")}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--count", type=int, default=50, help="per format")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--format", nargs="+", choices=FORMATS, default=list(FORMATS))
    args = ap.parse_args()
    for fmt in args.format:
        make, ext = FORMATS[fmt]
        (args.out / fmt).mkdir(parents=True, exist_ok=True)
        for i in range(args.start, args.start + args.count):
            name = f"{fmt}-{args.seed}-{i}"
            (args.out / fmt / f"{name}.{ext}").write_bytes(make(G(name)))


if __name__ == "__main__":
    main()
