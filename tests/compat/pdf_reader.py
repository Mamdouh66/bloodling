"""Checks with hand-made PDF files: the limits for pages, time and lines, and the image that the layout model gets.

usage: python3 tests/compat/pdf_reader.py EXE

It needs what `bloodling models download` gets. With BLOODLING_PDFIUM and an empty BLOODLING_MODELS folder it checks the
fast mode.
"""
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import time


def pdf(contents, width=612, height=792):
    """A file with a page for each content stream."""
    n = len(contents)
    kids = b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(n))
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, n),
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, c in enumerate(contents):
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> >> >>" % (width, height, 5 + 2 * i))
        objects.append(b"<< /Length %d >> stream\n%s\nendstream" % (len(c), c))
    out, places = bytearray(b"%PDF-1.7\n"), []
    for i, o in enumerate(objects):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i + 1, o)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % p for p in places)
    return bytes(out + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start))


def text(i):
    # Not always at the same height, where the fast mode would take it for a page header.
    return b"BT /F1 12 Tf 72 %d Td (This is the text of page number %d.) Tj ET" % (300 + i * 37 % 300, i)


def ask(exe, document, *kinds):
    """The answers of the reader process to questions about page 1, after the one with the number of pages."""
    library = os.environ.get("BLOODLING_PDFIUM", "")
    folder = os.environ.get("BLOODLING_MODELS", os.path.expanduser("~/.cache/bloodling/models"))
    asks = b"".join(struct.pack("<IIf", kind, 1, 2) for kind in kinds)
    p = subprocess.run([exe, "--bloodling-pdf-reader", library, folder, str(os.getpid())], input=struct.pack("<QQ", len(document), 0) + document + asks, capture_output=True, timeout=60)
    answers, at = [], 0
    while at < len(p.stdout):
        status, size = struct.unpack_from("<IQ", p.stdout, at)
        assert status == 0, status
        answers.append(p.stdout[at + 12:at + 12 + size])
        at += 12 + size
    return answers[1:]


def images(exe, document):
    """The image of page 1 for the layout model, and its pixels at 144 dpi, as widths and gray rows."""
    result = []
    for a in ask(exe, document, 3, 2):
        width, height = struct.unpack_from("<II", a)
        # Everything here is black, so one color is enough.
        result.append((width, [a[16 + 3 * width * y:16 + 3 * width * (y + 1)][::3] for y in range(height)]))
    return result


def check_drawing(exe):
    content = b"""10 50.5 50 1 re f
        0.1 w 10 29.5 m 60 29.5 l S
        1 w [5 5] 0 d 10 19.5 m 60 19.5 l S
        BT /F1 20 Tf 80 40 Td (I) Tj 40 0.25 Td (I) Tj ET"""
    (width, rows), (large_width, large) = images(exe, pdf([content], 200, 100))
    assert (width, len(rows), large_width, len(large)) == (200, 100, 400, 200)
    # The box covers half of the rows 48 and 49, and nothing of its neighbors.
    assert [rows[y][30] for y in (47, 50)] == [255, 255] and all(abs(rows[y][30] - 127) < 8 for y in (48, 49)), [rows[y][30] for y in range(47, 51)]
    # The thin line has a full pixel, and the dashed one no gaps. The image for people keeps them.
    assert max(rows[70][11:59]) < 8, list(rows[70][11:59])
    assert max(rows[80][11:59]) < 8, list(rows[80][11:59])
    assert max(large[161][22:118]) == 255
    # The second letter is a quarter of a point higher.
    middles = []
    for left in 80, 120:
        dark = [(y, sum(255 - v for v in rows[y][left:left + 12])) for y in range(40, 65)]
        middles.append(sum(y * d for y, d in dark) / sum(d for _, d in dark))
    assert abs(middles[0] - middles[1] - 0.25) < 0.04, middles


def check_open_folder(exe):
    """A library that every user may change does not load, and the message says so."""
    models = pathlib.Path(os.environ.get("BLOODLING_MODELS") or pathlib.Path.home() / ".cache/bloodling/models")
    library = next(models.glob("pdfium-*/libpdfium.*"))
    with tempfile.TemporaryDirectory() as tmp:
        folder = pathlib.Path(tmp) / library.parent.name
        folder.mkdir()
        (folder / library.name).symlink_to(library.resolve())
        document = pathlib.Path(tmp) / "one.pdf"
        document.write_bytes(pdf([text(1)]))
        for mode, code in (0o755, 0), (0o777, 1):
            folder.chmod(mode)
            p = subprocess.run([exe, document, "--output", "-"], capture_output=True, text=True, env={"BLOODLING_MODELS": tmp})
            assert p.returncode == code and ("chmod o-w" in p.stderr) == (code == 1), (p.returncode, p.stderr)


