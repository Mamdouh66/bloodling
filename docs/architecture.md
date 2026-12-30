# Architecture

Every conversion has the same three steps:

    bytes -> converter for the format -> docling.doc.Doc -> exporter -> bytes

`docling.convert(data, name, format)` in `src/convert.blood` does the first step. It checks the format, runs one
converter and puts the hash of the file into the document. `docling.detect` finds the format from the file name and,
where that is not enough, from the first bytes.

## The document

`src/doc/doc.blood` holds a DoclingDocument in flat arrays:

- `nodes`: every group, text, table, picture and so on is one fixed-size record in one array. A node is a `u32`.
  Parent, first child, last child and next sibling are node numbers too.
- `pool`: all text of the document in one byte buffer. A text is an offset and a length.
- Side arrays hold what only some nodes have: tables and their cells, images, page positions, links, metadata.

The number of a node in JSON (`#/texts/12`) is its position among the nodes of its kind, in the order in which a
converter added them. Upstream numbers them the same way, so a converter must add nodes in upstream's order.

`Walk` in `src/doc/walk.blood` goes through a subtree without recursion. `src/doc/marks.blood` marks captions,
footnotes and excluded nodes in one pass for the exporters.

## Converters

Each one is a folder in `src/` with a `convert(data, info)` function that does no input or output of its own.
They are ports of the Python code: same order of steps, same results, but over byte slices of the input.

| Folder | Upstream code it follows |
|---|---|
| `docx`, `omml` | `msword_backend.py`, parts of python-docx, the equation converter |
| `pptx` | `mspowerpoint_backend.py`, parts of python-pptx |
| `xlsx` | `msexcel_backend.py`, parts of openpyxl |
| `html` | `html_backend.py`, and Python's `html.parser` with the tree that BeautifulSoup builds |
| `md` | `md_backend.py`, and the marko parser |
| `latex` | `latex_backend.py`, and pylatexenc. More in [latex.md](latex.md) |
| `odf` | `opendocument_backend.py`, parts of odfdo |
| `jats`, `uspto` | the XML backends |
| `csv`, `webvtt`, `asciidoc`, `epub`, `boxnote`, `ebcdic` | the backends of the same names |
| `email` | `email_backend.py`, and parts of mail-parser, Python's `email` package, python-oxmsg and olefile |
| `mhtml` | the MHTML part of `html_backend.py`: unpacks the archive and gives the page to `html` |
| `calendar` | `calendar_backend.py` and its parser |
| `pdf` | the standard PDF pipeline for PDF files and images, with PDFium in a process of its own. More in [pdf.md](pdf.md) |
| `json` | docling-core's loading of DoclingDocument JSON, including older versions |

Shared parts: `zip` (archives), `xml` (a parser that writes the tree into arrays and points into the input), `cjk`
(Chinese, Japanese and Korean character sets), `image` (sizes, resolution, PNG output, image files as pages), `language` (which programming
language a code block is in), `url.blood` (addresses as pydantic writes them).

Large spreadsheets don't go through the XML tree. `src/xlsx/stream.blood` reads the cells in one pass.

## Exporters

`src/export/` writes Markdown, plain text, HTML, JSON and chunks. Upstream builds a string for each part and joins
them. Here each part goes straight into the output buffer, and a separator is taken back if nothing follows it.

HTML output has equations as MathML. `src/mathml` is a port of latex2mathml for that, with its tables made by
`tools/gen_mathml.py`.

`src/export/chunk.blood` is docling-core's hierarchical chunker. It uses the Markdown writer with other options and a
list of the nodes that each text came from. The [hybrid chunker](chunking.md) in `src/chunk/` packs those
items into a token budget, splits oversized items by semantic boundaries or table rows, and joins adjacent
chunks with matching headings. The CLI loads one local WordPiece or byte-level BPE tokenizer for all workers.

## Command line

`src/cli/` finds the files, converts them in parallel, largest first, and writes the outputs. A single file runs in
the main process. For several files the parent sends its arguments, paths and output names to one child over a pipe.
The child reports when each file starts and finishes. The parent prints outputs for standard output as soon as they are
next in line, and the errors at the end. `names.blood` chooses the output names, and takes out a file with an output that
would replace one of the inputs.

If the child dies, the parent retries each unfinished file that had started in its own process. A second crash
marks that file as failed. The remaining files run together. Files already reported as complete keep their
outputs. Every output is written under a temporary name first, so a partial file never has the final name. The parent
removes the temporary files of a child that died or was stopped. If the parent itself is killed, some can stay, and the child ends within a second.

## Input from strangers

All input counts as hostile:

