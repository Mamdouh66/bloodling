"""Damages PDF files and images in many ways and checks that bloodling ends with an output or an error, never a crash or a hang.

usage: python3 tests/compat/pdf/hostile.py [--rounds N] [--seed N] [--only NAME] [--keep DIR] FOLDER
       python3 tests/compat/pdf/hostile.py --only NAME --save FOLDER

The first round has hand-made files: loops, bombs and impossible sizes. Each other round damages 40 files of FOLDER. The
memory is that of the command with all processes it starts. Files that break a limit are kept in DIR. A crash of PDFium
itself is fine as long as the command turns it into an error for that file.
"""
import argparse
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXE = Path(os.environ.get("DOCLING_EXE", ROOT / "build" / "bloodling"))
BATCH = 40
SECONDS = 90
# A PDFium process may have 2 GB, and the models need up to 1.7 GB meanwhile.
MEMORY = 4 << 30
IMAGES = {".tif", ".tiff", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
STREAM = re.compile(rb"(<<(?:[^<>]|<(?!<)|>(?!>)|<<(?:[^<>]|<(?!<)|>(?!>))*>>)*>>)\s*stream\r?\n(.*?)\r?\nendstream", re.S)
NUMBER = re.compile(rb"(?<![\w.#/])[-+]?\d+(?:\.\d+)?(?![\w.])")
VALUES = [b"0", b"-1", b"1", b"1e9", b"0.0000001", b"2147483647", b"-2147483648", b"4294967296", b"99999999999999999999", b"65536", b"null", b"[]", b"<<>>"]
KEYS = [b"/MediaBox [0 0 99999999 99999999]", b"/MediaBox [0 0 0 0]", b"/MediaBox [100 100 -5 1e30]", b"/Rotate 45", b"/Rotate -2147483648",
        b"/UserUnit 1e20", b"/CropBox [9e9 9e9 9e9 9e9]", b"/Count 2147483647", b"/Width 100000", b"/Height 100000", b"/BitsPerComponent 255",
        b"/Filter [/FlateDecode /FlateDecode /LZWDecode]", b"/Filter /JBIG2Decode", b"/Filter /JPXDecode", b"/Filter /CCITTFaxDecode",
        b"/DecodeParms << /Predictor 15 /Columns 2147483647 /Colors 255 >>", b"/Length 2147483647", b"/FirstChar -5", b"/LastChar 2147483647",
        b"/Encoding /Identity-H", b"/Subtype /Type3", b"/W [0 2147483647 9]", b"/DW -99999"]
DRAWING = [b"q " * 5000, b"Q " * 5000, b"BT " * 300, b"ET ", b"1e30 0 0 1e30 0 0 cm ", b"0 0 0 0 0 0 cm ", b"1e-30 0 0 1e-30 0 0 Tm ", b"(a) Tj " * 3000,
           b"[(a) -1e9 (b) 1e9] TJ ", b"/F1 1e20 Tf ", b"/F1 -1 Tf ", b"99999999 Tz ", b"0 0 m 1e9 1e9 l S " * 500, b"0 0 1e9 1e9 re f ", b"BI /W 9999 /H 9999 ID x EI "]


def objects(data):
    return [m.span() for m in re.finditer(rb"\d+ \d+ obj\b.*?\bendobj", data, re.S)]


def damage_text(r, s):
    """Change numbers, keys and references of a dictionary or a content stream."""
    for _ in range(r.randrange(1, 6)):
        numbers = [m.span() for m in NUMBER.finditer(s)]
        kind = r.randrange(5)
        if kind < 2 and numbers:
            a, b = r.choice(numbers)
            s = s[:a] + r.choice(VALUES) + s[b:]
        elif kind == 2 and b"<<" in s:
            at = r.choice([m.end() for m in re.finditer(rb"<<", s)])
            s = s[:at] + b" " + r.choice(KEYS) + b" " + s[at:]
        elif kind == 3 and s:
            i = r.randrange(len(s))
            j = min(len(s), i + r.randrange(1, 400))
            s = s[:i] + s[i:j] * r.choice([0, 2, 50]) + s[j:]
        elif s:
            i = r.randrange(len(s))
            s = s[:i] + r.choice(DRAWING) + s[i:]
    return s


def damage(r, data):
    """Change one to four objects. Compressed streams are unpacked, changed and packed again, so that PDFium sees the change."""
    for _ in range(r.randrange(1, 5)):
        spans = objects(data)
        if not spans:
            break
        a, b = r.choice(spans)
        whole = data[a:b]
        m = STREAM.search(whole)
        if m and r.random() < 0.7:
            head, body = m.group(1), m.group(2)
            packed = b"/FlateDecode" in head
            try:
                body = zlib.decompress(body) if packed else body
            except zlib.error:
                packed = False
            if len(body) < 2_000_000:
                body = damage_text(r, body) if r.random() < 0.8 else bytes(r.randrange(256) if r.random() < 0.01 else c for c in body)
            body = zlib.compress(body) if packed else body
            head = re.sub(rb"/Length\s+\d+(?:\s+\d+\s+R)?", b"/Length %d" % len(body), head)
            whole = whole[:m.start()] + head + b"\nstream\n" + body + b"\nendstream" + whole[m.end():]
        elif r.random() < 0.2:
            whole = b""
        else:
            whole = whole[:20] + damage_text(r, whole[20:-6]) + whole[-6:]
        data = data[:a] + whole + data[b:]
    if r.random() < 0.1:
        data = data[:r.randrange(len(data))]
    return data


def damage_image(r, data):
    """Change some bytes, most of them in the headers, where the sizes are."""
    data = bytearray(data)
    order = {b"II*\0": "<", b"MM\0*": ">"}.get(bytes(data[:4]))
    for _ in range(r.choice([1, 1, 2, 4, 10])):
        kind, n = r.random(), len(data)
        if n < 16:
            break
        first = struct.unpack_from(f"{order}I", data, 4)[0] if order else n
        if first + 14 < n and kind < 0.6:
            # A field of an entry in the directory of a TIFF file: tag, type, count or value.
            entry = first + 2 + 12 * r.randrange(max(1, struct.unpack_from(f"{order}H", data, first)[0]))
            field, form = r.choice([(0, "H"), (2, "H"), (4, "I"), (8, "I"), (8, "I"), (8, "I")])
            value = r.choice([0, 1, 2, 3, 7, 8, 16, 255, 65535, 65536, 1000000, 0x7FFFFFFF, 0xFFFFFFF0, 0xFFFFFFFF, n, n - 1, r.randrange(n)])
            if entry + 12 <= n:
                struct.pack_into(order + form, data, entry + field, value & (0xFFFF if form == "H" else 0xFFFFFFFF))
        elif kind < 0.9:
            data[r.randrange(min(n, 200) if kind < 0.75 else n)] = r.randrange(256)
        elif kind < 0.95:
            at = r.randrange(n)
            del data[at:at + r.choice([1, 4, 100, n])]
        else:
            at = r.randrange(n)
            data[at:at] = data[:50]
    return bytes(data)


def pdf(objs, root=1):
    """A file from a list of object bodies. The cross-reference table is left out: PDFium builds it."""
    return b"%PDF-1.7\n" + b"".join(b"%d 0 obj\n%s\nendobj\n" % (i + 1, o) for i, o in enumerate(objs)) + b"trailer << /Root %d 0 R >>\n%%%%EOF" % root


def stream(body, extra=b"", pack=True):
    body = zlib.compress(body, 9) if pack else body
    return b"<< /Length %d %s %s >>\nstream\n%s\nendstream" % (len(body), b"/Filter /FlateDecode" if pack else b"", extra, body)


def page(content, resources=b"", box=b"0 0 612 792", more=()):
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    return pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                b"<< /Type /Page /Parent 2 0 R /MediaBox [%s] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> %s >> >>" % (box, resources),
                content, font, *more])


