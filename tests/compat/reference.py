"""Run upstream Docling over its own test inputs and save what it writes to .local-ref/.

usage: .venv/bin/python tests/compat/reference.py [format ...]
"""
import json
import re
import sys
import time
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from jobs import REF, all_layers, jobs  # noqa: E402

from docling.backend.md_backend import MarkdownDocumentBackend  # noqa: E402
from docling.backend.asciidoc_backend import AsciiDocBackend  # noqa: E402
from docling.backend.html_backend import HTMLDocumentBackend  # noqa: E402
from docling.backend.xml.uspto_backend import PatentUsptoDocumentBackend  # noqa: E402
from docling.datamodel.backend_options import EbcdicBackendOptions, HTMLBackendOptions  # noqa: E402
from docling.datamodel.base_models import InputFormat  # noqa: E402
from docling.datamodel.document import InputDocument  # noqa: E402
from docling.document_converter import DocumentConverter, EbcdicFormatOption  # noqa: E402
from docling_core.transforms.serializer.markdown import MarkdownParams  # noqa: E402
from docling_core.transforms.serializer.markdown_excel import MsExcelMarkdownDocSerializer  # noqa: E402
from docling_core.types.doc import ContentLayer, ImageRefMode  # noqa: E402
from docling_core.types.doc.document import DEFAULT_CONTENT_LAYERS  # noqa: E402

FORMATS = {
    "docx": InputFormat.DOCX, "pptx": InputFormat.PPTX, "xlsx": InputFormat.XLSX, "html": InputFormat.HTML,
    "md": InputFormat.MD, "csv": InputFormat.CSV, "asciidoc": InputFormat.ASCIIDOC, "webvtt": InputFormat.VTT,
    "epub": InputFormat.EPUB, "jats": InputFormat.XML_JATS, "uspto": InputFormat.XML_USPTO, "odf": None,
    "latex": InputFormat.LATEX, "email": InputFormat.EMAIL, "calendar": InputFormat.CALENDAR,
    "json": InputFormat.JSON_DOCLING, "boxnote": InputFormat.BOXNOTE, "ebcdic": InputFormat.EBCDIC,
    "mhtml": InputFormat.MHTML,
}
DIRECT = {"md": MarkdownDocumentBackend, "asciidoc": AsciiDocBackend, "uspto": PatentUsptoDocumentBackend}


def convert(fmt, src, conv, base):
    if base == "example_01_images.html":  # as upstream's test does, with the picture next to the page
        o = HTMLBackendOptions(enable_local_fetch=True, fetch_images=True, source_uri=src)
        d = InputDocument(path_or_stream=src, format=InputFormat.HTML, backend=HTMLDocumentBackend, backend_options=o)
        return HTMLDocumentBackend(in_doc=d, path_or_stream=src, options=o).convert()
    if fmt == "ebcdic":
        c = DocumentConverter(format_options={
            InputFormat.EBCDIC: EbcdicFormatOption(
                backend_options=EbcdicBackendOptions(layout_file=src.with_suffix(".layout.json"))
            )
        })
        return c.convert(src).document
    if fmt in DIRECT:
        d = InputDocument(path_or_stream=src, format=FORMATS[fmt], backend=DIRECT[fmt])
        return DIRECT[fmt](in_doc=d, path_or_stream=src).convert()
    return conv.convert(src).document


def main():
    want = sys.argv[1:] or None
    conv = DocumentConverter()
    for fmt, src, base, gts in jobs(want):
        out = REF / fmt
        out.mkdir(parents=True, exist_ok=True)
        t = time.perf_counter()
        try:
            doc = convert(fmt, src, conv, base)
        except Exception as e:  # noqa: BLE001
            print(f"FAIL {fmt} {base}: {type(e).__name__}: {e}")
            continue
        dt = time.perf_counter() - t
        layers = set(ContentLayer) if all_layers(base) else DEFAULT_CONTENT_LAYERS
        if fmt == "xlsx":
            md = MsExcelMarkdownDocSerializer(doc=doc, params=MarkdownParams(compact_tables=True, layers=layers)).serialize().text
        else:
            md = doc.export_to_markdown(
                compact_tables=True,
                included_content_layers=layers,
                escape_html=(fmt not in ("calendar", "ebcdic")),
            )
        if fmt == "uspto":
            itxt = doc._export_to_indented_text()
        else:
            itxt = doc._export_to_indented_text(max_text_len=70, explicit_tables=False)
        if fmt == "jats":
            itxt = re.sub(r"(?m)^( *item-\d+ at level \d+: footnote:) $", r"\1", itxt)
        html = doc.export_to_html(image_mode=ImageRefMode.EMBEDDED if fmt == "odf" else ImageRefMode.PLACEHOLDER)
        (out / f"{base}.md").write_text(md, encoding="utf-8", newline="")
        (out / f"{base}.itxt").write_text(itxt, encoding="utf-8", newline="")
        (out / f"{base}.html").write_text(html, encoding="utf-8", newline="")
        (out / f"{base}.txt").write_text(doc.export_to_text(), encoding="utf-8", newline="")
        with open(out / f"{base}.json", "w", encoding="utf-8") as f:
            json.dump(doc.export_to_dict(coord_precision=2, confid_precision=3), f, ensure_ascii=False, indent=2)
        print(f"ok {fmt} {base} {dt * 1000:.1f} ms")


main()
