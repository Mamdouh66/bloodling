"""Compares pages of picture files with Docling's own backend for images: their size, their pixels, and three other scales.

usage: python3 tests/compat/pdf/scans.py EXE [FILE]...

Without files it makes some with Pillow, among them the kinds of TIFF that scanners write. It needs the packages of
requirements.txt, but no models.
"""
import io
import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np
from docling.backend.image_backend import _ImagePageBackend, _oriented_frame
from docling.utils.image_utils import IMAGE_INPUT_FORMATS, open_image, to_rgb
from PIL import Image

SCALES = 1.0, 3.0, 0.6


def picture(width, height):
    y, x = np.mgrid[0:height, 0:width]
    return Image.fromarray(np.stack([(x * 3 + y) % 256, np.sin(x / 9) * np.cos(y / 7) * 127 + 128, (x ^ y) % 256], -1).astype(np.uint8))


def runs(width, height):
    """Black and white lines with runs of all lengths that have codes of their own."""
    random = np.random.default_rng(5)
    rows = np.zeros((height, width), bool)
    for y in range(height):
        x, black = 0, bool(y % 3 == 0)
        while x < width:
            n = int(random.choice([1, 2, 3, 8, 63, 64, 65, 200, 1000, 1728, 1792, 2560, y + 1]))
            rows[y, x:x + n] = black
            x, black = x + n, not black
    return Image.fromarray(rows)