def png(width, height, rows):
    """A black and white PNG file. The checksums are right."""
    chunks = (b"IHDR", struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)), (b"IDAT", zlib.compress(rows, 9)), (b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + b"".join(struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b)) for k, b in chunks)


def tiff(width, height, packing, data, pages=1, after=0, strips=1):
    """A black and white TIFF file. All pages have the same data, and AFTER is the place of the page after the last one."""
    out, at = b"II*\0" + struct.pack("<I", 8 + len(data)) + data, 8 + len(data)
    tags = (256, width), (257, height), (258, 1), (259, packing), (262, 0), (273, 8), (278, height), (279, len(data))
    entries = b"".join(struct.pack("<HHII", tag, 4, strips if tag in (273, 279) else 1, value) for tag, value in tags)
    size = 6 + len(entries)
    return out + b"".join(struct.pack("<H", len(tags)) + entries + struct.pack("<I", at + size * (i + 1) if i + 1 < pages else after) for i in range(pages))


def images():
    """The same for images."""
    line = 8000 // 8 + 1
    return {
        "large.png": png(8000, 8000, bytes(line * 8000)),
        "too-large.png": png(60000, 60000, bytes(line * 100)),
        "bomb.png": png(100, 100, bytes(1 << 30)),
        "line.png": png(60000, 1, bytes(7501)),
        "long-line.png": png(1_000_000, 1, bytes(125_001)),
        "loop.tif": tiff(100, 100, 1, bytes(1300), after=1308),
        "many-pages.tif": tiff(8, 8, 1, bytes(8), pages=200_000),
        "slow-pages.tif": tiff(8000, 8000, 4, b"\0" * 1000, pages=10),
        "many-strips.tif": tiff(8000, 8000, 1, bytes(1000), strips=0x7FFFFFFF),
        "fax.tif": tiff(65000, 1000, 4, b"\xff" * 1_000_000),
        "fax-lines.tif": tiff(1000, 65000, 3, b"\x35" * 1_000_000),
        "empty.tif": b"II*\0\x08\0\0\0",
    }


