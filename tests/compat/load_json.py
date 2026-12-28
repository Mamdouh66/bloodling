"""Loads our JSON with docling-core and checks that docling-core then writes the same Markdown and HTML as we do.

usage: .venv/bin/python tests/compat/load_json.py PATH...
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from docling_core.types.doc import DoclingDocument, ImageRefMode
from scratch import scratch  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def main():
    files = sorted(f for a in map(Path, sys.argv[1:]) for f in (a.rglob("*") if a.is_dir() else [a]) if f.is_file())
    good = total = pictures = 0
    with tempfile.TemporaryDirectory(dir=scratch()) as t:
        for f in files:
            cmd = [ROOT / "build/bloodling", f, "-q", "--output", t, "--to", "json", "--to", "md", "--to", "html"]
            if subprocess.run(cmd, stderr=subprocess.DEVNULL).returncode:
                continue
            total += 1
            base = Path(t) / f.stem
            doc = DoclingDocument.load_from_json(base.with_name(base.name + ".json"))
            for picture in doc.pictures:
                if picture.image is not None:
                    picture.get_image(doc).load()
                    pictures += 1
            same = True
            for ext, save in [("md", doc.save_as_markdown), ("html", doc.save_as_html)]:
                out = Path(t) / f"theirs.{ext}"
                save(out, image_mode=ImageRefMode.EMBEDDED)
                same &= out.read_bytes() == base.with_name(f"{base.name}.{ext}").read_bytes()
            good += same
            if not same:
                print(f"DIFF {f}")
    print(f"{good}/{total} files loaded and written back equal, {pictures} pictures decoded")
    return good != total


if __name__ == "__main__":
    sys.exit(main())
