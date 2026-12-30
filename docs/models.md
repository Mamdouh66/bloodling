# Models and libraries for PDF files and images

Reading pages takes machine learning models and two native libraries. None of them is part of Bloodling or of this
repository. This command gets them:

```sh
bloodling models download
bloodling models download --fast   # only PDFium, for PDF files without models
```

The other formats need none of this, and Bloodling opens nothing of it before a PDF file or an image arrives.

## What it downloads

| File | Used for | Source and version | Download | License |
|---|---|---|---|---|
| Heron layout model | finds the regions of a page: text, headings, tables, pictures and so on | [docling-project/docling-layout-heron-onnx](https://huggingface.co/docling-project/docling-layout-heron-onnx), commit `40bde04` | 171 MB | [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| TableFormer, accurate | finds the rows, columns and cells of a table | [docling-project/docling-models](https://huggingface.co/docling-project/docling-models/tree/v2.3.0), version 2.3.0 | 213 MB | [CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/) |
| TableFormer, fast: only with `--fast-tables` | the same, with less work | the same | 145 MB | the same |
| PP-OCRv6 small, two models | finds lines of text in pictures and reads them. On a Mac only with `--ocr-lang ch` or another language that it reads, such as `en` | [RapidAI/RapidOCR](https://www.modelscope.cn/models/RapidAI/RapidOCR) 3.10.0, made from [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)'s models | 10 MB and 21 MB | [Apache 2.0](https://github.com/RapidAI/RapidOCR/blob/main/MODEL_LICENSES.md) |
| PP-OCR mobile 2.0 classifier | finds lines that are upside down. On a Mac only with `--ocr-lang` | the same | 1 MB | the same |
| PP-OCRv5 or PP-OCRv4 mobile: only with `--ocr-lang` | the same as PP-OCRv6 for one more script | the same | 5 MB, and 8 MB for each script (Korean 13 MB) | the same |
| ONNX Runtime 1.28.3 | runs the models | [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime/releases/tag/v1.28.3) | macOS 33 MB, Linux arm64 8 MB, Linux x86-64 9 MB | [MIT](https://github.com/microsoft/onnxruntime/blob/v1.28.3/LICENSE), with [notices for its parts](https://github.com/microsoft/onnxruntime/blob/v1.28.3/ThirdPartyNotices.txt) |
| PDFium, build 8230 | reads the text of PDF files and draws their pages | [bblanchon/pdfium-binaries](https://github.com/bblanchon/pdfium-binaries/releases/tag/chromium%2F8230) | 4 MB | [BSD 3-Clause and Apache 2.0](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/LICENSE); the scripts that build it are [MIT](https://github.com/bblanchon/pdfium-binaries/blob/master/LICENSE) |

There are libraries for macOS on Apple silicon, Linux arm64 and Linux x86-64. On Linux, ONNX Runtime needs glibc 2.27 or
later and `libstdc++`.

### Processors

Both libraries look at the processor when they start and use newer instructions only if it has them. What they need at
least:

| Library | arm64 | x86-64 | Source |
|---|---|---|---|
| ONNX Runtime 1.28.3 | ARMv8.0 | any (SSE2); much faster with AVX2 | [`onnxruntime_mlas.cmake`](https://github.com/microsoft/onnxruntime/blob/v1.28.3/cmake/onnxruntime_mlas.cmake) turns newer instructions on for single files, and [`platform.cpp`](https://github.com/microsoft/onnxruntime/blob/v1.28.3/onnxruntime/core/mlas/lib/platform.cpp) picks them |
| PDFium, build 8230 | ARMv8.0 | SSE3, which processors have since about 2005 | the instructions in the libraries; `args.gn` in the download asks for no newer processor |

For both we looked at the instructions in the Linux libraries. In PDFium, everything newer is in functions that carry
the name of an instruction set. ONNX Runtime's functions have no names, but the newer instructions are close together in
a few places. Both have also read pages under emulation, on a Cortex-A53 and on a plain x86-64 processor (`qemu64`).
That was before text recognition. If a library does need an instruction that is missing, only the helper process that uses it
ends, and Bloodling says that the processor is the reason.

## Where the files go

Bloodling takes the first of these that is there:

1. the folder in `BLOODLING_MODELS`
2. `bloodling/models` in the folder in `XDG_CACHE_HOME`
3. `~/.cache/bloodling/models`

`bloodling models download --output-dir DIR` puts the files somewhere else. Set `BLOODLING_MODELS` to that folder to use
them. A computer without a network can have a copy of the folder.

## The graphics processor of a Mac

On a Mac the layout model runs on the graphics processor, through Core ML of macOS. The other models stay on the processor.
Core ML compiles a model before it can run, so `bloodling models download` lets it do that at the end. This takes a few
seconds and nothing from the network. Bloodling then draws a page, finds its regions in both ways, and keeps the compiled
model only if they are the same.

| Where | What | Size |
|---|---|---|
| `layout-heron/coreml-1.28.3` in the folder of the models | the compiled model | 164 MB |
| `~/Library/Caches/bloodling/com.apple.e5rt.e5bundlecache` | a copy that macOS makes in its own form | 163 MB |

- `bloodling models download --device cpu` leaves this out. To get rid of it later, delete both folders. The second one can
  go at any time: macOS makes it again.
- There is one copy for each folder of models, and for each name that you give the program. If the folder moves, the old copy
  stays, so they can add up. `bloodling models download` removes all copies under the name of the program and makes the one
  that it needs.
- That copy is made for one version of macOS, so the first run after an update makes it again. This took 0.4 to 2.4 seconds
  on an M4 Pro. The compiled model itself stays.
- A run with one file of one page takes the processor, because there the model loads faster: such a page takes 0.06 seconds
  less. Every other run takes the graphics processor for all pages, also a folder of files with one page each. A page
  needs 0.04 seconds on it instead of 0.17, on an M4 Pro.
- Bloodling checks the sums of the compiled files before each use. If a file is damaged or missing, if there is no graphics
  processor, or if the process that uses it ends, the processor does the work from there on, and a note at
  the end says so. `bloodling models download` tries the compiled model again, and compiles it if it does not work.
- `--device cpu` in a conversion takes the processor for everything. See [differences.md](differences.md#outputs-that-differ)
  for what that changes in the output.

## Safety

- The addresses and the SHA-256 sums of the downloads and of the files in them are part of the program. Files are
  checked after the download and again each time before use. A file with another sum is not used.
- Between that check and the use, somebody who can write to the folder could still put another file there. So Bloodling
  refuses models that every user of the system may change, and tells which folder or file it is and how to fix it. It
  doesn't look at the owner, at the rights of the group or at the folders above. Folders that it makes can only be
  changed by their owner.
- In WSL and in Docker Desktop on Windows, a folder of Windows can look as if everyone may change it. Then the models have
  to be in a folder of the Linux system, such as the default one, or in a Docker volume.
- A download goes into a file that ends in `.part`, which gets its final name after the check. If it was interrupted, run
  the command again: it goes on from there.
- The command runs the system's `curl`, over HTTPS only. No other command of Bloodling opens a network connection.
- ONNX Runtime stays at 1.28 because its official builds for macOS and Linux
  [report to Microsoft](https://github.com/microsoft/onnxruntime/blob/v1.29.0/docs/Privacy.md) by default from 1.29 on.
- The models and PDFium run in processes of their own, so that a crash there ends only one file. Bloodling checks every
  number that comes back from the models.
- A process with models ends when it takes more than 2.5 GB of memory. On a Mac it takes 0.6 GB for scans with the
  text recognition of macOS. With RapidOCR it takes 1.1 to 1.4 GB, and up to 1.6 GB when pages of the worst shapes come
  one after the other.
  Without text recognition it takes 0.7 GB.

## The layout model and Docling

Docling runs the PyTorch version of the same model. We compared 105 pages of its 20 test PDFs, on a CPU:

- The resized picture that the model gets is the same to the byte.
- With the same ONNX file, Python and Bloodling find the same 2,458 regions. No side of a box differs by more than 0.0011
  pixels.
- PyTorch finds 2,459. The ONNX file does the same calculation with other kernels, which moves scores by 0.00002 in the
  median. Regions with a score of 0.3 or less don't count. One of them has 0.307 in PyTorch and 0.282 in ONNX Runtime. It
  is a second detection of a block of text that both find.

## The table models and Docling

Upstream publishes TableFormer only as weights for PyTorch. Bloodling downloads that file as it is and describes the
calculation to ONNX Runtime itself, in [`src/models/tableformer.blood`](../src/models/tableformer.blood). So there is no
converted copy of the model that somebody has to host.

We compared all 31 tables with text that Docling finds in its 20 test PDFs, with both variants, on a CPU:

- All 62 grids are the same: rows, columns, cells, spans, and which cells are headers. No side of a cell is more than
  0.001 points away.
- The model gives the same tags in the same order, 1,761 with the accurate variant and 1,805 with the fast one. The
  boxes it gives differ by less than 0.000002 of the table.
- 6,000 made-up predictions, many of them wrong on purpose, also give the same grids. The test suite has 32 of them.
- When a page is made smaller, a few color values in a million differ by 1 from OpenCV on a Mac, which multiplies and adds
  with one rounding instead of two.

Tables on scanned pages are not part of this, because their words come from text recognition.
[`tools/check_tables.py`](../tools/check_tables.py) repeats the comparison, and
[`tools/gen_tables.py`](../tools/gen_tables.py) makes the predictions.

## Text recognition on a Mac

On a Mac, the Vision framework of macOS reads pictures and scanned pages, as in Docling, which calls it `ocrmac`. Nothing
has to be downloaded for it. Bloodling opens it in the process with the models, when the first page needs it, and gives it
the same areas at 216 dpi. On 24 pages, among them Docling's test files with their turned pages, all 1,316 lines had the
text, the place and the score that `ocrmac` 1.0.1 gives for English. `tools/check_ocr.py` repeats this.

- It works on every macOS that Bloodling runs on, which is 15.0 or later. We tested it on 26.5.2 only. Another version can
  read a few words in another way, because the models are part of the system.
- Without `--ocr-lang`, Vision finds out the language itself. Docling does not ask for that, and then reads every page as
  English. On nine pages in Chinese, Japanese, Korean and Persian this raises the share of right pairs of letters from
  70 % to 92 %. English scans stay the same.
- `--ocr-lang` takes one or more codes, such as `de` or `en,ru`, and uses the names that macOS has for them. macOS 26
  reads 30, such as Arabic, Chinese, Japanese, Korean, Russian, Thai, Ukrainian and many with Latin letters. If it does
  not know one, such as `el`, RapidOCR reads the text, whose models you need then. With `--ocr-engine ocrmac` that is an
  error.
- `--ocr-engine rapidocr` always takes RapidOCR. `bloodling models download --ocr-lang ch` gets its usual models.

Compared with RapidOCR on the same Mac:

| | macOS | RapidOCR |
|---|---|---|
| 52 English scans that we worked with: text | 99.6 | 99.5 |
| words | 98.9 | 99.4 |
| order | 98.8 | 99.2 |
| 52 [held back](pdf.md#against-the-publishers-text): text | 99.3 | 98.7 |
| words | 98.5 | 98.6 |
| order | 97.9 | 97.9 |
| [Scan of nine pages](../README.md#pdf-files-and-scans), seconds | 5.4 | 6.8 |
| Most memory of the process with the models | 0.6 GB | 1.4 GB |

The words are lower mostly because Vision writes `'` for `’` and `-` for `–`, and `(n=5)` for `(n = 5)`. It also reads
`A1c` as `Alc`. It can miss a line: on one of the scans it lost two in the middle of a paragraph, and with an area one
point larger it found them. On nine pages with other letters it was better in Korean and Persian, and RapidOCR slightly
better in Chinese.

## Text recognition with RapidOCR

On Linux, and on a Mac with `--ocr-engine rapidocr`, pictures and scanned pages go through the models of
[RapidOCR](https://github.com/RapidAI/RapidOCR), in the version and with the settings that Docling 2.159.2 gives it: pages at
216 dpi, one model for the lines, one for lines that are upside down, and one that reads. Lines with a score below 0.5 don't
count.

### Languages

Without an option, Bloodling reads Chinese, Japanese and more than 40 languages with Latin letters, English among them.
One model knows them all. Every other script has a model of its own, which the download command gets by the name of a
language or of the script:

```sh
bloodling models download --ocr-lang ru --ocr-lang korean
```

| Name | Languages |
|---|---|
| `arabic` | ar, fa, ks, ps, sd, ug, ur, and more such as arz and ckb |
| `cyrillic` | ab, av, ba, bg, ce, cu, cv, kk, kv, ky, mk, mn, os, sr, tg, tt, and more such as sah and udm |
| `devanagari` | bh, hi, mr, ne, sa, and more such as bho and mai |
| `el` | el (Greek) |
| `eslav` | be, ru, uk |
| `ka` | kn (Kannada) |
| `korean` | ko |
| `latin` | languages with Latin letters that the first model does not know, such as eo, fo, ha, yo and zu |
| `ta`, `te`, `th` | Tamil, Telugu, Thai |

A model reads its own script and English. One run uses one of them, as in Docling.

A language is one of these names, another name of Docling such as `chinese` or `japan`, or a code: `ru`, `rus`,
`sr-Latn` for the script, or `az-IR` for the country. Docling wants `iso:` before a code, as in `iso:rus`; here it can go.
Without it, `ka` is the name above and not Georgian, which no model reads. We compared 9,827 codes: every one gets the
model that Docling gives it, or an error where Docling has none. Unusual tags, such as grandfathered ones or tags with
variants, are read more loosely than in Docling.

### Compared with Docling

We compared 36 pages with 2,146 lines: Docling's own test files for text recognition with their rotated pages, scans and
pictures, and pages in Chinese, Japanese, Arabic and Persian. All lines have the same text in the same order. No side of
a box is more than 0.0001 points away, and no score differs by more than 0.00002.
[`tools/check_ocr.py`](../tools/check_ocr.py) repeats this. Korean, Greek, Cyrillic, Devanagari, Tamil, Telugu, Kannada
and more Latin letters were the same too, on one page each. For Thai we have no page on which either program finds a
line.

Python itself does not give the same lines on every computer. Bloodling does, so some lines differ from what Docling reads
on yours:

- OpenCV has other code for ARM processors. There, up to a quarter of the color values of a smaller or larger picture
  differ by 1. Bloodling follows the code for all other processors.
- Six lines go through the last model together in RapidOCR, by their shape, and the longest one sets the width for all. For
  lines of the same shape, numpy's order depends on the processor. Bloodling takes the order on the page. It gives each
  line the same width, but reads every line on a thread of its own: that gives the same numbers in less time. On a Mac with
  an M4 or newer, ONNX Runtime then uses the matrix unit of the processor, which halves the work. The text and its place
  stay the same, and scores change by less than 0.0001.

In the comparison Python ran with OpenCV's portable code and with a stable sort. Without these two changes, a Mac reads a few
words of a dense page in another way.

Long strips are read in another way than in Docling, such as a page or a picture of 300 by 9,000 pixels. Docling makes the
whole strip small enough for the model, and then its text is often too small to read, or the model needs gigabytes of
memory. Bloodling cuts a strip that is more than 8 times as long as wide into parts, between two lines or two words,
unless it is short enough to be read in one piece. A strip that would need more than 100 parts gives an error, not a
page without its text. In drawn strips from 80 by 2,000 to 14,000 by 60 pixels it found every number; Docling's way loses
some or all of them in most strips. Other large pages are made smaller as in Docling, to 2,000 pixels, and very small text on them is
lost in both.

[`tools/gen_ocr.py`](../tools/gen_ocr.py) makes the cases for the test suite, which needs no models.
