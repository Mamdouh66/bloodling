"""Converts PDF files or scans to Markdown with a warm Docling, for bench/run.py.

usage: upstream_pdf.py default|pictures|rapidocr RUNS FILE...

`default` is Docling as it comes: on a Mac it uses the graphics processor and Apple's text recognition. `rapidocr` has the
text recognition that bloodling uses. `pictures` writes them into the Markdown with the settings of the `docling` command,
which does that by default. The first run loads the models. Prints a line of JSON for each of the RUNS after it.
"""
import json
import logging
import sys
import time
import warnings

from run import beside

warnings.filterwarnings("ignore")
logging.disable(logging.CRITICAL)


def converter(engine):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption
    if engine == "default":
        return DocumentConverter()
    if engine == "pictures":
        options = PdfPipelineOptions(generate_page_images=True, generate_picture_images=True, images_scale=2)
    else:
        options = PdfPipelineOptions(ocr_options=RapidOcrOptions())
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options),
                                             InputFormat.IMAGE: ImageFormatOption(pipeline_options=options)})


def main():
    from docling_core.types.doc import ImageRefMode
    docling, runs = converter(sys.argv[1]), int(sys.argv[2])
    mode = ImageRefMode.EMBEDDED if sys.argv[1] == "pictures" else ImageRefMode.PLACEHOLDER

    def once():
        begin, cpu, pages = time.perf_counter(), time.process_time(), 0
        for r in docling.convert_all(sys.argv[3:]):
            r.document.export_to_markdown(image_mode=mode)
            pages += len(r.pages)
        return {"wall": time.perf_counter() - begin, "cpu": time.process_time() - cpu, "pages": pages}

    once()
    for _ in range(runs):
        print(json.dumps(beside(once)))


if __name__ == "__main__":
    main()
