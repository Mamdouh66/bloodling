"""Times repeated conversions with Docling inside one process, or in a pool of warm processes.

usage: upstream.py TARGET WORKERS WARMUP RUNS PASSES (FORMAT PATH)...
Same arguments and output as src/tools/bench.blood: nanoseconds for each run.
"""
import json
import logging
import multiprocessing
import os
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
logging.disable(logging.CRITICAL)
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(name, "1")

CONVERTER = None


def start():
    """Load Docling once. Every conversion after this reuses the same warm converter."""
    global CONVERTER
    from docling.document_converter import DocumentConverter
    CONVERTER = DocumentConverter()


def once(job):
    """Convert one file and return the size of the output."""
    target, path = job
    doc = CONVERTER.convert(Path(path)).document  # a str would be read as a stream, unlike in the command
    if target == "json":
        # What save_as_json does, without the file.
        return len(json.dumps(doc.export_to_dict(), indent=2))
    return len(doc.export_to_markdown())


def main():
    target, workers, warmup, runs, passes = sys.argv[1], *map(int, sys.argv[2:6])
    jobs = [(target, p) for p in sys.argv[7::2]]
    if workers == 1:
        start()
        mapper = lambda js: map(once, js)  # noqa: E731
    else:
        pool = multiprocessing.get_context("spawn").Pool(workers, initializer=start)
        mapper = lambda js: pool.imap_unordered(once, js, chunksize=1)  # noqa: E731
    for run in range(warmup + runs):
        begin = time.perf_counter_ns()
        total = sum(mapper(jobs * passes))
        took = time.perf_counter_ns() - begin
        assert total > 0
        if run >= warmup:
            print(took, flush=True)


if __name__ == "__main__":
    main()
