"""Generate tests/models/ocr.json: what the steps of RapidOCR around its models give for made-up input.

usage: python tools/gen_ocr.py
It needs docling 2.159.2 with rapidocr 3.10.1 and python-bidi, and no weights. OpenCV for ARM processors multiplies and
adds with one rounding, which can turn the choice between two rectangles of nearly the same size. None of the maps here
depends on that; other seeds have some that do.
"""
import itertools
import json
import math
import random
import re
import string

import cv2
import numpy as np
import portable_cv
from bidi.algorithm import get_display
from docling.models.stages.ocr.rapid_ocr_model import _resolve_rapidocr
from docling.utils.ocr_language import OcrLanguageResolver
from rapidocr.ch_ppocr_det.main import TextDetector
from rapidocr.ch_ppocr_det.utils import DBPostProcess, DetPreProcess
from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode
from rapidocr.utils.process_img import ResizeImgError, apply_vertical_padding, get_rotate_crop_image, resize_image_within_bounds

rnd = random.Random(7)


def pattern(width, height):
    y, x, c = np.mgrid[:height, :width, :3]
    return ((x * x * 3 + x * y * 7 + y * 11 + c * 85) % 256).astype(np.uint8)


def probabilities(case):
    """Rectangles and ellipses, the later ones over the earlier ones, repeated in a grid."""
    width, height = case["size"]
    y, x = np.mgrid[:height, :width].astype(np.float64)
    out = np.zeros((height, width), np.float32)
    across, down, dx, dy = case["grid"]
    for j in range(down):
        for i in range(across):
            for round_, cx, cy, a, b, cos, sin, p in case["areas"]:
                u, v = x - cx - i * dx, y - cy - j * dy
                u, v = u * cos + v * sin, v * cos - u * sin
                out[(u * u / (a * a) + v * v / (b * b) <= 1) if round_ else (abs(u) <= a) & (abs(v) <= b)] = p
    return out


def area(width, height, flat):
    angle = 0 if flat else rnd.uniform(-math.pi / 2, math.pi / 2)
    a, b = rnd.choice([(rnd.randint(8, 70), rnd.randint(1, 9)), (rnd.randint(1, 20), rnd.randint(1, 20))])
    return [
        int(rnd.random() < 0.3), rnd.randint(0, width), rnd.randint(0, height), a, b,
        round(math.cos(angle), 6), round(math.sin(angle), 6), rnd.choice([0.125, 0.375, 0.5, 0.625, 0.75, 0.875, 0.875]),
    ]


find = DBPostProcess(thresh=0.3, box_thresh=0.5, max_candidates=1000, unclip_ratio=1.6, use_dilation=True, score_mode="fast")


def boxes(case):
    width, height = case["picture"]
    found, _ = find(probabilities(case)[None, None], (height, width))
    found = TextDetector.sorted_boxes(found) if len(found) else []
    case["count"] = len(found)
    case["boxes"] = [np.asarray(b).astype(int).ravel().tolist() for b in found[:40]]
    return case


maps = [boxes(dict(size=[320, 320], picture=[640, 480], grid=[34, 33, 9, 9], areas=[[0, 5, 5, 2, 2, 1, 0, 0.875]]))]
for n in range(40):
    width, height = rnd.choice([160, 256, 320]), rnd.choice([96, 160, 224])
    areas = [area(width, height, n % 3 == 0) for _ in range(rnd.randint(2, 9))]
    maps.append(boxes(dict(size=[width, height], picture=[rnd.randint(150, 900), rnd.randint(90, 700)], grid=[1, 1, 0, 0], areas=areas)))

# Small areas, until some boxes are still too flat after they grew.
flat = []
measure = find.get_mini_boxes
find.get_mini_boxes = lambda points: flat.append(measure(points)[1]) or measure(points)
while len(maps) < 44:
    flat.clear()
    areas = [[0, 20 + 40 * i, 20, rnd.randint(2, 9), rnd.choice([1, 1.5, 2]), *area(1, 1, False)[5:7], 0.875] for i in range(6)]
    case = boxes(dict(size=[256, 40], picture=[1024, 160], grid=[1, 1, 0, 0], areas=areas))
    if any(3 <= grown < 5 <= 2 * inner for inner, grown in zip(flat, flat[1:])) and case["count"] < 6:
        maps.append(case)
