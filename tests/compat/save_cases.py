"""A pytest plugin that saves what upstream's unit tests convert, and what they get.

usage, in .upstream/:  CAPTURE_DIR=DIR PYTHONPATH=<this folder> pytest -p save_cases tests/test_backend_html.py

Every conversion with default options becomes DIR/<format>/<number>.<ext> and <number>.json. fuzz.py
--cases DIR runs bloodling over them.
"""
import json
import os
from io import BytesIO
from pathlib import Path

from docling.backend.epub_backend import EpubDocumentBackend
from docling.backend.html_backend import HTMLDocumentBackend
from docling.backend.md_backend import MarkdownDocumentBackend

OUT = Path(os.environ["CAPTURE_DIR"])
BACKENDS = {"html": HTMLDocumentBackend, "md": MarkdownDocumentBackend, "epub": EpubDocumentBackend}
seen = set()


def wrap(fmt, cls):
    init, convert = cls.__init__, cls.convert

    def new_init(self, in_doc, path_or_stream, *args, **kwargs):
        if isinstance(path_or_stream, BytesIO):
            self._captured = path_or_stream.getvalue()
        else:
            self._captured = Path(path_or_stream).read_bytes()
        init(self, in_doc, path_or_stream, *args, **kwargs)

    def new_convert(self, *args, **kwargs):
        default = type(self.options)()
        plain = type(self) is cls and self.options == default
        doc = convert(self, *args, **kwargs)
        data = getattr(self, "_captured", None)
        if plain and data is not None and data not in seen:
            seen.add(data)
            folder = OUT / fmt
            folder.mkdir(parents=True, exist_ok=True)
            n = len(list(folder.glob("*.json")))
            (folder / f"{n:04}.{fmt}").write_bytes(data)
            (folder / f"{n:04}.json").write_text(json.dumps(doc.export_to_dict()))
        return doc

    cls.__init__, cls.convert = new_init, new_convert


for name, backend in BACKENDS.items():
    wrap(name, backend)