def tiff(big, tags, chunks):
    """A TIFF file of a kind that Pillow does not write."""
    order = ">" if big else "<"
    out = bytearray(b"MM\0*\0\0\0\0" if big else b"II*\0\0\0\0\0")
    places = []
    for c in chunks:
        places.append(len(out))
        out += c
    first = 324 if 322 in tags else 273
    entries = b""
    for tag, value in sorted({**tags, first: places, 325 if 322 in tags else 279: [len(c) for c in chunks]}.items()):
        values = value if isinstance(value, list) else [value]
        data = struct.pack(f"{order}{len(values)}I", *values)
        if len(data) > 4:
            out += data
            data = struct.pack(f"{order}I", len(out) - len(data))
        entries += struct.pack(f"{order}HHI", tag, 4, len(values)) + data
    out[4:8] = struct.pack(f"{order}I", len(out))
    return bytes(out + struct.pack(f"{order}H", len(entries) // 12) + entries + bytes(4))


def samples():
    rgb = picture(203, 151)
    gray, lines, palette = rgb.convert("L"), runs(2700, 300), rgb.quantize(200)
    clear = rgb.convert("RGBA")
    clear.putalpha(Image.fromarray((np.mgrid[0:151, 0:203][1] * 255 // 202).astype(np.uint8)))
    kinds = {"rgb": rgb, "gray": gray, "clear": clear, "palette": palette, "lines": lines, "cmyk": rgb.convert("CMYK")}

    def save(kind, image, **options):
        out = io.BytesIO()
        # A copy, because Pillow leaves the settings of a JPEG in the image that it saved.
        image.copy().save(out, kind, **options)
        return out.getvalue()

    for name, image in kinds.items():
        for packing in None, "tiff_lzw", "packbits", "tiff_adobe_deflate":
            yield f"{name} {packing}.tif", save("TIFF", image, compression=packing, dpi=(300, 200))
        if name != "cmyk":
            yield f"{name}.png", save("PNG", image, dpi=(150, 75))
    for packing in "group3", "group4", "tiff_ccitt":
        yield f"{packing}.tif", save("TIFF", lines, compression=packing, dpi=(204, 98))
        yield f"{packing} black.tif", save("TIFF", lines, compression=packing, tiffinfo={262: 0})
    yield "group3 mixed.tif", save("TIFF", lines, compression="group3", tiffinfo={292: 1})
    for image in rgb, gray, rgb.convert("YCbCr"):
        yield f"jpeg {image.mode}.tif", save("TIFF", image, compression="jpeg", tiffinfo={278: 16})
    yield "pages.tif", save("TIFF", rgb, save_all=True, append_images=[gray, lines, clear], compression="tiff_lzw")
    yield "centimeters.tif", save("TIFF", rgb, resolution_unit=3, dpi=(100, 100))
    deep = Image.fromarray((np.mgrid[0:90, 0:70][0] * 700).astype(np.uint16))
    yield "gray 16.tif", save("TIFF", deep)
    yield "gray 16.png", save("PNG", deep)
    pixels = np.array(rgb)
    height, width, _ = pixels.shape
    padded = np.zeros((160, 208, 3), np.uint8)
    padded[:height, :width] = pixels
    for big in False, True:
        plain = {256: width, 257: height, 258: [8] * 3, 262: 2, 277: 3}
        yield f"planes {big}.tif", tiff(big, {**plain, 259: 8, 278: 50, 284: 2}, [zlib.compress(pixels[y:y + 50, :, c].tobytes()) for c in range(3) for y in range(0, height, 50)])
        yield f"tiles {big}.tif", tiff(big, {**plain, 259: 1, 322: 16, 323: 32}, [padded[y:y + 32, x:x + 16].tobytes() for y in range(0, 160, 32) for x in range(0, 208, 16)])
        wide = pixels.astype(np.int64) * 257
        wide[:, 1:] -= wide[:, :-1].copy()
        yield f"rgb 16 {big}.tif", tiff(big, {**plain, 258: [16] * 3, 259: 8, 278: height, 317: 2}, [zlib.compress((wide % 65536).astype(">u2" if big else "<u2").tobytes())])
    nibbles = np.array(gray)[:, :200] >> 4
    yield "gray 4.tif", tiff(False, {256: 200, 257: height, 258: 4, 259: 1, 262: 0, 277: 1, 278: height}, [(nibbles[:, ::2] << 4 | nibbles[:, 1::2]).tobytes()])
    yield "from the right.tif", tiff(False, {256: 2700, 257: 300, 258: 1, 259: 1, 262: 0, 266: 2, 277: 1, 278: 300}, [np.packbits(~np.array(lines), axis=1, bitorder="little").tobytes()])
    for quality, sampling in (95, 0), (75, 2), (50, 1):
        yield f"{quality}.jpg", save("JPEG", rgb, quality=quality, subsampling=sampling, dpi=(96, 96))
    yield "gray.jpg", save("JPEG", gray)
    yield "cmyk.jpg", save("JPEG", rgb.convert("CMYK"))
    yield "progressive.jpg", save("JPEG", picture(640, 480), progressive=True)
    for turn in range(1, 9):
        exif = Image.Exif()
        exif.update({0x112: turn, 0x11A: 200.0, 0x11B: 100.0, 0x128: 2})
        for kind in "JPEG", "PNG", "WEBP":
            yield f"turn {turn} {kind}", save(kind, rgb, exif=exif)
        yield f"turn {turn} TIFF", save("TIFF", rgb, exif=exif, dpi=(200, 200))
    for name in "rgb", "gray", "palette", "lines":
        yield f"{name}.bmp", save("BMP", kinds[name], dpi=(120, 120))
    yield "clear.gif", save("GIF", palette, transparency=5)
    yield "clear.webp", save("WEBP", clear, lossless=True)
    yield "lossy.webp", save("WEBP", rgb, quality=80)


def read(exe, data, count):
    """Ask the reader process for the pages and their pixels."""
    asks = b"".join(struct.pack("<IIf", kind, no + 1, scale) for no in range(count) for kind, scale in [(1, 0)] + [(2, s) for s in SCALES])
    out = subprocess.run([exe, "--bloodling-pdf-reader", "", "", str(os.getpid())], input=struct.pack("<QQ", len(data), 0) + data + asks, capture_output=True, timeout=60).stdout
    answers, at = [], 0
    while at < len(out):
        status, size = struct.unpack_from("<IQ", out, at)
        assert status == 0, out[at + 12:]
        answers.append(out[at + 12:at + 12 + size])
        at += 12 + size
    return answers


def main():
    exe = str(Path(sys.argv[1]).resolve())
    files = [(p, Path(p).read_bytes()) for p in sys.argv[2:]] or list(samples())
    pages = bad = 0
    for name, data in files:
        image = open_image(data, IMAGE_INPUT_FORMATS)
        # Of animations only the first picture is a page here.
        count = getattr(image, "n_frames", 1) if image.format == "TIFF" else 1
        answers = read(exe, data, count)
        assert struct.unpack("<I", answers[0]) == (count,), (name, answers[0])
        for no in range(count):
            image.seek(no)
            frame, dpi = _oriented_frame(image)
            page = _ImagePageBackend(to_rgb(frame), no, dpi)
            for scale, answer in zip(SCALES, answers[no * 4 + 2:]):
                want = page.get_page_image(scale=scale)
                size = struct.unpack_from("<IIff", answer)
                same = size[:2] == want.size and np.allclose(size[2:], page.get_size().as_tuple(), rtol=1e-6) and answer[16:] == want.tobytes()
                pages += 1
                if not same:
                    bad += 1
                    print(f"{name}, page {no + 1}, scale {scale}: other pixels or another size, {size} and {want.size} {page.get_size()}")
    print(f"{pages - bad} of {pages} page images equal")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
