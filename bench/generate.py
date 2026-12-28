"""Writes the large files of the benchmark. The same arguments always give the same content.

usage: generate.py OUT_DIR
"""
import random
import re
import sys
import zipfile
from pathlib import Path

WORDS = """the of and to in is that for it was on are as with his they at be this from have or by one had not but what all
were when we there can an your which their said if do will each about how up out them then she many some so these would other
into has more her two like him see time could no make than first been its who now people my made over did down only way find
use may water long little very after words called just where most know document table report section figure result method
system value model data analysis measure quarter revenue customer region market growth contract policy engineer""".split()


def sentence(r):
    n = r.randint(6, 18)
    s = " ".join(r.choice(WORDS) for _ in range(n))
    return s[0].upper() + s[1:] + "."


def paragraph(r):
    return " ".join(sentence(r) for _ in range(r.randint(2, 6)))


def docx(path, blocks):
    """A long report: headings, paragraphs with bold and italic text and links, lists, and tables."""
    from docx import Document
    from docx.enum.dml import MSO_THEME_COLOR  # noqa: F401  (fails early if python-docx is missing)
    r = random.Random(1)
    d = Document()
    d.add_heading("Annual report", 0)
    for i in range(blocks):
        k = i % 20
        if k == 0:
            d.add_heading(sentence(r), 1 + (i // 20) % 3)
        elif k in (5, 6, 7, 8):
            d.add_paragraph(sentence(r), style="List Bullet" if (i // 20) % 2 else "List Number")
        elif k == 12:
            t = d.add_table(rows=6, cols=5)
            t.style = "Table Grid"
            for row in t.rows:
                for c in row.cells:
                    c.text = r.choice(WORDS) + " " + str(r.randint(1, 9999))
        else:
            p = d.add_paragraph()
            for _ in range(r.randint(1, 4)):
                run = p.add_run(sentence(r) + " ")
                run.bold = r.random() < 0.15 or None
                run.italic = r.random() < 0.15 or None
    d.save(path)


def xlsx(path, rows, cols):
    """One sheet of text, numbers and dates."""
    import datetime
    from openpyxl import Workbook
    r = random.Random(2)
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Orders")
    ws.append(["Column %d" % (c + 1) for c in range(cols)])
    day = datetime.date(2024, 1, 1)
    for i in range(rows - 1):
        row = []
        for c in range(cols):
            k = c % 5
            row.append(i + 1 if k == 0 else r.choice(WORDS) + " " + r.choice(WORDS) if k == 1
                       else round(r.random() * 10000, 2) if k == 2 else day + datetime.timedelta(days=r.randint(0, 900))
                       if k == 3 else r.randint(0, 100000))
        ws.append(row)
    wb.save(path)


def html(path, blocks):
    """A long page with headings, links, lists, tables and code."""
    r = random.Random(3)
    out = ["<!DOCTYPE html><html><head><title>Manual</title><style>p{margin:0}</style></head><body><h1>Manual</h1>"]
    for i in range(blocks):
        k = i % 15
        if k == 0:
            out.append(f"<h{2 + (i // 15) % 3} id='s{i}'>{sentence(r)}</h{2 + (i // 15) % 3}>")
        elif k == 4:
            out.append("<ul>" + "".join(f"<li>{sentence(r)}</li>" for _ in range(5)) + "</ul>")
        elif k == 8:
            out.append("<table><tr>" + "".join(f"<th>{r.choice(WORDS)}</th>" for _ in range(4)) + "</tr>" + "".join(
                "<tr>" + "".join(f"<td>{r.choice(WORDS)} {r.randint(1, 999)}</td>" for _ in range(4)) + "</tr>"
                for _ in range(8)) + "</table>")
        elif k == 11:
            out.append(f"<pre><code>for x in range({r.randint(1, 99)}):\n    print(x &lt; 3)</code></pre>")
        else:
            out.append(f"<p>{sentence(r)} <b>{sentence(r)}</b> <a href='https://example.com/{i}'>{r.choice(WORDS)}</a> "
                       f"{paragraph(r)}</p>")
    out.append("</body></html>")
    Path(path).write_text("\n".join(out), encoding="utf-8")


def csv(path, rows, cols):
    r = random.Random(4)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(",".join("column_%d" % (c + 1) for c in range(cols)) + "\n")
        for _ in range(rows - 1):
            f.write(",".join(r.choice(WORDS) if c % 2 else str(r.randint(0, 10**6)) for c in range(cols)) + "\n")


def pptx(path, slides):
    from pptx import Presentation
    from pptx.util import Inches
    r = random.Random(5)
    p = Presentation()
    for i in range(slides):
        s = p.slides.add_slide(p.slide_layouts[1])
        s.shapes.title.text = sentence(r)
        body = s.placeholders[1].text_frame
        body.text = sentence(r)
        for k in range(5):
            para = body.add_paragraph()
            para.text = sentence(r)
            para.level = k % 3
        if i % 4 == 0:
            t = s.shapes.add_table(5, 4, Inches(1), Inches(4), Inches(8), Inches(2)).table
            for row in t.rows:
                for c in row.cells:
                    c.text = r.choice(WORDS)
    p.save(path)


def markdown(path, blocks):
    r = random.Random(6)
    out = ["# Handbook", ""]
    for i in range(blocks):
        k = i % 12
        if k == 0:
            out += [f"## {sentence(r)}", ""]
        elif k == 4:
            out += [f"- {sentence(r)}" for _ in range(5)] + [""]
        elif k == 8:
            out += ["| a | b | c |", "|---|---|---|"] + [
                f"| {r.choice(WORDS)} | {r.choice(WORDS)} | {r.randint(1, 999)} |" for _ in range(8)] + [""]
        elif k == 10:
            out += ["```python", f"print({r.randint(1, 99)})", "```", ""]
        else:
            out += [f"{sentence(r)} **{r.choice(WORDS)}** and *{r.choice(WORDS)}*. {paragraph(r)}", ""]
    Path(path).write_text("\n".join(out), encoding="utf-8")


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    docx(out / "long.docx", 20000)
    xlsx(out / "big.xlsx", 50000, 10)
    html(out / "large.html", 20000)
    csv(out / "big.csv", 90000, 10)
    pptx(out / "long.pptx", 500)
    markdown(out / "long.md", 20000)
    # Zip files store the time of their members, which would make every run different.
    for p in sorted(out.glob("*.*x")):
        with zipfile.ZipFile(p) as z:
            parts = [(i.filename, z.read(i)) for i in z.infolist()]
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in parts:
                if p.name == "big.xlsx" and name == "docProps/core.xml":
                    # openpyxl also records the current time inside the workbook.
                    data = re.sub(rb"(<dcterms:(?:created|modified)\b[^>]*>)[^<]*", rb"\g<1>2024-01-01T00:00:00Z", data)
                z.writestr(zipfile.ZipInfo(name, (2024, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    for p in sorted(out.iterdir()):
        print(f"{p.name}: {p.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
