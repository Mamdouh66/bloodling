"""Compares every kind of TIFF file that the reader could take for one that it knows with Docling and Pillow.

usage: python3 tests/compat/pdf/tiffs.py EXE [--all]

Each file has to give the pixels of Docling, or an error. An error where Docling has a picture is only counted. The
files are made here, without the TIFF writer of Pillow, which knows few of these kinds. It needs the packages of
requirements.txt, but no models.
"""
import io
import itertools
import os
import struct
import subprocess
import sys
import zlib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np
from docling.backend.image_backend import _oriented_frame
from docling.utils.image_utils import IMAGE_INPUT_FORMATS, open_image, to_rgb
from PIL import Image

from scans import tiff

WIDTH, HEIGHT = 21, 13
COLORS = {0: 1, 1: 1, 2: 3, 3: 1, 5: 4, 6: 3}
EXTRAS = None, [0], [1], [2], [3], [999], [0, 0], [1, 0], [2, 0], [0, 2], [2, 2], [1, 0, 0], [0, 0, 0], [0, 0, 0, 0]


def bits_of(values, bits, big):
    """Rows of samples as bytes."""
    if bits == 16:
        return values.astype(">u2" if big else "<u2").tobytes()
    if bits == 8:
        return values.astype(np.uint8).tobytes()
    places = (values[..., None] >> np.arange(bits)[::-1]) & 1
    return np.packbits(places.reshape(len(values), -1).astype(np.uint8), axis=1).tobytes()


def lzw(data):
    """Without any compression: the codes of the bytes, and a new table before they need ten bits."""
    codes = []
    for i in range(0, len(data), 200):
        codes += [256, *data[i:i + 200]]
    bits = "".join(f"{c:09b}" for c in codes + [257])
    bits += "0" * (-len(bits) % 8)
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


def packbits(data):
    return b"".join(bytes([len(data[i:i + 100]) - 1]) + data[i:i + 100] for i in range(0, len(data), 100))


PACKINGS = {1: bytes, 5: lzw, 8: zlib.compress, 32773: packbits, 32946: zlib.compress}


def jpeg(values, transform):
    """A JPEG stream with one, three or four samples, and whether the three are brightness and two colors."""
    kind = {1: "L", 3: "RGB", 4: "CMYK"}[values.shape[-1]]
    out = io.BytesIO()
    image = Image.fromarray(values.astype(np.uint8).squeeze(), kind)
    image.save(out, "JPEG", quality=95, subsampling=0, **({"keep_rgb": not transform} if kind == "RGB" else {}))
    return out.getvalue()


def pieces(values, tiled):
    """The strips or tiles of a picture."""
    if not tiled:
        return [values[y:y + 5] for y in range(0, HEIGHT, 5)]
    full = np.zeros((16, 32, *values.shape[2:]), values.dtype)
    full[:HEIGHT, :WIDTH] = values
    return [full[:, x:x + 16] for x in (0, 16)]


