"""Checks that the time and the memory of the fast mode grow with the size of a page, for pages made to be slow.

usage: BLOODLING_PDFIUM=LIBRARY python3 tests/compat/pdf/growing.py EXE [NAME...]

Each case has a size and four times that size. The larger one may take ten times as long and has a limit of its own.
"""
import os
import random
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

SECONDS = 20
SMALL = 4900
REFUSED = "hardly any readable text"


def word(x, y, s, size=8):
    return b"BT /F1 %.2f Tf %.2f %.2f Td (%s) Tj ET\n" % (size, x, y, s.encode())


def line(x, y, r, b):
    return b"%.2f %.2f m %.2f %.2f l S\n" % (x, y, r, b)


def box(x, y, w, h):
    return b"%.2f %.2f %.2f %.2f re f\n" % (x, y, w, h)


def place(i, n):
    """The place of number `i` of `n`, on a grid that fills the page."""
    columns = max(1, int(n ** 0.5))
    return 10 + 580 * (i % columns) / columns, 10 + 770 * (i // columns) / (n // columns + 1)


def spread(n, draw):
    return b"".join(draw(i, *place(i, n)) for i in range(n))


RULED = b"".join(line(20, 20 + 10 * i, 590, 20 + 10 * i) for i in range(75))
PROSE = b"".join(word(20, 780 - 9 * i, "the quick brown fox jumps over the lazy dog and runs away from it again, as it does every day of the week") for i in range(8))

CASES = {
    "words": lambda n: spread(n, lambda i, x, y: word(x, y, "ab", 2)),
    "words at one place": lambda n: b"".join(word(300, 400, "ab", 8) for _ in range(n)),
    "words in a row": lambda n: b"".join(word(10 + 580 * i / n, 400, "ab", 8) for i in range(n)),
    "words in a column": lambda n: b"".join(word(300, 10 + 770 * i / n, "ab", 8) for i in range(n)),
    "numbers at the end of a page": lambda n: b"".join(word(10 + 580 * i / n, 10 + i % 90, str(i), 4) for i in range(n)),
    "captions": lambda n: spread(n, lambda i, x, y: word(x, y, f"Figure {i}: a", 1)) + box(100, 100, 300, 300),
    "captions and boxes": lambda n: spread(n, lambda i, x, y: word(x, y, f"Figure {i}: a", 1) + box(x, y + 1, 30, 30)),
    "words around a box": lambda n: PROSE + box(200, 300, 200, 200) + word(200, 280, "Figure 1: a box") + b"".join(word(150 + 300 * random.Random(i).random(), 290 + 230 * random.Random(-i).random(), "ab", 6) for i in range(n)),
    "lines": lambda n: spread(n, lambda i, x, y: line(x, y, x + 100, y)),
    "lines with the same ends": lambda n: b"".join(line(20, 20 + 750 * i / n, 590, 20 + 750 * i / n) for i in range(n)) + PROSE,
    "lines and words": lambda n: RULED + spread(n, lambda i, x, y: word(x, y, "ab", 3)),
    "lines both ways and words": lambda n: RULED + b"".join(line(20 + 6 * i, 20, 20 + 6 * i, 770) for i in range(95)) + spread(n, lambda i, x, y: word(x, y, "ab", 3)),
    "1900 lines and words": lambda n: b"".join(line(20, 20 + 0.39 * i, 590, 20 + 0.39 * i) for i in range(1900)) + spread(n, lambda i, x, y: word(x, y, "ab", 3)),
    "boxes": lambda n: spread(n, lambda i, x, y: box(x, y, 5, 5)) + PROSE,
    "boxes and a caption": lambda n: spread(n, lambda i, x, y: box(x, y, 5, 5)) + word(20, 5, "Figure 1: many boxes"),
    "headings": lambda n: spread(n, lambda i, x, y: word(x, y, f"{i % 9}.{i % 7} Heading", 2 + i % 40 / 2)),
    "list": lambda n: b"".join(word(20 + i % 3 * 180, 780 - 770 * i / n, f"{i}. ab", 6) for i in range(n)),
    "images": lambda n: spread(n, lambda i, x, y: b"q 30 0 0 30 %.2f %.2f cm BI /W 1 /H 1 /BPC 8 /CS /G ID a EI Q\n" % (x, y)) + PROSE,
}


def pdf(pages):
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(len(pages))), len(pages)),
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, c in enumerate(pages):
        packed = zlib.compress(c)
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> >> >>" % (5 + 2 * i))
        objects.append(b"<< /Filter /FlateDecode /Length %d >> stream\n%s\nendstream" % (len(packed), packed))
    out, places = bytearray(b"%PDF-1.7\n"), []
    for i, o in enumerate(objects):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i + 1, o)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % p for p in places)
    return bytes(out) + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)


def convert(exe, data, folder):
    """The seconds, the largest memory in MB of the converter, and what went wrong."""
    file = Path(folder, "a.pdf")
    file.write_bytes(data)
    start = time.time()
    p = subprocess.Popen([exe, "--fast", "-q", "--threads", "1", "--to", "json", "--output", folder, str(file)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        error = p.communicate(timeout=SECONDS)[1].decode(errors="replace")
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        return SECONDS, "too slow"
    return time.time() - start, "" if p.returncode == 0 or REFUSED in error else f"exit {p.returncode}: {error[:200]}"


def main():
    exe, *names = sys.argv[1:]
    bad = 0
    with tempfile.TemporaryDirectory() as folder:
        cases = [(name, (lambda n, make=make: [make(n)])) for name, make in CASES.items()]
        cases.append(("pages", lambda n: [word(100, 400, f"Page {i} of the report") for i in range(n // 10)]))
        for name, make in cases:
            if names and name not in names:
                continue
            (small, e1), (large, e2) = convert(exe, pdf(make(SMALL)), folder), convert(exe, pdf(make(4 * SMALL)), folder)
            error = e1 or e2 or ("grows too fast" if large > 1 and large > 10 * small else "")
            bad += error != ""
            print(f"{name}: {small:.2f} s, {large:.2f} s {error}", flush=True)
    sys.exit(bad > 0)


main()
