# PDF and image reference

Use Python 3.12 on macOS arm64. The lock file includes the dependencies of
`docling-slim[convert-core,format-pdf,models-local,feat-ocr-mac,feat-ocr-rapidocr-onnx]==2.159.2`.
RapidFuzz measures edit distances. Keep the Python environment, downloads,
model caches and full outputs under the ignored `.local-pdf/`.

The inputs come from `docling-project/docling` at
`168a5cba42d953604ff1c2fd7c6fe6e848e0efcb` (MIT, copyright The Docling Contributors).
Check out `tests/data/{pdf,ocr,tiff}` at that revision under
`.local-pdf/data/upstream/`. Run one conversion per process.

```sh
python -I tests/compat/pdf/stages.py \
  .local-pdf/data/upstream/tests/data/pdf/sources/acroform_sample.pdf \
  .local-pdf/result.json 1
```

The optional page number is one-based. The small examples in `stages/` use
page 1 alone, so cross-page merges can differ from a full conversion. Each
result contains the final DoclingDocument, Markdown and these intermediate values.

* `cells` are text lines after preprocessing, before OCR.
* `raw` contains the layout model's predictions before layout postprocessing.
* `ocr` contains recognized lines before merging with PDF cells.
* `clusters` contains cleaned regions with assigned cells and child regions.
* `tables` contains TableFormer grids, spans, text and OTSL sequences.
* `reading_order` lists leaf references `#/page/cluster` before attaching
  captions and footnotes and merging paragraphs. Final order is in the document tree.

## Default pipeline

Both input types use StandardPdfPipeline. PDFs use the threaded docling-parse
backend for text and rendering at 1 pixel per point. PDFium is installed.
Images use ImageDocumentBackend with Pillow. Each page records its renderer
in `renderer`. The device setting is auto. We limit thread
counts to two and keep the default OCR, layout and table batch sizes of four.

* Layout uses Heron (RT-DETR, ResNet-50) through Transformers. The default
  `docling-project/docling-layout-heron` revision `main` resolved to
  `8f39ad3c0b4c58e9c2d2c84a38465abf757272d8`. Cleanup assigns cells,
  drops empty clusters and creates orphan clusters.
* Auto OCR chose ocrmac (Vision, accurate, automatic language, scale 3).
  Default mode selects layout regions using the PDF text layer. Full-page
  OCR and replacement of broken text layers are off. RapidOCR with ONNX
  Runtime is installed. OCR engine choice and Vision results can vary by OS.
* TableFormer v1 uses accurate mode with cell matching and falls back to CPU
  on MPS. `docling-project/docling-models` tag `v2.3.0` resolved to
  `fc0f2d45e2218ea24bce5045f58a389aed16dc23`.
* Reading order uses separators. Heading hierarchy, script positions, form
  extraction, picture classification and description, chart, code and
  formula enrichment, and exported page and picture images are off.

After downloading the models, set `HF_HUB_OFFLINE=1` to reuse the same snapshots.

Run `python -I tests/compat/pdf/upstream.py fetch` for the sparse checkout,
then use `record` to write the full set to `.local-pdf/stages/` or `repeat`
to compare fresh first-page runs with the committed examples. The latter
returns nonzero on any difference, including floating-point scores.

## Frozen comparison set

[files.tsv](files.tsv) fixes 156 PDFs and 26 images (143,179,503 bytes)
before the first comparison with Bloodling. Each file has a distinct SHA-256.
Sort by kind, then SHA-256 in ascending order. The first row of data is open,
the second held, alternating through the whole list. Each half has 78 PDFs
and 13 images. Use only open during development. The split holds back file
results. Neither the URLs nor the split are secret.

The sample mixes publications with examples and regression fixtures. It is
not a random sample of documents. Different files from the same source can
share text or templates across the split. A kind is the reason for including
the file, and many files exercise more than one feature.