- Nesting has a limit everywhere (`docling.MAX_DEPTH`), and most tree walks don't recurse at all.
- `zip` limits the size of members, their total and their count, and does not trust the sizes in the headers.
- `xml` does not read external entities, and the total size of expanded entities has a limit.
- Tables have a limit on rows times columns, because one attribute can ask for billions of cells.
- An output has a limit of 1 GiB (`docling.MAX_OUTPUT`, `max_bytes` in the options of each exporter, `--max-output` on
  the command line). Small inputs can ask for far more: a cell that spans many columns repeats its text in each of
  them, and chunks repeat headings. A spreadsheet of 360 kB can also be over 100 MB of JSON, as with upstream, because
  each cell is an object with a dozen fields. The command line tool writes JSON to its file piece by piece, so
  such an output does not have to fit into memory. The others are built in memory: a conversion that runs into the
  limit has used about twice as much memory as the limit, and a very large input adds its own size.
- What repeats has a limit too: the data of a chart that many drawings of a Word file name, and rows of a patent that a table
  of many columns fills up. Of a mail header the first 1,000 parameters count, and of a list in Word its first 100 levels.
- A document over a limit gives `docling.Error.TooLarge`. Damaged files give `Malformed`.

`tests/compat/hostile.py` damages upstream's test files and checks that every run ends in an output or an error.

## Generated files

`tools/gen_*.py` write the tables for equations, characters, character sets, entities, languages and LaTeX commands. Each generated
file says so in its first lines.

## Checks against upstream

| Script in `tests/compat/` | What it compares |
|---|---|
| `run_blood.py`, `compare.py` | upstream's ground truth files, and what the installed release writes (`reference.py`) |
| `cli.py` | CLI exports against Docling's Python API, ignoring embedded image data and related Markdown table padding |
| `chunks.py` | hierarchical and hybrid JSON Lines, including token counts |
| `tokenizer.py` | local model counts against Transformers on Unicode inputs |
| `mathml.py`, `fuzz*.py`, `docx_cases.py`, `web_cases.py`, `export_cases.py` | generated equations, files and documents |
| `folder.py` | a folder of 10,000 files against single conversions, plus interruptions and write errors |
| `real/run.py` | 7,466 real documents of other projects, see [real-documents.md](real-documents.md) |
| `real/damage.py` | nothing: it damages those documents and looks for crashes |
| `command.py` | nothing: links, name clashes, standard output and bad arguments of the command |
| `limits.py` | nothing: hand-made hostile files, and the time and memory of growing ones |
| `pdf_reader.py` | nothing: PDF files with too many pages or lines, conversions that run out of time, and the page image for the layout model |
| `pdf/scans.py`, `pdf/tiffs.py` | the pixels and sizes of pages that are image files, and all kinds of TIFF |
| `pdf/run.py` | converted PDF files and images against published results or the installed release, see [its README](../tests/compat/pdf/README.md) |
| `pdf/processes.py`, `pdf/hostile.py`, `pdf/growing.py` | nothing: helper processes after signals and crashes, damaged PDF files and images, and pages with ever more of one thing |
| `crash.py` | batch recovery with a trap added to a temporary copy of the converter |
| `hostile.py` | nothing: it looks for crashes |

They need Docling in `.venv` and upstream's repository in `.upstream`. `bench/setup.sh` gets both.

To reproduce the README comparisons, run `bench/setup.sh` first. The 186 inputs include the files both programs read
in the directories below, plus the DoclingDocument JSON example. The chunk and JSON checks use all source directories.

```sh
. .venv/bin/activate
d=.upstream/tests/data
python tests/compat/reference.py
python tests/compat/run_blood.py .local-out
python tests/compat/compare.py .local-out
python tests/compat/compare.py .local-out --ref
python tests/compat/cli.py "$d"/docx/sources "$d"/pptx/sources "$d"/xlsx/sources "$d"/html/sources \
  "$d"/md/sources "$d"/csv/sources "$d"/asciidoc/sources "$d"/webvtt/sources "$d"/epub/sources \
  "$d"/jats/sources "$d"/uspto/sources "$d"/odf/sources "$d"/latex/sources "$d"/email/sources \
  "$d"/calendar/sources "$d"/boxnote/sources "$d"/mhtml/sources "$d"/pdf/groundtruth/2206.01062.json
python tests/compat/chunks.py "$d"/*/sources
python tests/compat/load_json.py "$d"/*/sources
blood build docling.tools.math_probe.main -o build/math-probe --release
python tests/compat/mathml.py --count 100000 --seed 1
for f in docx_cases web_cases; do python tests/compat/$f.py .local-out/cases; done
python tests/compat/more_cases.py .local-out/cases --count 240 --seed 77
python tests/compat/cli.py .local-out/cases
python tests/compat/export_cases.py
python tests/compat/hostile.py --rounds 60 --seed 901 email calendar boxnote json mhtml
python tests/compat/hostile.py --rounds 60 --seed 902
```

The MathML comparison exits with a nonzero status when it finds differences.
For hybrid chunks, see [the local tokenizer checks](chunking.md#local-checks).
