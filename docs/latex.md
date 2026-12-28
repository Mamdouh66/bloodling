# LaTeX conversion

The reference is the LaTeX backend in docling-slim 2.159.2. The walker
parses the source without running TeX. It builds the document tree from
headings, paragraphs, inline and display math, lists, tables, figures,
bibliographies and code blocks. It preserves source declarations in the
furniture layer. TikZ pictures carry their original code. This converter
does not invoke Tectonic, run shell commands in a document or fetch files.

## Inputs

Use `docling.latex.convert(data, info)` for an in-memory document without
dependencies. `docling.latex.convert_with` takes an owned
`docling.latex.Options`. Supply included text and pictures as
`Resource` records with relative paths and bytes. A rasterized PDF can be
supplied as PNG bytes at the original relative PDF path with dpi set to 144.

The CLI uses `docling.convert_path`. It reads local resources before
conversion. Input paths resolve relative to the folder of the main file.
Subfolders are opened one component at a time. Symlinks in resource paths,
absolute paths, parent components, non-regular files and missing files are
skipped. This is stricter than Docling, which can follow symlinks that
resolve inside the folder. File discovery uses literal paths and handles
escaped underscores. Computed paths can require supplying resources
explicitly. PDF rendering is optional. See the
[PDFium helper](../tools/pdfium/README.md).

## Limits

The maximum source size is 16 MiB per text file. The path loader considers
up to 512 unique paths, with 64 MiB per picture and a combined read and
render budget of 128 MiB. The include stack is limited to ten files.
The walker allows 96 nesting levels and about one million nodes. The
backend limits expansion to 50,000 substitutions and two million Unicode
characters by default. Both limits can be lowered with the options above.
It can leave unexpanded commands in the output when that budget runs out.
There are additional bounds on table size, glossary size, rendering and
repeated scans of damaged input. These can return a TooLarge error.

## Reproduction

Run these commands in the project root with the reference packages
installed in the Python environment. The comparison ignores the document
schema version and image payload. Image dimensions, MIME type, DPI and
picture positions remain part of the comparison.

~~~sh
python tools/gen_latex.py
blood test src/latex
python tests/compat/run_blood.py .local-out latex
python tests/compat/compare.py .local-out latex
python tests/compat/compare.py .local-out latex --ref
python tests/compat/latex_inputs.py
python tests/compat/fuzz_latex.py --no-build -n 500 --seed 1246
python tests/compat/fuzz_latex.py --no-build -n 1000 --seed 2834
~~~

The generated macro specifications, symbol and accent tables come from
Docling and pylatexenc. The [pylatexenc notice](licenses/pylatexenc.txt)
covers that library.
