"""Compare the lines of text that we read in pictures of pages with the ones of Docling's RapidOCR or ocrmac.

usage: python tools/check_ocr.py MODELS_DIR WORK_DIR LANGUAGE FILE...
Build first: blood build -o build/bloodling --release; blood build docling.tools.models.main -o build/models --release
MODELS_DIR comes from `bloodling models download -o MODELS_DIR`, LANGUAGE is a name like ch or arabic, or ocrmac for the
text recognition of macOS in English, and each FILE is a picture or a PDF file, of which the first two pages count. The Python
environment needs docling 2.159.2 with ocrmac and rapidocr 3.10.1, which gets its own models on the first run, and
python-bidi for Arabic.

Python runs with OpenCV's portable code. It also puts lines of the same shape in the order of the page: numpy's quick sort
takes another order on each kind of processor, and which lines go through the model together changes their scores.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import portable_cv
from docling.backend.docling_parse_backend import ThreadedDoclingParseDocumentBackend
from docling.backend.image_backend import ImageDocumentBackend
from docling.datamodel.accelerator_options import AcceleratorOptions
from docling.datamodel.base_models import InputFormat
from docling.datamodel.document import InputDocument
from docling.datamodel.pipeline_options import RapidOcrOptions
from docling.models.stages.ocr.rapid_ocr_model import RapidOcrModel
from ocrmac import ocrmac

models, work, language = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
vision = language == "ocrmac"
cpu = AcceleratorOptions(num_threads=4, device="cpu")
reader = RapidOcrModel(enabled=True, artifacts_path=None, options=RapidOcrOptions(lang=[] if vision else [language]), accelerator_options=cpu).reader
cv2.resize = lambda image, size, interpolation=None: portable_cv.resize(image, size)
cv2.warpPerspective = portable_cv.warp
argsort = np.argsort
np.argsort = lambda values, *rest, **how: argsort(values, *rest, **{"kind": "stable", **how})


def pages(path):
    pdf = path.suffix.lower() == ".pdf"
    kind, backend = (InputFormat.PDF, ThreadedDoclingParseDocumentBackend) if pdf else (InputFormat.IMAGE, ImageDocumentBackend)
    document = InputDocument(path_or_stream=path, format=kind, backend=backend)._backend
    for n, page in enumerate(document.iter_pages() if pdf else map(document.load_page, range(document.page_count()))):
        if n < 2:
            yield page.get_page_image(scale=3).convert("RGB")


def box(corners):
    (l, t), (r, b) = corners[0], corners[2]
    return [min(l, r) / 3, min(t, b) / 3, max(l, r) / 3, max(t, b) / 3]


def lines(image):
    if vision:
        found = ocrmac.OCR(image, recognition_level="accurate", framework="vision", language_preference=["en-US"]).recognize()
        width, height = image.width / 3, image.height / 3
        return [(text, score, [x * width, (1 - y - h) * height, (x + w) * width, (1 - y) * height]) for text, score, (x, y, w, h) in found]
    found = reader(np.asarray(image), use_det=None, use_cls=None, use_rec=None)
    if found is None or found.boxes is None:
        return []
    return [(text, score, box(corners)) for text, score, corners in zip(found.txts, found.scores, found.boxes.tolist())]


out = work / "ours"
out.mkdir(parents=True, exist_ok=True)
expected = {}
for path in map(Path, sys.argv[4:]):
    for n, image in enumerate(pages(path)):
        name = f"{path.stem}-{n + 1}"
        image.save(work / f"{name}.png", compress_level=1)
        expected[name] = lines(image)

subprocess.run(["build/models", "vision:en" if vision else f"read:{language}", "build/bloodling", models, out, *(work / f"{name}.png" for name in expected)], check=True)
same, total, far, unsure = 0, 0, 0.0, 0.0
for name, theirs in expected.items():
    ours = [(line["text"], line["score"], line["box"]) for line in json.loads((out / f"{name}.json").read_text())]
    total += len(theirs)
    if len(ours) != len(theirs):
        print(f"{name}: {len(theirs)} lines there, {len(ours)} here")
        continue
    for a, b in zip(theirs, ours):
        far = max([far, *(abs(p - q) for p, q in zip(a[2], b[2]))])
        unsure = max(unsure, abs(a[1] - b[1]))
        same += a[0] == b[0]
        if a[0] != b[0]:
            print(f"{name}: {a[0]!r} there, {b[0]!r} here")
print(f"{len(expected)} pages, {same} of {total} lines have the same text, no side is more than {far:.4f} points away, no score more than {unsure:.5f}")
sys.exit(same != total)