def check_bad_page(exe):
    """A page of a TIFF file that cannot be read gives its own error, also while another page is in work."""
    def page(at, bits, data, more):
        tags = [(256, 200), (257, 200), (258, bits), (259, 1), (262, 1), (273, at), (277, 1), (278, 200), (279, len(data)), (339, 1)]
        entries = b"".join(struct.pack("<HHII", tag, 4, 1, value) for tag, value in tags)
        after = at + len(data) + 2 + len(entries) + 4
        return data + struct.pack("<H", len(tags)) + entries + struct.pack("<I", after + len(more) if more else 0)
    second = bytes(200 * 200 * 4)
    first = page(8, 8, bytes(200 * 200), second)
    document = b"II*\0" + struct.pack("<I", 8 + 200 * 200) + first + page(8 + len(first), 32, second, b"")
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "two.tif"
        path.write_bytes(document)
        for extra, code in ([], 1), (["--threads", "1"], 1), (["--page-range", "1"], 0), (["--page-range", "2"], 1):
            p = subprocess.run([exe, path, "--output", "-", *extra], capture_output=True, text=True, timeout=120)
            assert p.returncode == code and ("samples of 32 bits" in p.stderr) == (code == 1), (extra, p.returncode, p.stderr)


def word(x, y, s, size=12):
    return f"BT /F1 {size} Tf {x} {y} Td ({s}) Tj ET\n".encode()


def rules(y, right, count):
    return b"".join(f"60 {y - i * 24} m {right} {y - i * 24} l S\n".encode() for i in range(count))


def grid(y=550, right=490, columns=(72, 222, 372), rows=("Item Quantity Cost", "Milk 11 55", "Tea 24 43", "Coffee 32 97")):
    """A table with a line above and below each row."""
    return rules(y, right, len(rows) + 1) + b"".join(word(x, y - i * 24 - 16, s) for i, row in enumerate(rows) for x, s in zip(columns, row.split()))


