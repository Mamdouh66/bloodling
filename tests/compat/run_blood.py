"""Run bloodling over upstream's test inputs, with the options upstream's tests use.

usage: run_blood.py OUT_DIR [format ...]     then: compare.py OUT_DIR [format ...]
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jobs import MAIN, ROOT, jobs  # noqa: E402

out = Path(sys.argv[1]).resolve()
exe = ROOT / "build" / "groundtruth"
subprocess.run(["blood", "build", "docling.tools.groundtruth.main", "-o", str(exe)], cwd=ROOT, check=True,
               stdout=subprocess.DEVNULL)
# Upstream renders PDF figures with the PDFium library shipped by
# pypdfium2. Use that same library in a separate Blood process when present.
if (not sys.argv[2:] or "latex" in sys.argv[2:]) and "DOCLING_PDF_RENDERER" not in os.environ:
    lib = os.environ.get("DOCLING_PDFIUM")
    if not lib:
        name = "libpdfium.dylib" if sys.platform == "darwin" else "libpdfium.so"
        for prefix in (Path(sys.prefix), MAIN / ".venv"):
            lib = next(prefix.glob(f"lib/python*/site-packages/pypdfium2_raw/{name}"), None)
            if lib:
                break
    if lib:
        helper = ROOT / "build" / "docling-pdfium"
        subprocess.run(["blood", "build", "-o", str(helper)], cwd=ROOT / "tools/pdfium",
                       check=True, stdout=subprocess.DEVNULL)
        os.environ["DOCLING_PDFIUM"] = str(lib)
        os.environ["DOCLING_PDF_RENDERER"] = str(helper)

args = []
for fmt, src, base, _ in jobs(sys.argv[2:] or None):
    (out / fmt).mkdir(parents=True, exist_ok=True)
    for old in (out / fmt).glob(f"{base}.*"):
        old.unlink()
    args += [fmt, str(src), base]
sys.exit(subprocess.run([str(exe), str(out), *args]).returncode)