find.get_mini_boxes = measure


def quad():
    cx, cy, a, b, angle = rnd.uniform(5, 55), rnd.uniform(5, 25), rnd.uniform(3, 25), rnd.uniform(3, 9), rnd.uniform(-0.8, 0.8)
    (ax, ay), (bx, by) = (a * math.cos(angle), a * math.sin(angle)), (-b * math.sin(angle), b * math.cos(angle))
    # Eighths, so that 32-bit floats are exact.
    return [round(v * 8) / 8 for v in (cx - ax - bx, cy - ay - by, cx + ax - bx, cy + ay - by, cx + ax + bx, cy + ay + by, cx - ax + bx, cy - ay + by)]


quads = []
while len(quads) < 30:
    corners = quad()
    box = np.array(corners, np.float32).reshape(4, 2)
    mean = DBPostProcess.box_score_fast((pattern(60, 30)[:, :, 0] / 256).astype(np.float32), box)
    quads.append(dict(corners=corners, mean=mean, grown=find.unclip(box).ravel().tolist()))

orders = []
for _ in range(8):
    places = [[rnd.randint(0, 9), rnd.randint(0, 60)] for _ in range(8)]
    orders.append(dict(places=places, sorted=TextDetector.sorted_boxes(np.array(places, np.float32)[:, None]).astype(int)[:, 0].tolist()))

cv2.warpPerspective = portable_cv.warp
crops = []
for corners in (
    [4, 3, 31, 3, 31, 12, 4, 12], [5, 8, 29, 2, 31, 10, 7, 16], [2, 1, 9, 3, 6, 25, 0, 23], [10, 5, 30, 11, 27, 20, 8, 15],
    [40, 0, 59, 0, 59, 9, 40, 9], [36, 20, 58, 12, 59, 29, 38, 29], [20, 2, 30, 2, 30, 14, 20, 14], [20, 2, 30, 2, 30, 17, 20, 17],
):
    crop = get_rotate_crop_image(pattern(60, 30), np.array(corners, np.float32).reshape(4, 2))
    crops.append(dict(corners=corners, size=[crop.shape[1], crop.shape[0]], values=crop.ravel().tolist()))

resizes = []
for width, height, to_width, to_height in ((7, 5, 12, 8), (20, 9, 8, 3), (12, 8, 6, 4), (9, 6, 9, 13), (5, 3, 17, 3), (6, 4, 6, 4)):
    out = portable_cv.resize(pattern(width, height), (to_width, to_height))
    resizes.append(dict(size=[width, height, to_width, to_height], values=out.ravel().tolist()))

sizes = []
for size in (
    (1786, 2526), (2000, 2000), (2001, 900), (600, 800), (735, 736), (400, 31), (400, 30), (400, 29), (1200, 150), (1199, 150), (1300, 150),
    (20, 25), (20, 500), (3000, 20), (5, 5), (2600, 40), (2550, 3300), (1, 1), (816, 1056), (300, 398),
):
    try:
        inner, *_ = resize_image_within_bounds(np.zeros((*size[::-1], 3), np.uint8), 30, 2000)
        padded, record = apply_vertical_padding(inner, {}, 8, 30)
        seen = DetPreProcess(736, "min").resize(padded)
    except ResizeImgError:
        seen = None
    sizes.append(dict(size=size, steps=[] if seen is None else [inner.shape[1], inner.shape[0], record["padding_1"]["top"], seen.shape[1], seen.shape[0]]))

letters = ["a", "b", "ä", "字", "."]
spell = CTCLabelDecode(character=letters)
lines = []
for _ in range(12):
    places = [rnd.choice([0, 0, 1, 1, 2, 3, 4, 5, 6]) for _ in range(rnd.choice([1, 6, 12, 30]))]
    scores = [rnd.randrange(2, 1024) / 1024 for _ in places]
    values = np.zeros((1, len(places), len(letters) + 2), np.float32)
    values[0, range(len(places)), places] = scores
    (text, score), = spell(values)[0]
    lines.append(dict(places=places, scores=scores, text=text, score=score))

