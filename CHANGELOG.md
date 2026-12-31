# Changelog

## 0.1.0-beta.6

- Folder conversions limit how many threads write files at once. Each file still gets its final name only
  after the write succeeds. Repeated pictures in a document need encoding only once per export.
- LaTeX and patent conversion do less work on text. The command skips the source hash when no output needs it.
  JSON, chunks and the library keep the hash.
- In PDF tables with a full line between rows, the lines can correct a split or merged row. Tables with spanning
  cells still use the model's rows.
- PDF text joins words divided by a typographic or nonbreaking hyphen at a line break. The character ranges in
  JSON follow the joined word across columns and pages.
- When the layout model recognizes a title in two languages, its repeated style no longer pushes sections down a level.

## 0.1.0-beta.5

- `bloodling models download --fast` gets only PDFium, 4 MB instead of 420. `--fast` needs nothing else to read PDF files.
- The full mode reads the text in the figures of articles only for `--to json` and `--to chunks`, because no other output has
  it. Labels at the edge of a figure no longer interrupt a paragraph.
- Several PDFium processes can read the pages of one file, up to `--threads` for all files together. This helps files with
  large pictures and long files with `--fast`.
- Paragraphs that go on after a figure stay whole if the journal prints a link at the figure. The link used to end up in the
  middle of the sentence.
- Notes of a publisher to the author that are invisible in an article are left out. In Docling they are in the middle of the
  text. The invisible text of a scan stays. See [docs/pdf.md](docs/pdf.md#invisible-text).
- On a Mac the layout model runs on the graphics processor, as in Docling. The 20 PDF files of Docling's tests take 7.0 seconds
  on an M4 Pro. They took beta.4 19.3 seconds, and Docling takes 27.8. **If you had beta.4, run `bloodling models download`
  again**: it compiles the model for that, which takes a few seconds and 330 MB more on the disk. Until then Bloodling uses
  the processor as before, and a note says so. `--device cpu` leaves it out, there and in a conversion. The output is the
  same except for the last digits of positions in the JSON. See
  [docs/models.md](docs/models.md#the-graphics-processor-of-a-mac).
- We checked PDF files with articles of ten other journals and in five other languages. There the text is as good as Docling's,
  the levels of headings in English articles are much better, and tables a little worse. beta.4 gets the same scores on these
  articles, so its better text in the earlier check came from the choice of articles. See
  [the report](tests/compat/pdf/fresh.md#what-came-out).

## 0.1.0-beta.4

- Scans and pages with columns are read in the right order more often. Docling's rules, which beta.3 followed, change the
  column in the middle of the text if one box is a little too wide. See [docs/pdf.md](docs/pdf.md#reading-order).
- On a Mac the system reads the text in scans and pictures, with less than half the memory, and it finds out the language.
  `--ocr-engine rapidocr` takes what beta.3 had. On a Mac `bloodling models download` gets it only with `--ocr-lang ch`.
- `--fast` reads PDF files without the models, over 100 pages a second on one core if it writes no pictures. It now
  finds tables that have lines, and figures, and it tells which pages it cannot read. This was the simple mode of
  beta.3, which had neither. See [docs/pdf.md](docs/pdf.md#the-fast-mode) for the files that need the full mode.
- Headings in PDF files have levels, with and without models. In Docling nearly all of them have the same one.
- A list goes on below a table or a picture. Before, as in Docling, the items after it came before it.
- `--force-ocr` together with `--no-ocr` is an error. The second one won before, and scans came out empty.
- Names of parts of a figure, such as `a. Picture of a table:`, are no longer headings.
- Small files made to use up time or memory no longer do so: long wrapped list items in AsciiDoc, claims of old patents, lists
  of references in DoclingDocument JSON, lists, charts and shapes in Word files, calendars and headers of mails, nested
  quotes and wide tables in web pages, and page styles of OpenDocument files.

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
