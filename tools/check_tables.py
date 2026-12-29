"""Compare the grids of our table model with the ones of Docling, for every table that Docling finds in some PDF files.

usage: python tools/check_tables.py MODELS_DIR WORK_DIR PDF...
Build first: blood build -o build/bloodling --release; blood build docling.tools.models.main -o build/models --release
MODELS_DIR comes from `bloodling models download -o MODELS_DIR`. The Python environment needs docling 2.159.2, which
gets its own models on the first run. Docling's pipeline runs without OCR and with its accurate table model; the same page
image, box and words then go to both variants of both programs.
"""
import copy
import json
import subprocess
import sys
from pathlib import Path

from docling.datamodel.accelerator_options import AcceleratorOptions
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
from docling.datamodel.settings import settings
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.models.stages.table_structure.table_structure_model import TableStructureModel
from docling_ibm_models.tableformer.data_management.tf_predictor import TFPredictor
from PIL import Image

models, work = sys.argv[1], Path(sys.argv[2])
cpu = AcceleratorOptions(num_threads=4, device="cpu")
options = PdfPipelineOptions(do_ocr=False, accelerator_options=cpu)
fast_options = options.table_structure_options.model_copy(update={"mode": TableFormerMode.FAST})
fast = TableStructureModel(True, settings.artifacts_path, fast_options, cpu).tf_predictor
upstream = TFPredictor.multi_table_predict
expected = {}


def grid(result):
    details = result["predict_details"]
    cells = [
        dict(
            row=c["start_row_offset_idx"], col=c["start_col_offset_idx"], row_span=c["row_span"], col_span=c["col_span"],
            column_header=c["column_header"], row_header=c["row_header"], row_section=c["row_section"],
            box=[c["bbox"][side] / 2 for side in "ltrb"],
        )
        for c in result["tf_responses"]
    ]
    return dict(rows=details["num_rows"], cols=details["num_cols"], cells=cells)


def record(self, page, boxes, do_matching=True, **rest):
    name = f"{pdf.stem}-{len(expected)}"
    Image.fromarray(page["image"]).save(work / f"{name}.png")
    question = dict(
        image=f"{name}.png", page=[page["width"] / 2, page["height"] / 2], box=[v / 2 for v in boxes[0]],
        cells=[dict(text=t["text"], box=[t["bbox"][side] / 2 for side in "ltrb"]) for t in page["tokens"]],
    )
    (work / f"{name}.json").write_text(json.dumps(question))
    other = upstream(fast, copy.deepcopy(page), copy.deepcopy(boxes))
    result = upstream(self, page, boxes, do_matching, **rest)
    expected[name] = {"table": grid(result[0]), "table-fast": grid(other[0])}
    return result


TFPredictor.multi_table_predict = record
converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
work.mkdir(parents=True, exist_ok=True)
for pdf in map(Path, sys.argv[3:]):
    converter.convert(pdf)

failed = 0
for kind in ("table", "table-fast"):
    out = work / kind
    out.mkdir(exist_ok=True)
    subprocess.run(["build/models", kind, "build/bloodling", models, out, *(work / f"{name}.json" for name in expected)], check=True)
    same, far = 0, 0.0
    for name, grids in expected.items():
        theirs, ours = grids[kind], json.loads((out / f"{name}.json").read_text())
        boxes = [[c.pop("box") for c in g["cells"]] for g in (theirs, ours)]
        if theirs != ours:
            print(f"{kind} {name}: {theirs['rows']}x{theirs['cols']} there, {ours['rows']}x{ours['cols']} here")
            continue
        same += 1
        far = max([far, *(abs(a - b) for x, y in zip(*boxes) for a, b in zip(x, y))])
    failed += len(expected) - same
    print(f"{kind}: {same} of {len(expected)} grids are the same, no side of a cell is more than {far:.4f} points away")
sys.exit(failed > 0)
