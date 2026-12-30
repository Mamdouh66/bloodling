"""Converts PDF files or scans to Markdown with a warm Docling, for bench/run.py.

usage: upstream_pdf.py default|rapidocr RUNS FILE...

`default` is Docling as it comes: on a Mac it uses the graphics processor and Apple's text recognition. `rapidocr` has the
text recognition that bloodling uses. Prints a line of JSON for each run, after one that loads the models.
With RUNS 0 there is only that first one.
"""
import json
import logging
import sys
import time
import warnings

from run import undisturbed

warnings.filterwarnings("ignore")
logging.disable(logging.CRITICAL)


def converter(engine):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption
    if engine == "default":
        return DocumentConverter()
    options = PdfPipelineOptions(ocr_options=RapidOcrOptions())
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options),
                                             InputFormat.IMAGE: ImageFormatOption(pipeline_options=options)})


def main():
    docling, runs = converter(sys.argv[1]), int(sys.argv[2])

    def once():
        begin, cpu, pages = time.perf_counter(), time.process_time(), 0
        for r in docling.convert_all(sys.argv[3:]):
            r.document.export_to_markdown()
            pages += len(r.pages)
        return {"wall": time.perf_counter() - begin, "cpu": time.process_time() - cpu, "pages": pages}

    first = once()
    for r in undisturbed(once, runs) if runs else [first]:
        print(json.dumps(r))


if __name__ == "__main__":
    main()
