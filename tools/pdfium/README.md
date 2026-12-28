# PDF figures in LaTeX documents

The file converter can rasterize the first page of a local PDF with the same
PDFium API as Docling. It uses a separate Blood program because PDFium has
global state and the CLI runs conversions concurrently. It needs a trusted
installation of PDFium, such as the library distributed with pypdfium2.
This repository does not distribute the library.

From the project root, build the helper and set both variables in the process
running the CLI. Adjust the library path for your installation.

~~~sh
mkdir -p build
(cd tools/pdfium && blood build -o ../../build/docling-pdfium)
export DOCLING_PDF_RENDERER="$PWD/build/docling-pdfium"
export DOCLING_PDFIUM=/absolute/path/to/libpdfium.dylib  # libpdfium.so on Linux
~~~

Both paths must be absolute. Never use an executable or library from an
untrusted document. The converter sends PDF bytes to the helper over stdin.
The helper returns a PNG at 144 dpi on stdout. It runs with the caller's
permissions. Process isolation protects concurrent conversions from a decoder
failure but does not sandbox native code.

A missing renderer, missing library, page larger than 16 megapixels or
32,768 pixels on either axis, or a timeout after five seconds leaves a
picture without pixel data. At most 64 PDFs are rendered per document.
The compatibility runner builds the helper automatically when it finds
PDFium in the active Python environment or the project's reference environment.