signs = {"arabic": "ابتجدرسشعفقكلمنهويپچگء", "latin": "abcXYZé", "digits": "0123456789", "eastern": "٠١٢٣۴۵", "marks": "ًُّ", "other": "()[]{}<>«»‹›≤≥+-.,:/%$€#&*!?\"' "}
arabic = [["ab 12", get_display("ab 12")]]
while len(arabic) < 150:
    kinds = rnd.choices(list(signs), [8, 2, 3, 1, 1, 7], k=rnd.randint(2, 14))
    line = "".join(rnd.choice(signs[k]) for k in kinds)
    arabic.append([line, get_display(line)])

def script(tag):
    """The recognizer that Docling chooses, or nothing. The one of the newest version is the same for all its languages."""
    try:
        found = _resolve_rapidocr(tag, "onnxruntime")
    except Exception:
        return ""
    return "ch" if found.ppocr_version.value == "PP-OCRv6" else found.rapidocr_code


def is_registered(tag):
    return OcrLanguageResolver.canonicalize_bcp47(tag, raise_exception=False) is not None


def codes(length):
    return [code for code in map("".join, itertools.product(string.ascii_lowercase, repeat=length)) if is_registered(code)]


short, long = codes(2), codes(3)
# Thousands of codes have Latin letters, and a few of those are enough.
latin = [code for code in long if script(f"iso:{code}") == "latin"]
tags = short + [code for code in long if code not in set(latin)] + latin[::200]
tags += [f"{code}-{writing}" for code in short for writing in ("Latn", "Cyrl", "Arab", "Deva")]
tags += [f"{a}-{b}" for a in ("zh", "ja", "ko", "el", "ta", "te", "th", "kn", "ru") for b in ("Hans", "Hant", "Jpan", "Kore", "Grek", "Taml", "Telu", "Thai", "Knda")]
countries = [f"{code}-{country}" for code in short for country in map("".join, itertools.product(string.ascii_uppercase, repeat=2)) if is_registered(f"{code}-{country}")]
usual = {code: OcrLanguageResolver.canonicalize_bcp47(code).bcp47_script for code in short}
tags += [tag for tag in countries if OcrLanguageResolver.canonicalize_bcp47(tag).bcp47_script != usual[tag[:2]]] + ["de-AT", "zh-CN", "sr-RS", "zh-Hans-TW", "sr-Latn-RS"]
languages = {}
for tag in tags:
    languages.setdefault(script(f"iso:{tag}"), []).append(tag)

def registered_table(short, long):
    """Registered 2- and 3-letter codes as prefixes and ranges of the last letter."""
    groups = {}
    for code in short + long:
        groups.setdefault(code[:-1], []).append(code[-1])
    entries = []
    for prefix, letters in sorted(groups.items(), key=lambda kv: (len(kv[0]), kv[0])):
        runs, i = [], 0
        while i < len(letters):
            j = i
            while j + 1 < len(letters) and ord(letters[j + 1]) == ord(letters[j]) + 1:
                j += 1
            runs.append(f"{letters[i]}-{letters[j]}" if j - i >= 2 else "".join(letters[i:j + 1]))
            i = j + 1
        entries.append(f"{prefix}:{''.join(runs)}")
    return " ".join(entries)


parts = dict(maps=maps, quads=quads, orders=orders, crops=crops, resizes=resizes, sizes=sizes, lines=lines, arabic=arabic, languages=[[k, " ".join(v)] for k, v in languages.items()])
with open("tests/models/ocr.json", "w", encoding="utf-8") as out:
    out.write("{\n" + ",\n".join(
        f'"{name}": [\n' + ",\n".join(json.dumps(v, ensure_ascii=False, separators=(",", ":")) for v in values) + "\n]" for name, values in parts.items()
    ) + "\n}\n")

with open("src/models/languages.blood", encoding="utf-8") as f:
    src = f.read()
updated = re.sub(r'priv const REGISTERED: str = "[^"]*"', f'priv const REGISTERED: str = "{registered_table(short, long)}"', src, count=1)
assert updated != src or registered_table(short, long) in src
with open("src/models/languages.blood", "w", encoding="utf-8") as f:
    f.write(updated)