def handmade():
    """Files that ask for far more than they hold."""
    text = b"BT /F1 12 Tf 50 700 Td (Hello) Tj ET "
    form = b"/Type /XObject /Subtype /Form /BBox [0 0 612 792] "
    levels = [stream(b"/X Do " * 10, form + b"/Resources << /XObject << /X %d 0 R >> >>" % (7 + i)) for i in range(12)] + [stream(text, form)]
    image = b"/Type /XObject /Subtype /Image /ColorSpace /DeviceRGB /BitsPerComponent 8 /Width %d /Height %d"
    many = 200_000
    alef = b"/CIDInit /ProcSet findresource begin begincmap 1 begincodespacerange <00> <FF> endcodespacerange 1 beginbfchar <41> <%s> endbfchar endcmap end" % (b"0627" * 40_000)
    right_to_left = b"/Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 6 0 R >> >>"
    small = b"BT /F1 0.3 Tf 0.1 0.3 Td (Hello) Tj ET "
    huge = b"1" + b"0" * 20 + b" 0 0 1" + b"0" * 20 + b" 0 0 cm "
    far = b"/Type /XObject /Subtype /Form /BBox [0 0 1 1] /Resources << /XObject << /I 7 0 R >> >>"
    files = {
        "loop-page-tree": pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [2 0 R 2 0 R] /Count 2000000000 >>"]),
        "loop-parent": pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Parent 3 0 R /Kids [3 0 R] /Count 1 >>", b"<< /Type /Pages /Parent 2 0 R /Kids [2 0 R] /Count 1 >>"]),
        "loop-form": page(stream(b"/X Do " + text), b"/XObject << /X 6 0 R >>", more=[stream(b"/X Do ", form + b"/Resources << /XObject << /X 6 0 R >> >>")]),
        "bomb-forms": page(stream(b"/X Do " + text), b"/XObject << /X 6 0 R >>", more=levels),
        "bomb-flate": page(stream(b" " * (1 << 30))),
        "bomb-text": page(stream(b"BT /F1 1 Tf 1 1 Td " + b"(aaaaaaaaaa) Tj " * 1_000_000 + b"ET")),
        "bomb-image": page(stream(text + b"612 0 0 792 0 0 cm /I Do"), b"/XObject << /I 6 0 R >>", more=[stream(b"\0" * (1 << 28), image % (60000, 60000))]),
        "many-pages": pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b"3 0 R " * many, many),
                           b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
                           stream(text), b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]),
        "huge-page": page(stream(text), box=b"0 0 14400000 14400000"),
        "tiny-page": page(stream(text), box=b"0 0 0.0001 0.0001"),
        "tall-page": page(stream(small), box=b"0 0 1 999000"),
        "wide-page": page(stream(small), box=b"0 0 999000 1"),
        "narrow-slow-page": page(stream(small + b"".join(b"0.5 0 m 0.5 500 l S " for _ in range(50_000))), box=b"0 0 1 500"),
        "bomb-right-to-left": page(stream(b"BT /F1 12 Tf 50 700 Td (A) Tj ET"), more=[stream(alef)]).replace(b"/Font << /F1 5 0 R >>", right_to_left),
        "bomb-font-names": page(stream(text), more=[stream(b"<<" + b"/FontName/A " * 150 + b">>", b"/Type /ObjStm /N 0 /First 0"), stream((b"<<" + b"/FontName/A " * 150 + b">>") * 17_000, b"/Type /ObjStm /N 0 /First 0")]),
        "far-link": page(stream(text)).replace(b"/Contents 4 0 R", b"/Contents 4 0 R /Annots [<< /Type /Annot /Subtype /Link /Rect [0 0 " + b"9" * 40 + b" 10] /A << /S /URI /URI (http://a.b) >> >>]"),
        "far-image": page(stream(text + huge + b"/X Do"), b"/XObject << /X 6 0 R >>", more=[stream(huge + b"/I Do", far), stream(b"\0" * 300, image % (10, 10))]),
        "far-lines": page(stream(b"BT /F1 48 Tf 20000050 700 Td (Hello) Tj ET " + b"0 0 m 20000100 0 l 20000100 500 l 0 500 l s 20000100 0 m 0 0 l S"), box=b"20000000 0 20000600 800"),
        "negative-font-size": page(stream(b"q -1 0 0 -1 200 700 cm BT /F1 -12 Tf 0 0 Td (Hello) Tj ET Q")),
        "flipped-negative-font-size": page(stream(b"q 1 0 0 -1 0 800 cm BT /F1 -12 Tf 100 100 Td (Hello) Tj ET Q")),
        "many-links": page(stream(b"BT /F1 1 Tf " + b"1 0 0 1 50 %d Tm (Hello) Tj " * 700 % tuple(range(700)) + b"ET")).replace(b"/Contents 4 0 R", b"/Contents 4 0 R /Annots [" + b"".join(
            b"<< /Type /Annot /Subtype /Link /Rect [300 0 400 10] /A << /S /URI /URI (http://a.b/%d) >> >>" % i for i in range(10_000)) + b"]"),
        "many-lines": page(stream(b"".join(b"%d %d m %d 700 l S " % (i % 600, i % 790, i % 611) for i in range(400_000)))),
        "many-boxes": page(stream(b"".join(b"BT /F1 3 Tf %d %d Td (x%d) Tj ET " % (i * 7 % 600, i * 13 % 790, i) for i in range(150_000)))),
        "deep-array": page(stream(b"[" * 200_000)),
        "deep-object": pdf([b"<< /Type /Catalog /Pages 2 0 R /X " + b"[" * 200_000 + b">>", b"<< /Type /Pages /Kids [] /Count 0 >>"]),
        "empty": b"%PDF-1.7\n",
    }
    return {f"{name}.pdf": data for name, data in files.items()} | images()