| Kind | Open | Held | License and file count |
|---|---:|---:|---|
| Asian scripts | 5 | 4 | CC BY 4.0 (6), LGPL 3.0 only (3) |
| Damaged | 1 | 2 | Apache 2.0 (3) |
| Diagram images | 2 | 2 | CC BY 4.0 (4) |
| Encrypted | 2 | 1 | Apache 2.0 (3) |
| Forms | 4 | 4 | Apache 2.0 (2), CC BY-SA 4.0 (2), US government (4) |
| Graphics | 1 | 2 | MIT (3) |
| Images including scans | 11 | 11 | Apache 2.0 (20), CC BY-SA 3.0 (1), CC BY-SA 4.0 (1) |
| Invoices | 5 | 5 | Apache 2.0 (10) |
| Large pages | 1 | 1 | CC BY-SA 3.0 (1), CC BY-SA 4.0 (1) |
| Long reports | 1 | 1 | US government (2) |
| Multiple columns | 13 | 13 | CC BY 4.0 (24), MIT (2) |
| Lists and navigation | 3 | 2 | MIT (5) |
| Papers | 21 | 21 | CC BY 4.0 (42) |
| Raster PDFs | 2 | 2 | CC BY-SA 3.0 (4) |
| Reference sheets | 10 | 10 | CC BY 4.0 (20) |
| Reports | 1 | 1 | US government (2) |
| Right-to-left text | 2 | 2 | CC BY 4.0 (1), LGPL 3.0 only (3) |
| Slides | 2 | 2 | CC BY 4.0 (4) |
| Tables | 4 | 5 | LGPL 3.0 only (8), MIT (1) |
| **All** | **91** | **91** | |