def check_fast(exe):
    """What the fast mode makes of pages that it once got wrong."""
    prose = "The protocol was finalized after the participants arrived."
    rows = ["Item | Quantity | Cost", "Milk | 11 | 55", "Tea | 24 | 43", "Coffee | 32 | 97"]
    small = grid(550, 290, (72, 160, 267), ("Name Status Qty", "Tea Ready 11", "Milk Ready 22"))
    drawing = b"0.8 g 72 510 250 145 re f 0 g\n"
    head = word(72, 600, prose) + word(72, 580, prose)
    cases = [
        # Numbers in a table at the end of a page are no page numbers, and what two tables have in common is no page header.
        ([grid(178)], rows),
        ([grid(760, rows=("Item Quantity Cost", f"Milk {i}1 55", *["Tea 24 43"] * 6)) + word(72, 400, prose) for i in range(2)], ["Item | Quantity | Cost", "Milk | 01 | 55", prose, "Item | Quantity | Cost", "Milk | 11 | 55", prose]),
        # Text beside a table.
        ([small + word(302, 510, "USD")], ["Tea | Ready | 11", "Milk | Ready | 22", "\nUSD\n"]),
        ([small + word(302, 510, "A")], ["Tea | Ready | 11", "Milk | Ready | 22", "\nA\n"]),
        # A heading above a figure.
        ([word(72, 665, "Discussion", 22) + drawing + word(72, 492, "Figure 1. Study design", 10) + word(72, 455, prose)], ["\n## Discussion", "Figure 1. Study design", prose]),
        # The words of a cell, from left to right whatever their order in the file is.
        ([rules(550, 290, 4) + word(72, 534, "Name") + word(200, 534, "Cost") + word(105, 510, "Lee") + word(72, 510, "Anne") + word(200, 510, "15") + word(72, 486, "Bill") + word(200, 486, "20")], ["Anne Lee | 15", "Bill | 20"]),
        # A list goes on below a table.
        ([word(72, 600, "1. Collect the results.") + grid(570) + word(72, 425, "2. Review the results.")], ["Collect the results.", *rows, "Review the results."]),
        # A figure with its caption above it, below a table.
        ([grid() + word(72, 422, "Figure 1. Revenue", 10) + b"0.65 g 72 230 300 175 re f 0 g\n"], [*rows, "Figure 1. Revenue"]),
        ([word(72, 600, "2024.06.15 Report", 18) + word(72, 545, prose)], ["\n## 2024.06.15 Report"]),
        ([head + word(72, 500, "2.10 Methods", 18) + word(72, 470, prose)], ["\n### 2.10 Methods"]),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "a.pdf"
        for pages, wanted in cases:
            path.write_bytes(pdf(pages))
            p = subprocess.run([exe, "--fast", "--image-export-mode", "placeholder", "--output", "-", path], capture_output=True, text=True, timeout=60)
            out = "\n" + re.sub(" +", " ", p.stdout) + "\n"
            assert p.returncode == 0 and not p.stderr, (wanted, p.returncode, p.stderr)
            at = 0
            for s in wanted:
                found = out.find(s, at)
                assert found >= 0, (s, out)
                at = found + len(s)
            for s in wanted:
                assert out.count(s) == wanted.count(s), (s, out)


def check_hidden(exe):
    """Notes that nobody can see are left out. The hidden text of a scan or a drawing stays."""
    def hidden(y, s, mode=3):
        return b"%d Tr\n" % mode + word(72, y, s) + b"0 Tr\n"

    def bitmap(x, y, width, height):
        return b"q %d 0 0 %d %d %d cm BI /W 1 /H 1 /CS /G /BPC 8 ID \xf0 EI Q\n" % (width, height, x, y)

    prose = b"".join(word(72, 700 - 20 * i, f"Line {i} of the text that a reader can see on this page.") for i in range(8))
    layer = b"".join(hidden(700 - 20 * i, f"Line {i} of the text layer that OCR has put on this scan.") for i in range(8))
    strips = b"".join(bitmap(0, y, 612, 90) for y in range(0, 800, 100))
    cases = [
        (prose + hidden(300, "Author: please confirm this."), False),
        (hidden(705, "Author: please confirm this.") + prose, False),
        (prose + bitmap(60, 280, 300, 60) + hidden(300, "Author: please confirm this."), True),
        (prose + b"0.9 g 60 280 300 60 re f 0 g\n" + hidden(300, "Author: please confirm this."), True),
        (prose + b"72 298 m 200 298 l S\n" + hidden(300, "Author: please confirm this."), False),
        # Whatever is painted through these letters.
        (prose + b"q " + hidden(300, "Author: please confirm this.", 7) + b"Q\n", True),
        # A scan in one piece and in strips with gaps between them, also with a stamp, and one without its image.
        (bitmap(0, 0, 612, 792) + layer, True),
        (strips + layer, True),
        (strips + layer + word(400, 760, "Received 2024-06-15"), True),
        (layer + word(300, 30, "7"), True),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "a.pdf"
        for i, (page, stays) in enumerate(cases):
            # The other page has text that can be seen.
            path.write_bytes(pdf([word(72, 600, "The first page is an ordinary one, in a file of two pages."), page]))
            # Markdown has no text of figures.
            p = subprocess.run([exe, "--fast", "--to", "json", "--output", "-", path], capture_output=True, text=True, timeout=60)
            texts = "\n".join(t["text"] for t in json.loads(p.stdout or '{"texts": []}')["texts"])
            want = "Author: please confirm this." if b"Author" in page else "text layer"
            assert p.returncode == 0 and (want in texts) == stays, (i, texts, p.stderr)
            assert page.count(b"reader can see") == texts.count("reader can see"), (i, texts)


def main():
    exe = str(pathlib.Path(sys.argv[1]).resolve())
    check_drawing(exe)
    check_fast(exe)
    check_hidden(exe)
    if not os.environ.get("BLOODLING_PDFIUM"):
        check_open_folder(exe)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)

        def run(*args):
            start = time.monotonic()
            p = subprocess.run([exe, *map(str, args)], capture_output=True, text=True, timeout=120)
            return p.returncode, p.stdout, p.stderr, time.monotonic() - start

        many = tmp / "many.pdf"
        many.write_bytes(pdf([text(i + 1) for i in range(10_001)]))
        code, out, err, took = run(many, "--output", "-")
        assert code == 1 and "10001 pages" in err and "--page-range" in err and not out, (code, err)
        assert took < 5, took
        code, out, err, _ = run(many, "--output", "-", "--page-range", "9999-10001")
        assert code == 0 and out.split("\n\n") == [f"This is the text of page number {i}." for i in (9999, 10000, 10001)], (code, out, err)

        # Time for some of the pages: they are kept, in order and without gaps. The fast mode reads 40,000 pages a second.
        fast = "fast mode" in err
        if not fast:
            check_bad_page(exe)
        seconds = "0.1" if fast else "4"  # the models have to load, also on a busy computer
        for extra in [], [tmp / "other.pdf"]:
            for f in extra:
                f.write_bytes(pdf([text(1)]))
            folder = tmp / f"out{len(extra)}"
            code, _, err, took = run(many, *extra, "--page-range", "1-9999", "--document-timeout", seconds, "--output", folder)
            assert code == 0 and "many.pdf: --document-timeout ended after" in err and took < 10, (code, err, took)
            ready = int(err.split("ended after ")[1].split()[0])
            lines = [l for l in (folder / "many.md").read_text().split("\n") if l]
            assert 0 < ready < 9999 and lines == [f"This is the text of page number {i + 1}." for i in range(ready)], (ready, len(lines))
        code, out, err, _ = run(many, "--page-range", "1-2", "--document-timeout", "0.000001", "--output", "-")
        assert code == 1 and "--document-timeout" in err and not out, (code, err)
        for bad in "0", "-1", "nan", "inf":
            assert run(many, f"--document-timeout={bad}")[0] == 2, bad

        # --fast works with and without models, says nothing about them, and has nothing for a page without text.
        code, out, err, _ = run(many, "--fast", "--page-range", "1", "--output", "-")
        assert code == 0 and out.strip() == "This is the text of page number 1." and not err, (code, out, err)
        code, _, err, _ = run(many, "--fast", "--force-ocr", "--output", "-")
        assert code == 1 and "--force-ocr together with --fast" in err, (code, err)
        code, _, err, _ = run(many, "--no-ocr", "--force-ocr", "--output", "-")
        assert code == 2 and "use one of them" in err, (code, err)
        scan = tmp / "scan.pdf"
        scan.write_bytes(pdf([b"q 612 0 0 792 0 0 cm BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\x00\x00 EI Q"]))
        code, _, err, _ = run(scan, "--fast", "--output", "-")
        assert code == 1 and "The full mode reads the text in its pictures" in err, (code, err)
        # A file that mixes both has the text that is there, and says which pages are missing.
        picture = b"q 612 0 0 792 0 0 cm BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\x00\x00 EI Q"
        scan.write_bytes(pdf([text(1), picture, picture, text(4), b"", picture]))
        code, out, err, _ = run(scan, "--fast", "--output", "-")
        assert code == 0 and "page number 1." in out and "page number 4." in out, (code, err)
        assert "scan.pdf: hardly any readable text on pages 2-3, 6." in err, err

        # So does one with a small picture and nothing else, and the command in the message names the folder.
        scan.write_bytes(pdf([text(1), picture.replace(b"612 0 0 792 0 0", b"200 0 0 200 200 300")]))
        code, out, err, _ = run(scan, "--fast", "--output", "-")
        assert code == 0 and "hardly any readable text on page 2." in err, (code, err)
        code, _, err, _ = run(scan, "--force-ocr", "--artifacts-path", tmp, "--output", "-")
        assert code == 1 and f'bloodling models download --output-dir "{tmp}"' in err, (code, err)

        # In the fast mode the text of all pages comes first. Then these lines take a while to draw over the picture.
        if fast:
            picture = b" q 600 0 0 600 6 6 cm BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\x00\x00 EI Q 0.2 w "
            slow = tmp / "slow.pdf"
            slow.write_bytes(pdf([text(1) + picture + b"".join(b"%d 0 m %d 792 l S " % (i % 600, i % 611) for i in range(10_000))]))
            code, out, err, took = run(slow, "--output", "-")
            assert code == 0 and "base64" in out and "warning" not in err, (code, err)
            for extra in [], [tmp / "other.pdf"]:
                code, out, err, _ = run(slow, *extra, "--document-timeout", f"{took / 2:.2f}", "--output", "-")
                assert code == 0 and "page number 1." in out and "base64" not in out, (code, err)
                assert "slow.pdf: --document-timeout ended before all pictures were ready" in err and "other.pdf" not in err, err

        # Drawn at twice the size these lines would take PDFium three times as long. The last byte of the page says so.
        for count, slow in (1_000, 0), (100_000, 1):
            document = pdf([b"".join(b"%d 0 m %d 792 l S " % (i % 600, i % 611) for i in range(count))])
            assert ask(exe, document, 1)[0][-1] == slow, count
    print("ok")


main()
