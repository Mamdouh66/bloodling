"""Converts a folder with Docling on all cores: every file to Markdown, as the docling command writes it.

usage: upstream_folder.py FOLDER OUTPUT WORKERS

The docling command converts one file after the other. This is the same work in a pool of processes, which is the
fastest way to use all cores with Docling. A file that fails is counted and does not stop the others.
"""
import logging
import multiprocessing
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
logging.disable(logging.CRITICAL)
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(name, "1")

CONVERTER = OUT = None


def start(out):
    global CONVERTER, OUT
    from docling.document_converter import DocumentConverter
    CONVERTER, OUT = DocumentConverter(), Path(out)


def once(path):
    from docling_core.types.doc import ImageRefMode
    try:
        doc = CONVERTER.convert(path).document
        doc.save_as_markdown(OUT / f"{path.name}.md", image_mode=ImageRefMode.EMBEDDED)
        return 1
    except Exception:  # noqa: BLE001
        return 0


def main():
    folder, out, workers = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    # Large files first, like bloodling does.
    files.sort(key=lambda p: -p.stat().st_size)
    with multiprocessing.get_context("spawn").Pool(workers, initializer=start, initargs=(out,)) as pool:
        done = sum(pool.imap_unordered(once, files, chunksize=1))
        pool.close()
        pool.join()
    print(f"converted {done} of {len(files)} files", file=sys.stderr)
    sys.exit(0 if done == len(files) else 1)


if __name__ == "__main__":
    main()
