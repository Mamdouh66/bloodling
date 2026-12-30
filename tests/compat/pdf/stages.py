"""Record one file per process. Call with SOURCE OUTPUT [PAGE] or use run.py docling."""
import argparse
import json
import os
from pathlib import Path

# Disable usage reporting before Docling imports ONNX Runtime or Hugging Face.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
# The names that macOS has for the languages of fresh.py.
VISION = {"zh": "zh-Hans", "fr": "fr-FR", "de": "de-DE", "pt": "pt-BR", "es": "es-ES", "ru": "ru-RU"}
SETTINGS = ["default", "rapidocr", "no-ocr", *VISION]


def dump(x):
    return x.model_dump(mode="json", exclude_none=True)


def observe(pipeline):
    """Copy each result before another stage can mutate it in place."""
    pages, order = {}, []

    def tap(model, key, extract):
        def wrapped(result, batch):
            for page in model(result, batch):
                pages.setdefault(page.page_no, {})[key] = extract(page)
                yield page
        return wrapped

    def layout(page):
        return [dump(c) for c in page.predictions.layout.clusters]

    def tables(page):
        return [t.model_dump(mode="json", exclude={"cluster"}, exclude_none=True)
                for t in page.predictions.tablestructure.table_map.values()]

    pipeline.preprocessing_model = tap(pipeline.preprocessing_model, "cells", lambda p: list(map(dump, p.cells)))
    pipeline.layout_model = tap(pipeline.layout_model, "raw", layout)
    pipeline.layout_postprocessing_model = tap(pipeline.layout_postprocessing_model, "clusters", layout)
    pipeline.table_model = tap(pipeline.table_model, "tables", tables)

    engine = getattr(pipeline.ocr_model, "_engine", pipeline.ocr_model)
    merge = engine.post_process_cells

    def capture(ocr_cells, page, *args, **kwargs):
        pages[page.page_no].setdefault("ocr", []).extend(map(dump, ocr_cells))
        return merge(ocr_cells, page, *args, **kwargs)

    engine.post_process_cells = capture
    ro = pipeline.reading_order_model.ro_model
    captions = ro.predict_to_captions

    def ordered(sorted_elements):
        order.extend(e.ref.cref for e in sorted_elements)
        return captions(sorted_elements=sorted_elements)

    ro.predict_to_captions = ordered
    return pages, order, type(engine).__name__


def convert(source, page=None, trace=True, settings="default"):
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, ImageFormatOption, InputFormat, PdfFormatOption

    options = PdfPipelineOptions()
    options.accelerator_options.num_threads = 2
    if settings == "rapidocr":
        from docling.datamodel.pipeline_options import RapidOcrOptions
        options.ocr_options = RapidOcrOptions()
    elif settings in VISION:
        from docling.datamodel.pipeline_options import OcrMacOptions
        options.ocr_options = OcrMacOptions(lang=[VISION[settings]])
    elif settings == "no-ocr":
        options.do_ocr = False
        trace = False
    fmt, cls = (InputFormat.PDF, PdfFormatOption) if source.suffix.lower() == ".pdf" else (
        InputFormat.IMAGE, ImageFormatOption)
    converter = DocumentConverter(allowed_formats=[fmt], format_options={fmt: cls(pipeline_options=options)})
    if trace:
        pages, order, engine = observe(converter._get_pipeline(fmt))
    kwargs = {"page_range": (page, page)} if page else {}
    result = converter.convert(source, raises_on_error=False, **kwargs)
    out = {"source": source.name, "status": result.status.value, "page_count": result.input.page_count}
    if settings != "no-ocr":
        ocr = converter._get_pipeline(fmt).ocr_model
        out["ocr_engine"] = type(getattr(ocr, "_engine", ocr)).__name__
    if settings != "default":
        out["settings"] = settings
    if result.status.value == "success":
        if not result.pages:
            raise ValueError("no pages")
        out.update(document=result.document.export_to_dict(), markdown=result.document.export_to_markdown())
        if trace:
            for p in result.pages:
                row = pages[p.page_no]
                row.setdefault("ocr", [])
                row["size"] = dump(p.size)
                row["renderer"] = "docling-parse" if fmt == InputFormat.PDF else "Pillow"
                if not {"cells", "raw", "clusters", "tables"} <= row.keys():
                    raise ValueError(f"missing stage on page {p.page_no}")
            out.update(ocr_engine=engine, pages=pages, reading_order=order)
    else:
        out["errors"] = [e.error_message for e in result.errors]
    return out


def write(path, data):
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    root = Path(__file__).resolve().parents[3]
    for root in (root, Path.cwd(), Path.home()):
        text = text.replace(str(root) + "/", "")
    text = text.replace(".local-pdf/data/download/", "")
    for kind in ("pdf", "ocr", "tiff"):
        text = text.replace(f".local-pdf/data/upstream/tests/data/{kind}/sources/", "")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("page", nargs="?", type=int)
    parser.add_argument("--final-only", action="store_true")
    parser.add_argument("--settings", choices=SETTINGS, default="default")
    args = parser.parse_args()
    out = convert(args.source, args.page, not args.final_only, args.settings)
    write(args.output, out)
    if out["status"] != "success":
        raise SystemExit(out["status"])
