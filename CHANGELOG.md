# Changelog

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
- PDFs and images are next.
