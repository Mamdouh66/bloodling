"""Draw pages of the articles as scans, or score conversions of them against the publisher's text.

usage: python -I tests/compat/pdf/scan_pages.py [--held] [FOLDER...]

Without a folder it draws the 52 scans of a half. Otherwise it scores the outputs of run.py in these folders under
.local-pdf, such as docling, rapidocr and model.
"""
import argparse
import csv
import statistics
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metrics
import run
import source_score
import sources

DIR = run.LOCAL / "data" / "article-scans"
LIST = Path(__file__).with_name("scan_pages.tsv")


def pages(part):
    pairs = {src.stem: (src, xml) for _, src, xml in sources.pairs(part)}
    with LIST.open() as f:
        rows = [row for row in csv.DictReader(f, delimiter="\t") if row["id"] in pairs]
    if len(rows) != 20 or len({row["id"] for row in rows}) != 20:
        raise ValueError(f"expected 20 distinct {part} articles")
    for row in rows:
        src, xml = pairs[row["id"]]
        text = sources.article(xml)["text"]
        page, start, end, angle = (int(row[k]) for k in ("page", "start", "end", "angle"))
        if not (0 <= start < end <= len(text) and end - start > 850 and page > 0 and abs(angle) <= 1):
            raise ValueError(row)
        yield src, page, text[start:end], angle


def samples(part, render=False):
    for src, page, truth, angle in pages(part):
        for dpi in (200, 300):
            stem = f"{src.stem}-p{page}-{dpi}"
            clean = DIR / (stem + ".png")
            if render:
                DIR.mkdir(exist_ok=True, parents=True)
                subprocess.run(["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page),
                                "-gray", "-png", "-singlefile", src, DIR / stem], check=True, timeout=60)
                with Image.open(clean) as im:
                    im.convert("L").save(clean, dpi=(dpi, dpi))
            yield f"clean-{dpi}", clean, truth
            if angle:
                noisy = DIR / (stem + "-turned.png")
                if render:
                    with Image.open(clean) as im:
                        image = im.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor=255)
                    data = np.asarray(image).astype(np.int16)
                    rng = np.random.default_rng(712 + dpi + page)
                    data += rng.integers(-6, 7, size=data.shape, dtype=np.int16)
                    Image.fromarray(np.clip(data, 0, 255).astype(np.uint8)).save(noisy, dpi=(dpi, dpi))
                yield f"turned-{dpi}", noisy, truth


def compare(truth, result):
    if run.status(result) != "success":
        return dict(text=0, words=0, order=0)
    nodes = [n for n in metrics.body(result["document"]) if n["label"] not in ("caption", "footnote")]
    return source_score.compare_text(truth, nodes)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="*")
    parser.add_argument("--held", action="store_true")
    args = parser.parse_args()
    scans = list(samples("held" if args.held else "open", render=not args.folder))
    if len(scans) != 52:
        sys.exit(f"{len(scans)} scans instead of 52")
    for folder in args.folder:
        rows = [(kind, compare(truth, run.read(run.output(folder, src)))) for kind, src, truth in scans]
        for kind in ("clean-200", "clean-300", "turned-200", "turned-300", ""):
            group = [r for k, r in rows if k.startswith(kind)]
            print(folder, kind or "all", len(group), *(f"{k} {100 * statistics.mean(r[k] for r in group):.2f}" for k in group[0]))


if __name__ == "__main__":
    main()
