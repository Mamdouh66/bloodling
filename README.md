# Bloodling

Converts PDF files, scans, office documents, web pages, papers and emails to Markdown, HTML, JSON or plain text. One 7 MB
program, no Python.

This is an unofficial rewrite of [Docling](https://github.com/docling-project/docling) in
[Blood](https://github.com/anomalyco/blood). It is not made or endorsed by the Docling project. The goal is the same
output as Docling, byte for byte, in much less time. It covers most of the formats that Docling reads without machine
learning. PDF files and images go through the same models as in Docling. There the output is close to Docling's but
[not the same](docs/pdf.md#scores). See the [PDF and scan comparison](#pdf-files-and-scans).

This is a beta. AI agents wrote it. Blood itself is pre-alpha. This project pins Blood to 0.0.25.

```console
$ bloodling word_tables.docx --output -
## Test with tables

A uniform table

| Header 0.0   | Header 0.1   | Header 0.2   |
|--------------|--------------|--------------|
| Cell 1.0     | Cell 1.1     | Cell 1.2     |
| Cell 2.0     | Cell 2.1     | Cell 2.2     |

A non-uniform table with horizontal spans

| Header 0.0   | Header 0.1          | Header 0.2          |
|--------------|---------------------|---------------------|
| Cell 1.0     | Merged Cell 1.1 1.2 | Merged Cell 1.1 1.2 |
| Cell 2.0     | Merged Cell 2.1 2.2 | Merged Cell 2.1 2.2 |
...
```

(The file is one of [Docling's test files](https://github.com/docling-project/docling/tree/main/tests/data/docx/sources).)

## Install

### Download a binary

Take one from [Releases](https://github.com/Mamdouh66/bloodling/releases), or choose `macos-arm64`, `linux-arm64` or
`linux-x86_64` and run this in an empty folder:

```sh
platform=macos-arm64
archive="bloodling-0.1.0-beta.6-$platform.tar.gz"
url=https://github.com/Mamdouh66/bloodling/releases/download/v0.1.0-beta.6
curl -fLO "$url/$archive" -fLO "$url/SHA256SUMS.txt"
grep -F "  $archive" SHA256SUMS.txt | shasum -a 256 -c -
```

On Linux you can use `sha256sum -c -` in place of `shasum -a 256 -c -`.
If you downloaded the files by hand, set the same two variables and run the checksum command.
Only unpack the archive if the check prints `OK`.

```sh
tar -xzf "$archive"
./bloodling --version
```

The Mac binary has an ad hoc signature and no Apple notarization. If macOS blocks it,
check that you trust the download and verified the checksum before running
`xattr -d com.apple.quarantine ./bloodling`. The binary declares macOS 15.0 as its
minimum. We tested it on Apple silicon running macOS 26.5.2 only.

Both Linux binaries require glibc 2.25 or later. We tested the beta.6 downloads on Ubuntu 20.04 (glibc 2.31).
The x86-64 download ran under emulation.

### Build from source

Install [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25), then run

```sh
git clone https://github.com/Mamdouh66/bloodling.git && cd bloodling
blood pkg fetch
blood build docling.cli.main -o bloodling --release
```

Run `./bloodling` from that directory or put the binary on your `PATH`.

## Use

Outputs go to the current folder unless `--output` names another one, and replace files of the same name. An input file is
never replaced: `bloodling notes.md` in the folder of `notes.md` is an error.

```sh
bloodling report.docx                       # writes report.md
bloodling folder/ --to md --to json --output out
bloodling slides.pptx --to html --output -  # to standard output
bloodling report.docx --to chunks           # one JSON object per piece of text, for search
bloodling report.docx --to chunks --chunks-tokenizer ./model   # pieces that fit a model's token limit
```

PDF files, scans and images (PNG, JPEG, TIFF, WebP, BMP, GIF) need models and two libraries, about 450 MB (420 MB on a Mac).
`bloodling models download` gets them once, with the `curl` command, which small Linux images often don't have. See
[docs/pdf.md](docs/pdf.md). On a Mac it then compiles the model that finds the parts of a page for the graphics processor,
which takes some seconds and another 330 MB on the disk. With `--device cpu` it leaves that out, and a conversion with
`--device cpu` does without the graphics processor.

`--fast` reads PDF files without the models, from their fonts, positions and drawn lines. Without pictures, 105 pages
take 0.6 seconds on one core. It suits articles and reports. It cannot read scans, and tables without lines, forms,
slides and cheat sheets come out [much worse](docs/pdf.md#the-fast-mode). All it needs is the PDFium library, 4 MB,
which `bloodling models download --fast` gets alone. With only PDFium there, all PDF files are read this way.

```sh
bloodling models download
bloodling report.pdf scan.png               # writes report.md and scan.md
bloodling report.pdf --page-range 1-10 --no-ocr
bloodling models download --fast             # only what --fast needs
bloodling reports/ --fast                   # without models
```

Folder searches count files with unrecognized extensions in the summary and leave them out, and also PDF files and images
if what they need is not there. A PDF file with the extension of another format is an error, even in a folder.

If the output folder is inside the input folder, the search skips that whole subfolder on later runs.
Use a separate output folder to keep the originals. With several inputs, a converter crash triggers a retry
of each file that was in progress. Files that crash again get an error. Use `--threads 1` to work on one file
at a time.

With `--output -` a single output is printed as it is. If there are several, each ends with a line end, and JSON documents
follow one another, which `jq` can read.

It converts files in parallel on all cores. `bloodling --help` lists the options. Their names are those of `docling`
where both have the option. The exit code is 0 if everything was converted, 1 if a file failed and 2 if the command itself
is wrong. A file that fails never stops the others, unless you ask for that with `--abort-on-error`.

The JSON is a `DoclingDocument`, so Python code can read it:

```python
from docling_core.types.doc import DoclingDocument
doc = DoclingDocument.load_from_json("report.json")
```

As a Blood library:

```blood
let doc = docling.convert(bytes, "report.docx", docling.detect("report.docx", bytes))?
let markdown = docling.markdown.write(doc, docling.markdown.Options {})?
let chunks = docling.chunk.split(doc)?
```

## Speed

### Office, web and text formats

The tables below show the original benchmark from beta.1 and beta.2. Beta.6 changes how folders, pictures,
LaTeX, patents and OpenDocument files are processed. We have not repeated the full benchmark for beta.6.

<!-- benchmark: written by bench/run.py -->
| Files per second | Docling | Bloodling | |
|---|---:|---:|---:|
| Mixed documents, all cores | 211 | 24,623 | 116x faster |
| DOCX, one core | 92.2 | 3,387 | 36x faster |
| PPTX, one core | 133 | 6,260 | 46x faster |
| XLSX, one core | 160 | 6,405 | 40x faster |
| HTML, one core | 126 | 22,903 | 181x faster |
| Markdown, one core | 262 | 48,552 | 185x faster |
| CSV, one core | 1,601 | 84,269 | 52x faster |
| AsciiDoc, one core | 544 | 54,721 | 100x faster |
| WebVTT, one core | 698 | 83,289 | 119x faster |
| EPUB, one core | 24.8 | 2,869 | 115x faster |
| JATS, one core | 26.2 | 2,597 | 99x faster |
| USPTO patents, one core | 8.23 | 906 | 110x faster |
| OpenDocument, one core | 8.36 | 1,855 | 221x faster |
| LaTeX, one core | 2.09 | 303 | 144x faster |
| 10,000 real files, all cores | 94.7 | 7,441 | 78x faster |

| Time, memory and size | Docling | Bloodling | |
|---|---:|---:|---:|
| Large DOCX file, one core | 8,197 ms | 21.0 ms | 390x faster |
| Large PPTX file, one core | 1,710 ms | 6.42 ms | 266x faster |
| Large XLSX file, one core | 8,175 ms | 88.2 ms | 92x faster |
| Large HTML file, one core | 8,991 ms | 36.4 ms | 247x faster |
| Large Markdown file, one core | 8,753 ms | 22.9 ms | 382x faster |
| Large CSV file, one core | 5,476 ms | 82.3 ms | 66x faster |
| 10,000 real files, wall time | 106 s | 1.34 s | 78x faster |
| Processor time for 1,000 real files | 48.2 s | 1.10 s | 43x faster |
| 10,000 real files, peak memory of all processes | 5,425 MB | 868 MB | 6x smaller |
| Cold start, one small DOCX | 1,101 ms | 2.90 ms | 380x faster |
| Peak memory, docx_list_resumed_numbering.docx | 195 MB | 4.90 MB | 39x smaller |
| Peak memory, long.docx | 495 MB | 47.3 MB | 10x smaller |
| Peak memory, big.xlsx | 1,731 MB | 82.0 MB | 21x smaller |
| Install size | 206 MB | 6.14 MB | 33x smaller |

<!-- end of benchmark -->

Measured on an Apple M4 Pro (10 fast and 4 slow cores, 48 GB, macOS) against docling-slim 2.159.2 on Python 3.12.13.
Times and memory are medians of 5 to 10 runs after a warm-up. Install size is measured once.
[bench/results.json](bench/results.json) has the lowest and highest run of each, and [bench/raw](bench/raw) every single
one. The commit they name is from before this repository was published with a single first commit. It has the code of
beta.1 and beta.2. beta.3 took 0.5% more time and 2% more memory than beta.2 on the same kinds of files. beta.4 ran as
many processor instructions as beta.3, to within 4% for every format and for the large files, and took the same memory.
Beta.5 ran as many as beta.4, to within about 1% for the four largest test files of each format.

What to know about these numbers:

- Both programs read the files and export Markdown with image placeholders. Warm runs keep the output in memory. Cold
  start and peak memory include writing a file.
- Only files with equal output are timed: the same Markdown, JSON, HTML and text, apart from embedded picture data and
  the table padding that depends on it.
- Docling runs through its Python API with one warm converter for each process and default options. On all cores it is
  a pool of 14 processes. A new Docling process needs almost a second to start, which is counted only in the cold start.
- The files are Docling's own test files, mostly small. The large ones are generated and regular. Your files will
  give other ratios.
- Rows with "real files" are one command over a folder of 10,000 files. They are the real documents described
  [below](#how-it-is-checked), some of them twice, without those where the two outputs differ. Both sides write Markdown
  files with embedded pictures. About 2% of the files are damaged and refused by both.
- Docling's work on these formats is Python code on top of native libraries such as lxml.

`bench/run.sh` measures everything again from a clean checkout and writes these tables. It takes about 20 minutes and 9 GB
of memory. The first time it also downloads Docling, its test files and the real documents, about 1.5 GB, and converts
the documents with Docling once.

### PDF files and scans

The timings and article scores in this section are for **beta.5**. Beta.6 changes how some table rows, divided
words and headings are read. See the [changelog](CHANGELOG.md) for the details.

<!-- pdf benchmark: written by bench/run.py -->
| | Docling | Docling, RapidOCR | Bloodling | Bloodling, RapidOCR | Bloodling `--fast` |
|---|---:|---:|---:|---:|---:|
| 20 PDF files, 105 pages | 27.8 s | – | 7.01 s | – | 0.17 s |
| Its memory, all processes | 4,259 MB | – | 2,612 MB | – | 56.9 MB |
| The same, with their pictures | 33.6 s | – | 7.15 s | – | 1.46 s |
| Its memory, all processes | 4,438 MB | – | 2,698 MB | – | 355 MB |
| Scan, 9 pages | 11.4 s | 33.6 s | 5.40 s | 6.77 s | – |
| Its memory, all processes | 3,679 MB | 5,758 MB | 1,890 MB | 3,893 MB | – |
| Cold start, one page | 4.02 s | – | 0.81 s | – | 0.05 s |
| Its memory, all processes | 2,288 MB | – | 524 MB | – | 6.18 MB |

<!-- end of pdf benchmark -->
The files are the PDFs of Docling's tests, and a paper drawn as a black and white scan with 200 dots per inch. The first
row is without pictures in the output (`--image-export-mode placeholder`). By default both programs write them, as in
the second row. Times and memory are medians of 3 runs on the same Mac, and of 5 for one page. Bloodling's times are
those of the whole command. For the cold start Docling's are, too. In the other rows it has loaded its models before,
and that is not counted.

The runs are pairs: one of Docling and directly after it those of Bloodling, or the other way round. The Mac had other
work. A pair counts only if all other programs together kept less than 2.5 of its 14 cores busy during each of its runs
(for a run under a second: from two seconds before it), and only on mains power without low power mode. For the five
pairs of one page, two of the three of the scan and the runs with `--threads` below only mains power is certain, because
the power mode was not recorded. The pairs come from different calm moments of a day.
[bench/raw/pdf.json](bench/raw/pdf.json) lists all of them, also those that didn't count.

In the table of beta.4 Docling took 15.8 seconds for the scan. Those times were taken on battery, where a Mac saves
power, so both programs were too slow there.

Both programs run the layout model on the graphics processor of the Mac, except that Bloodling takes the processor for a
single page. For the PDF files Bloodling needs a quarter less processor time than Docling. For the scan it needs about
half as much with RapidOCR, and a sixth more with the text recognition of macOS. `--threads 8` takes 21% more time for
the 20 files and 0.6 GB less memory, and `--threads 4` nearly twice the time and 1.2 GB less. We have not timed Linux,
where Bloodling runs all models on the processor.

How close is the text to what the authors published? We compared 58 articles with the XML of their publishers: 38 in
English from ten journals, and 20 in Chinese, French, German, Portuguese and Spanish. 100 would be the same.

| English / other languages | Docling | Bloodling | Bloodling `--fast` |
|---|---:|---:|---:|
| Text | 87.5 / 78.2 | 87.6 / 78.3 | 85.2 / 78.2 |
| Reading order | 87.9 / 87.1 | 88.0 / 87.2 | 86.4 / 87.3 |
| Headings of the article that are found | 80.5 / 84.3 | 80.9 / 84.3 | 75.9 / 71.9 |
| Headings found that are in the article | 81.1 / 66.2 | 80.6 / 66.0 | 82.2 / 62.4 |
| Headings with the right level | 33.0 / 58.2 | 74.9 / 60.7 | 77.6 / 39.5 |
| Grid of tables | 57.9 / 69.4 | 56.6 / 70.3 | 50.8 / 55.1 |
| Text in table cells | 46.4 / 35.0 | 42.7 / 34.7 | 27.8 / 23.0 |
| Text of 38 / 14 scanned pages | 98.7 / 98.8 | 99.1 / 98.8 | as without it |

- **Text and scans** are as good as Docling's, not better.
- **Headings** in English articles have the right level much more often. Docling gives nearly all of them the same one.
- **Tables** in English articles are a little worse than Docling's: in some of them Bloodling merges or splits rows.
- **`--fast`** finds fewer headings and much less of the tables.

The rule for choosing the articles was written down before we downloaded any of them, and an agent that had not worked on the
program scored them once. Where all programs score low, much of it is the comparison: it often counts the front page and the
list of references as mistakes. [The report](tests/compat/pdf/fresh.md#what-came-out) has every journal and language, and
what went wrong. In the check of beta.4, with articles of six other journals, the text was 1.4 points better than Docling's.

Other files can turn out differently, above all with `--fast`: where Docling finds 32 tables in five invoices, it finds 9.

## What works

| Format | Files |
|---|---|
| PDF, scans and images, with [models](docs/models.md) | `.pdf` `.png` `.jpg` `.tif` `.webp` `.bmp` `.gif` |
| Word, PowerPoint, Excel | `.docx` `.pptx` `.xlsx` and their macro and template variants |
| OpenDocument | `.odt` `.ods` `.odp` |
| Web pages, EPUB | `.html` `.xhtml` `.mhtml` `.epub` |
| Text formats | `.md` `.adoc` `.csv` `.vtt` `.tex` |
| Articles and patents | JATS and USPTO XML, USPTO text |
| Mail and calendars | `.eml` `.msg` `.ics` |
| Other | Box notes, and DoclingDocument JSON, to export it again |
| Library only | EBCDIC data files, with a layout in JSON as for Docling |

Every format can be written as Markdown, HTML, JSON (DoclingDocument 1.13.0), plain text and chunks. Equations become
LaTeX in Markdown and MathML in HTML. Pictures are embedded. `--image-export-mode placeholder` leaves them out of
Markdown and HTML, and for PDF files and images also out of JSON, as in Docling.

Two chunkers: by structure, like docling-core's `HierarchicalChunker`, and by token count, like its `HybridChunker`,
with a tokenizer from a local file. `docling --to chunks` uses the second one by default. Here it is the first, unless you
give a tokenizer. See [docs/chunking.md](docs/chunking.md).

## What is missing

Not there at all:

- Audio and video.
- Options that need other models: picture descriptions, chart data, code and formula recognition.
- Old Office files (`.doc`, `.xls`, `.ppt`) and RTF files.
- XBRL, MediaWiki, DocLang, DCLX, METS GBS, AFP, Pages, Keynote and Numbers files.
- YAML, DocTags, DocLang, DCLX, split-page HTML, LaTeX and WebVTT as outputs, and Docling's web server, plugins and
  configuration.
- Downloads. Only `bloodling models download` opens a network connection. A picture that a web page links to becomes a
  placeholder, as in Docling by default.

Different from Docling, on purpose or for now:

- Figures of LaTeX papers that are PDF files have no image data, unless you build a small helper that uses PDFium. See
  [tools/pdfium](tools/pdfium/README.md).
- In documents, ICO, JPEG 2000, WMF and EMF pictures and rarer kinds of TIFF become a placeholder, and EXIF rotation is not
  applied. Image files that are converted themselves are turned as EXIF says, and nearly all kinds of TIFF are read. PNG
  data inside outputs has the same pixels but not the same bytes, because the compressors differ.
- Limits against hostile files. These are errors: an output over 1 GiB (`--max-output` changes that), more than 1,000
  nested HTML elements, more than 200 nested Markdown blocks, and a table grid with over a million more positions than
  cells. Docling has other limits.
- Pages without a declared encoding that are not UTF-8 are read as Windows-1252. Docling guesses.
- Inputs whose outputs would have the same name (`a.docx` and `a.html`, or `A.html`) get different ones (`a.docx.md`,
  `a.html.md`). Docling overwrites the first.
- Pages that are little more than a picture, such as a photo of a bill, have their text in Markdown, HTML, text and chunks. Docling
  leaves it out.

The full list, with rare cases, is in [docs/differences.md](docs/differences.md).

## How it is checked

Against docling-slim 2.159.2 and docling-core 2.110.0, with the scripts in [tests/compat](tests/compat):

- **Real documents that we had not seen before**: 7,225 files from the test data of Apache POI, Apache Tika, LibreOffice
  and three other projects. The first try gave the same Markdown and JSON as Docling for 97.6% of them. After fixing what they
  showed it is 99.8%. No file crashed it or took more than 210 MB of memory. See
  [docs/real-documents.md](docs/real-documents.md) for each format.
- **Folders**: 10,000 files, 500 of them damaged, unreadable or missing. Every good file gave the same output as alone,
  every bad one is named in the errors, and the exit code is 1. In another test the converter crashes on two files of a
  folder on purpose, and the others are still converted.
- **Endurance**: one command converted 552,000 files in nine minutes, 31,188 of them refused as damaged, with three
  threads. All 1,562,436 outputs were the same as in a short run. Memory was 553 MB at the start, for the list of files,
  and 392 MB at the end.
- **Docling's own expected outputs** match in 430 of 444 comparisons. The release itself misses the same 14 on this
  machine: some need LibreOffice, the others were not updated with the code.
- **What the release writes** matches in 644 of 644 comparisons. These cover 160 inputs with the options of
  Docling's tests. One page is tested twice, with and without local pictures. Three inputs have no stored outputs.
- **Default CLI options** give identical Markdown, JSON, HTML and text for 165 of 186 inputs both programs read.
  Ignoring embedded image bytes raises this to 177, and ignoring the resulting Markdown table padding gives 179.
  The remaining seven are LaTeX files with PDF figures.
- **Chunks** match for all 198 files. There are 5,467 hierarchical chunks and 154,923 hybrid chunks with
  all-MiniLM-L6-v2 across four token limits. At 32, 64, 256 and 512 tokens the counts are 121,783, 25,744, 4,843 and
  2,553. See [the comparison method](docs/chunking.md#local-checks).
- **JSON**: docling-core loads all 198 files and writes the same Markdown and HTML from them.
- **Equations**: the MathML is the same for 100,058 of 100,064, nearly all of them random. 21,412 are errors on both
  sides. Another 30 are left out, because they go over Python's recursion limit.
- **Generated files**: 3,573 of 3,599 files in fifteen formats match in all four outputs. They are made of unusual but
  mostly valid parts. Of the 26 others, 25 are OpenDocument files and one is a PPTX file.
- **Damaged input**: 122,400 damaged test files, 14,928 damaged real documents, and 3,040 damaged PDF files and images,
  640 of these with the models. Each one ended with an output or an error, and none crashed the program. Memory stayed
  below 2 GB, and with the models below 4 GB at `--threads 4`. The most was 3.7 GB, where one file took a PDFium process to
  its limit of 2 GB while the models were loaded.

The comparisons with Docling's expected outputs and with what the release writes ignore embedded image bytes and
normalize line endings. They compare JSON values without the schema version and round coordinates and confidence scores.
The stored Markdown fixtures for Markdown inputs also have trailing whitespace stripped. The second of the two uses the
PDFium helper.

## More

- [docs/pdf.md](docs/pdf.md): how PDF files, scans and images are read, their limits and scores
- [docs/models.md](docs/models.md): the models and libraries for them, with sizes, sources and licenses
- [docs/architecture.md](docs/architecture.md): how the code is laid out
- [docs/differences.md](docs/differences.md): known differences from Docling
- [docs/latex.md](docs/latex.md): limits of the LaTeX converter, and PDF figures
- [docs/blood-notes.md](docs/blood-notes.md): compiler problems we met
- [CHANGELOG.md](CHANGELOG.md)

MIT license, as Docling. The converters follow Docling's code, and parts follow or contain data from other projects:
see [NOTICE.md](NOTICE.md).
