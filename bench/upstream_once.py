"""Converts one file to Markdown the shortest way Docling allows: the cold start and memory of a fresh process.

usage: upstream_once.py INPUT OUTPUT.md
"""
import sys
from pathlib import Path

from docling.document_converter import DocumentConverter

DocumentConverter().convert(Path(sys.argv[1])).document.save_as_markdown(sys.argv[2])
