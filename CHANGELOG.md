# Changelog

## 0.1.0-beta.3

- Reads PDF files, scans and images: PNG, JPEG, TIFF with several pages, WebP, BMP and GIF. They go through the same
  models as in Docling, for layout, tables and text recognition. `bloodling models download` gets the models and two
  libraries once, about 450 MB. See [docs/pdf.md](docs/pdf.md) for what is different, and for the scores.
- `--no-ocr`, `--force-ocr`, `--table-mode`, `--page-range`, `--pdf-password`, `--document-timeout` and
  `--artifacts-path` work as in Docling. `--ocr-engine` knows only RapidOCR, and `--ocr-lang` takes several languages only
  if one model reads them all.
- Pages that were scanned on their side or upside down are turned. A page that is mostly one picture, such as a photo of a
  bill, has its text in Markdown.
- PDF files without the models are read in a simple mode, which needs only PDFium and has no tables.
- Fixes a crash on mails with a huge number in the name of a header parameter.
- Word files: lists with thousands of empty paragraphs between their items no longer take minutes, and a heading style
  with an absurd level no longer takes gigabytes of memory. Neither does a table without columns in DoclingDocument JSON.
- `--chunks-tokenizer` takes GPT-2's own `tokenizer.json`. Before, it refused this file.
- The other formats give the same output as before.

## 0.1.0-beta.2

- The Linux programs run on older processors. Those of beta.1 stop with "Illegal instruction" on a Raspberry Pi 4
  and on x86-64 without AVX2. Nothing else changed.

## 0.1.0-beta.1

First public version.

- Adds binaries for Apple silicon and Linux on arm64 and x86-64. Linux needs glibc 2.25 or later.
- Reads DOCX, PPTX, XLSX, ODT, ODS, ODP, HTML, MHTML, EPUB, Markdown, AsciiDoc, LaTeX, CSV, WebVTT, JATS and USPTO files,
  email (`.eml`, `.msg`), calendars, Box notes and DoclingDocument JSON. The library also reads EBCDIC data files.
- Writes Markdown, HTML, plain text and DoclingDocument JSON (schema 1.13.0). See the
  [comparison with Docling](README.md#how-it-is-checked) for the exceptions.
- Splits documents into chunks like docling-core's hierarchical and hybrid chunkers. The hybrid one takes a BERT or
  GPT-2 style tokenizer from a local file.
- Has a limit on the size of an output (`--max-output`).
- Command line tool that converts files and folders in parallel.
- Compared with Docling on 7,225 real documents: 99.8% give the same Markdown and JSON.
- A file that crashes the converter doesn't end a batch. The summary counts failed and left out files.
- An output never replaces an input file. Names that differ only in case get distinct outputs.
- PDF files and images aren't supported yet. They get an error that says to use Docling.