The papers use [JOSS's license](https://joss.theoj.org/about) and the
[ACL policy](https://aclanthology.org/faq/) for ACL conference papers since 2016.
The reference sheets and translations use [Posit's license](https://github.com/rstudio/cheatsheets/blob/1e5e2bd9b63d49237f9191684c4cfabaeb130783/LICENSE).
The slides use [the author's terms](https://github.com/adrianco/slides/tree/a6aa82e24b4630c5928d71c579877af8847d3ae6).
For OCRmyPDF use the [file-level annotations](https://github.com/ocrmypdf/OCRmyPDF/blob/370c61eb5d485cc692a8fb8fe067eb1d9c024926/REUSE.toml).
Where several licenses apply, the list selects one available option.

For the remaining repository examples the license is the project's stated
license at the listed commit. The list does not independently establish the
rights to each embedded asset. `LicenseRef-USGov-PD` identifies US federal
works in the US public domain. [GovInfo's notice](https://www.govinfo.gov/about/policies)
explains the exception for third-party material. No source files are redistributed.

Use `python -I tests/compat/pdf/corpus.py` to fetch and verify the open set.
The script checks the frozen list, the split, each file's digest and the file
counts. It makes one request at a time. Existing files with a different digest
are errors. The optional `--set held` is for the final evaluation only.

## Reference checks

The full upstream run produced 31 documents covering 120 pages. We recorded
114 pages rendered by docling-parse and six decoded by Pillow. The stage
outputs included 7,438 native text cells, 3,397 OCR lines before merging,
2,732 raw layout predictions, 1,507 cleaned clusters and 32 tables.
Docling clamped two out-of-bounds coordinates on pages 3 and 4 of
`nemotron_multipage.pdf`. Twenty-two inputs have corresponding upstream
JSON fixtures when using the ocrmac PDF-aware layout variant for OCR tests.

A second conversion of each of the ten first-page examples in a fresh
process gave equal parsed JSON, including every intermediate stage and
the Markdown string. That measures repeatability on those pages with
these weights and this OCR engine. It gives no estimate for other inputs.

## Compare a conversion

See [the source comparison](sources.md) to measure both programs against
the published text, independent of their agreement with each other.

Use Python 3.12 with the dependencies in [requirements.txt](requirements.txt).
Set `DOCLING_EXE` to the converter and `BLOODLING_PDFIUM` to the absolute path
of the PDFium library. These steps run separately.

```sh
python -I tests/compat/pdf/test_scores.py
python -I tests/compat/pdf/run.py fetch --set open
python -I tests/compat/pdf/run.py docling --set open
python -I tests/compat/pdf/run.py ours --set open
python -I tests/compat/pdf/run.py score --set open
```

Use `--set open-pdf` for the 78 open PDFs, `--set pdf` for the 20 upstream PDFs and `--set upstream` for all 31
upstream inputs. The upstream reference reuses full stage records.
`--reference truth` scores the 18 available PDF fixtures or all 22 upstream
fixtures including OCR. Files with no published fixture are listed separately.
A missing expected fixture fails the comparison.

For noise, run `docling --repeat` then `score --candidate repeat` with the
same set. For a control use `score --candidate docling`. Use `--resume`
only with the same binary and settings. To separate model runs from simple
runs, use `--mode model` on both ours and score and supply the converter's
model arguments individually as `--flag=VALUE` on ours. The scorer reads
JSON from disk and never invokes either program.

The per-file results, including failures, are in
`.local-pdf/SET-REFERENCE-CANDIDATE.json`. Each summary includes a denominator
per metric. Scores range from zero to one. Means give each file equal weight.
Where neither side has the feature, its score is null. A refusal or missing
result instead contributes zero in **every** column, with the outcome shown
separately. There is no character error rate for a missing document. The
comparison exits nonzero on a difference, missing result or no comparable
inputs. Equal means equal on the measured features. The checks do not compare
all JSON fields, page pixels or Markdown bytes.

* **Text** uses body text outside pictures and tables. Collapse whitespace
  and join items with spaces in the document's texts array order, grouped
  by first provenance page. CER is the sum of page Levenshtein distances
  over the number of reference characters. With zero reference characters,
  CER is undefined. Insertions still give a zero text score and count in
  corpus CER (total edits over total reference characters across paired
  outputs). Mean CER caps each defined file rate at 100% before averaging.
  The text score is one minus CER, floored at zero. The report also gives
  uncapped CER and exact equality after whitespace normalization.
* **All text** follows the body tree across pages, inserting table cells
  once each in row-major order. Include attached captions before each
  table or picture and footnotes after it. Collapse whitespace and measure
  whole-document CER and its floored text score. This score can stay at
  100% when table values become paragraphs in the same order. The strict
  text, order and table scores still penalize the change.
* **Order** follows body child references and compares the resulting sequences
  of case-sensitive words and punctuation. Divide the sum of page longest
  common subsequence lengths by the larger token count. This measures
  within-page reading order and penalizes missing or extra text. A change
  just to the child references leaves the text score alone.
* **Headings** match by page and normalized text, with multiplicity.
  Precision and recall are zero when only one side has headings. Level F1
  also requires the same level. List-item F1 includes the marker and
  enumeration flag. Page headers and footers each have their own text F1.
* **Tables** pair by page and index on that page. Grid F1 counts the
  dimensions, cell rectangles in row and column coordinates, and directed
  horizontal and vertical contacts between cells. Text F1 matches nonempty
  values at the same cell spans. Dropping a nonempty column hurts both.
* **Pictures** pair greedily by decreasing box intersection over union
  on the same page, with a threshold of 0.5. Caption F1 requires matching
  text attached to a paired picture. Pages use F1 on page numbers.

The small tests use RapidFuzz and defusedxml and run without Docling. They check the saved
examples against themselves, then change one feature at a time.

## Automatic OCR on macOS and Linux

In Docling 2.159.2, [the automatic selector](https://github.com/docling-project/docling/blob/168a5cba42d953604ff1c2fd7c6fe6e848e0efcb/docling/models/stages/ocr/auto_ocr_model.py)
first tries ocrmac on macOS. On Linux it first tries Nemotron OCR when
installed and [supported](https://github.com/docling-project/docling/blob/168a5cba42d953604ff1c2fd7c6fe6e848e0efcb/docling/models/stages/ocr/nemotron_ocr_model.py)
(x86-64, Python 3.12, CUDA device, PyTorch with CUDA 13.x).
Both platforms then try RapidOCR with ONNX Runtime, EasyOCR, and RapidOCR
with Torch, in that order, subject to language support. With RapidOCR and
ONNX Runtime installed on CPU-only Linux, the expected choice is RapidOCR
with ONNX Runtime. Linux was not measured here. Tesseract needs explicit
selection.

[First simple-mode results](first/README.md) include per-file scores, the
largest prose differences and the comparison with upstream fixtures.

## Full mode

Use `--mode model` on `ours` and `score`, and give the converter's own options with `--flag`:

```sh
python -I tests/compat/pdf/run.py ours --set pdf --mode model --flag=--artifacts-path="$PWD/.local-pdf/models" --flag=--no-ocr
python -I tests/compat/pdf/run.py score --set pdf --mode model --reference truth
```

If the converter says that it read a file in the fast mode, the output counts as failed.
