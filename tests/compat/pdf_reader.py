"""Checks with hand-made PDF files: the limits for pages, time and lines, and the image that the layout model gets.

usage: python3 tests/compat/pdf_reader.py EXE

It needs what `bloodling models download` gets. With BLOODLING_PDFIUM and an empty BLOODLING_MODELS folder it checks the
simple mode.
"""
import os
import pathlib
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
    # Not always at the same height, where the simple mode would take it for a page header.
    return b"BT /F1 12 Tf 72 %d Td (This is the text of page number %d.) Tj ET" % (300 + i * 37 % 300, i)


def images(exe, document):
    """Ask the reader process about page 1: its content, its image for the layout model, and its pixels at 144 dpi. Returns
    the two images as widths and gray rows."""
    library = os.environ.get("BLOODLING_PDFIUM", "")
    folder = os.environ.get("BLOODLING_MODELS", os.path.expanduser("~/.cache/bloodling/models"))
    asks = b"".join(struct.pack("<IIf", kind, 1, 2) for kind in (1, 3, 2))
    p = subprocess.run([exe, "--bloodling-pdf-reader", library, folder, str(os.getpid())], input=struct.pack("<QQ", len(document), 0) + document + asks, capture_output=True, timeout=60)
    answers, at = [], 0
    while at < len(p.stdout):
        status, size = struct.unpack_from("<IQ", p.stdout, at)
        assert status == 0, status
        answers.append(p.stdout[at + 12:at + 12 + size])
        at += 12 + size
    result = []
    for a in answers[2:]:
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


def main():
    exe = str(pathlib.Path(sys.argv[1]).resolve())
    check_drawing(exe)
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

        # Time for some of the pages: they are kept, in order and without gaps. The simple mode reads 40,000 pages a second.
        simple = "simple mode" in err
        if not simple:
            check_bad_page(exe)
        seconds = "0.1" if simple else "4"  # the models have to load, also on a busy computer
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

        # In the simple mode the text of all pages comes first. Then these lines take a while to draw for the picture.
        if simple:
            picture = b" q 100 0 0 100 400 600 cm BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\x00\x00 EI Q 0.2 w "
            slow = tmp / "slow.pdf"
            slow.write_bytes(pdf([text(1) + picture + b"".join(b"%d 0 m %d 792 l S " % (i % 600, i % 611) for i in range(10_000))]))
            code, out, err, took = run(slow, "--output", "-")
            assert code == 0 and "base64" in out and "warning" not in err, (code, err)
            for extra in [], [tmp / "other.pdf"]:
                code, out, err, _ = run(slow, *extra, "--document-timeout", f"{took / 2:.2f}", "--output", "-")
                assert code == 0 and "page number 1." in out and "base64" not in out, (code, err)
                assert "slow.pdf: --document-timeout ended before all pictures were ready" in err and "other.pdf" not in err, err

        # Drawn at twice the size these lines would take PDFium three times as long.
        for count, width in (1_000, 1224), (100_000, 612):
            document = pdf([b"".join(b"%d 0 m %d 792 l S " % (i % 600, i % 611) for i in range(count))])
            assert images(exe, document)[1][0] == width, count
    print("ok")


main()