def files():
    random = np.random.default_rng(3)
    for color, bits, extras, big, reversed_bits, form in itertools.product(COLORS, (1, 2, 4, 8, 16), EXTRAS, (False, True), (False, True), (None, 2, 3)):
        # Four samples without a word about the last one are a kind of their own.
        for untold in (0, 1) if extras is None else (0,):
            count = COLORS[color] + len(extras or []) + untold
            values = random.integers(0, 1 << bits, (HEIGHT, WIDTH, count))
            tags = {256: WIDTH, 257: HEIGHT, 258: [bits] * count, 262: color, 277: count}
            if extras:
                tags[338] = extras
            if reversed_bits:
                tags[266] = 2
            if form:
                if bits < 8 or extras or untold or reversed_bits:
                    continue
                tags[339] = [form] * count
            if color == 3:
                tags[320] = [int(v) for v in random.integers(0, 65536, 3 << bits)] if bits < 16 else [0] * 768
            # Every packing for both ways to order the samples, with one of the ways to cut and to predict.
            for planes, packing in itertools.product((False, True), PACKINGS):
                tiled, predictor = bool(random.integers(2)), (None, 2)[random.integers(2)]
                parts = [values[:, :, k:k + 1] for k in range(count)] if planes else [values]
                cut = [p for part in parts for p in pieces(part, tiled)]
                if predictor and packing in (5, 8, 32946):
                    cut = [np.diff(p, axis=1, prepend=0) % (1 << bits) for p in cut]
                chunks = [PACKINGS[packing](bits_of(p, bits, big)) for p in cut]
                more = {259: packing, **({322: 16, 323: 16} if tiled else {278: 5}), **({284: 2} if planes else {}), **({317: predictor} if predictor else {})}
                # Pillow mixes up some kinds of planes, and does not know all kinds with reversed bits without a packing.
                # Then the same picture in the plainest way tells what is right.
                alike = tags | {266: 1, 278: HEIGHT}, [bits_of(values, bits, big)]
                if planes and extras and not any(extras):
                    alike = {k: v for k, v in alike[0].items() if k != 338} | {258: [bits] * COLORS[color], 277: COLORS[color]}, [bits_of(values[:, :, :COLORS[color]], bits, big)]
                yield f"color {color}, {bits} bits, extras {extras or untold}, form {form}, {packing=} {tiled=} {planes=} {predictor=} {big=} {reversed_bits=}", tags | more, big, reversed_bits, chunks, alike
            if bits != 8 or count == 2 or count > 4:
                continue
            for tiled, transform in itertools.product((False, True), (False, True)):
                # Noise would hide a wrong color behind the losses.
                smooth = np.stack([np.mgrid[0:HEIGHT, 0:WIDTH][k % 2] * (7 + k) + 20 * k for k in range(count)], -1)
                chunks = [jpeg(p, transform) for p in pieces(smooth, tiled)]
                more = {259: 7, 317: 2, **({322: 16, 323: 16} if tiled else {278: 5})}
                yield f"color {color}, JPEG, extras {extras or untold}, form {form}, {transform=} {tiled=} {big=} {reversed_bits=}", tags | more, big, False, chunks, None
    # What the tags mean that are not there.
    one = random.integers(0, 2, (HEIGHT, WIDTH, 1))
    yield "nothing but the size", {256: WIDTH, 257: HEIGHT}, False, False, [bits_of(one, 1, False)], None
    black = Image.fromarray(np.arange(WIDTH * HEIGHT).reshape(HEIGHT, WIDTH) % 7 < 3)
    for name, number in ("tiff_ccitt", 2), ("group3", 3), ("group4", 4):
        out = io.BytesIO()
        black.save(out, "TIFF", compression=name)
        with Image.open(io.BytesIO(out.getvalue())) as saved:
            (at,), (size,), color = saved.tag_v2[273], saved.tag_v2[279], saved.tag_v2[262]
        packed = out.getvalue()[at:at + size]
        for planes, big, reversed_bits, turned in itertools.product((False, True), repeat=4):
            tags = {256: WIDTH, 257: HEIGHT, 258: 1, 259: number, 262: 1 - color if turned else color, 277: 1, 278: HEIGHT}
            yield f"{name} {planes=} {big=} {reversed_bits=} {turned=}", tags | ({284: 2} if planes else {}) | ({266: 2} if reversed_bits else {}), big, reversed_bits, [packed], None


def expected(data):
    try:
        return to_rgb(_oriented_frame(open_image(data, IMAGE_INPUT_FORMATS))[0]).tobytes()
    except Exception:
        return None


def pixels(exe, data):
    ask = struct.pack("<QQ", len(data), 0) + data + struct.pack("<IIf", 1, 1, 0) + struct.pack("<IIf", 2, 1, 1)
    out = subprocess.run([exe, "--bloodling-pdf-reader", "", "", str(os.getpid())], input=ask, capture_output=True, timeout=60).stdout
    body, at = None, 0
    while at < len(out):
        status, size = struct.unpack_from("<IQ", out, at)
        if status:
            return None
        body, at = out[at + 28:at + 12 + size], at + 12 + size
    assert body is not None, "no answer"
    return body


def check(exe, file):
    name, tags, big, reversed_bits, chunks, alike = file
    if reversed_bits:
        chunks = [bytes(int(f"{b:08b}"[::-1], 2) for b in c) for c in chunks]
    data = tiff(big, tags, chunks)
    want, have = expected(data), pixels(exe, data)
    if have != want and alike:
        want = expected(tiff(big, *alike)) or want
    if have is None:
        return "neither reads" if want is None else "only Docling reads", name
    if want is None:
        return "ONLY WE READ", name
    if have == want:
        return "equal", name
    far = np.abs(np.frombuffer(have, np.uint8).astype(int) - np.frombuffer(want, np.uint8)).max()
    # Two JPEG decoders round in other ways.
    return ("equal" if "JPEG" in name and far <= 4 else "OTHER PIXELS"), f"{name}: {far}"


def quiet():
    # libtiff tells about each file that it does not like.
    os.dup2(os.open(os.devnull, os.O_WRONLY), 2)


def main():
    exe = str(Path(sys.argv[1]).resolve())
    with ProcessPoolExecutor(6, initializer=quiet) as pool:
        results = list(pool.map(partial(check, exe), files(), chunksize=100))
    count = Counter(what for what, _ in results)
    for what in "OTHER PIXELS", "ONLY WE READ", "only Docling reads":
        names = [n for w, n in results if w == what]
        for name in names if "--all" in sys.argv else names[:5]:
            print(f"{what}: {name}")
    print(dict(count))
    return count["OTHER PIXELS"] + count["ONLY WE READ"] > 0


if __name__ == "__main__":
    sys.exit(main())