# Unusual, but not damaged: the text has to come out.
READABLE = {f"{name}.pdf" for name in ("tall-page", "wide-page", "narrow-slow-page", "bomb-font-names", "far-link", "far-image", "far-lines", "negative-font-size", "flipped-negative-font-size", "many-links")}


def memory(pid):
    """Resident bytes of a process and everything below it."""
    rows = [tuple(map(int, l.split())) for l in subprocess.run(["ps", "-axo", "pid=,ppid=,rss="], capture_output=True, text=True, check=True).stdout.splitlines()]
    mine, total = {pid}, 0
    for _ in range(4):
        mine |= {p for p, parent, _ in rows if parent in mine}
    for p, _, rss in rows:
        total += rss if p in mine else 0
    return total * 1024


def run(paths, out, readable=False):
    """Convert the files. Returns what went wrong or None, the seconds and the largest memory."""
    # With four threads there is one model process, and on a Mac one more for the graphics processor. So the limit of the memory
    # means the same on every computer.
    cmd = [EXE, *paths, "-q", "--threads", "4", "--to", "md", "--to", "json", "--max-output", "50", "--output", out]
    begin, peak, why = time.time(), 0, None
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
        try:
            while p.poll() is None:
                time.sleep(0.05)
                peak = max(peak, memory(p.pid))
                if time.time() - begin > SECONDS:
                    why = "time limit"
                elif peak > MEMORY:
                    why = f"{peak >> 20} MB"
                if why:
                    break
        finally:
            if p.poll() is None:
                os.killpg(p.pid, 9)
                p.wait()
        err.seek(0)
        said = err.read()
        message = said[-300:].decode(errors="replace")
    left = [f.name for f in out.rglob("*.blood-tmp-*")] if out.exists() else []
    made = [p.read_text() for p in out.glob("*.md")] if out.exists() else []
    shutil.rmtree(out, ignore_errors=True)
    if not why and p.returncode not in (0, 1):
        why = f"exit {p.returncode}: {message}"
    elif not why and b"converter crashed" in said:  # the command goes on after a crash and names the file
        why = "crash"
    elif not why and p.returncode == 0 and len(made) < len(paths):
        why = f"{len(made)} outputs for {len(paths)} files, but no error"
    elif not why and readable and "Hello" not in "".join(made):
        why = f"no text in the output: {message}"
    elif not why and left:
        why = f"left {left[0]}"
    return why, time.time() - begin, peak


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--only", default="", help="hand-made files with this in the name")
    parser.add_argument("--save", action="store_true", help="only write the hand-made files to FOLDER")
    parser.add_argument("--keep", type=Path, default=ROOT / ".local-pdf" / "hostile")
    args = parser.parse_args()
    if args.save:
        args.folder.mkdir(parents=True, exist_ok=True)
        for name, data in handmade().items():
            if args.only in name:
                (args.folder / name).write_bytes(data)
        return 0
    seeds = [(p.name, p.read_bytes()) for p in sorted(args.folder.rglob("*")) if p.suffix in IMAGES | {".pdf"} and p.stat().st_size < 3_000_000]
    if not seeds:
        sys.exit(f"no PDF files or images under 3 MB in {args.folder}")
    r = random.Random(args.seed)
    args.keep.mkdir(parents=True, exist_ok=True)
    found = 0
    with tempfile.TemporaryDirectory(dir=args.keep.parent, prefix="hostile-") as t:
        t = Path(t)
        for n in range(args.rounds + 1):
            files = {k: v for k, v in handmade().items() if args.only in k} if n == 0 else {f"{args.seed}-{n}-{k}-{name}": (damage if name.endswith(".pdf") else damage_image)(r, data) for k in range(BATCH) for name, data in [r.choice(seeds)]}
            folder = t / str(n)
            folder.mkdir()
            for name, data in files.items():
                (folder / name).write_bytes(data)
            paths = sorted(folder.iterdir())
            why, took, peak = (None, 0, 0) if n == 0 else run(paths, t / "out")
            print(f"round {n}: {why or 'ok'}, {took:.1f} s, {peak >> 20} MB" if n else "hand-made files, one by one:", flush=True)
            if n == 0 or why or took > 30:
                for p in paths:
                    why, took, peak = run([p], t / "out", p.name in READABLE)
                    if why or took > 20:
                        found += 1
                        shutil.copy(p, args.keep / p.name)
                    if why or took > 20 or n == 0:
                        print(f"  {p.name}: {why or 'ok'}, {took:.1f} s, {peak >> 20} MB", flush=True)
            shutil.rmtree(folder)
    print(f"{found} findings")
    return found > 0


if __name__ == "__main__":
    sys.exit(main())
