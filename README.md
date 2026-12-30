# Bloodling

Converts PDF files, scans, office documents, web pages, papers and emails to Markdown, HTML, JSON or plain text. One 7 MB
program, no Python.

This is an unofficial rewrite of [Docling](https://github.com/docling-project/docling) in
[Blood](https://github.com/anomalyco/blood). It is not made or endorsed by the Docling project. The goal is the same
output as Docling, byte for byte, in much less time. It covers most of the formats that Docling reads without machine
learning. PDF files and images go through the same models as in Docling. There the output is close to Docling's but
[not the same](docs/pdf.md#scores), and the gain in time [is small](#pdf-files-and-scans).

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
archive="bloodling-0.1.0-beta.4-$platform.tar.gz"
url=https://github.com/Mamdouh66/bloodling/releases/download/v0.1.0-beta.4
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

Both Linux binaries require glibc 2.25 or later. We tested them on Fedora 26 (glibc 2.25)
and Ubuntu 20.04 (glibc 2.31). The x86-64 tests ran under emulation.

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
`bloodling models download` gets them once. See [docs/pdf.md](docs/pdf.md).

`--fast` reads PDF files without the models, from their fonts, positions and drawn lines. Without pictures, 105 pages
take 0.6 seconds on one core. It suits articles and reports. It cannot read scans, and tables without lines, forms,
slides and cheat sheets come out [much worse](docs/pdf.md#the-fast-mode). It still needs the PDFium library, which
`bloodling models download` gets only together with the models. With only PDFium there, all PDF files are read this way.

```sh
bloodling models download
bloodling report.pdf scan.png               # writes report.md and scan.md
bloodling report.pdf --page-range 1-10 --no-ocr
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
beta.1 and beta.2. beta.3 took 0.5% more time and 2% more memory than beta.2 on the same kinds of files. This version
runs as many processor instructions as beta.3, to within 4% for every format and for the large files, and takes the same
memory. The program has grown from 6.1 to 7.2 MB.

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

<!-- pdf benchmark: written by bench/run.py -->
| | Docling | Docling, RapidOCR | Bloodling | Bloodling, RapidOCR | Bloodling `--fast` |
|---|---:|---:|---:|---:|---:|
| 20 PDF files, 105 pages | 28.3 s | – | 19.3 s | – | 0.14 s |
| Its memory, all processes | 4,337 MB | – | 3,011 MB | – | 51.6 MB |
| Scan, 9 pages | 15.8 s | 34.1 s | 8.76 s | 17.7 s | – |
| Its memory, all processes | 3,785 MB | 6,446 MB | 1,729 MB | 3,931 MB | – |
| Cold start, one page | 4.06 s | – | 0.84 s | – | 0.04 s |
| Its memory, all processes | 2,291 MB | – | 531 MB | – | 6.70 MB |

<!-- end of pdf benchmark -->
The files are the PDFs of Docling's tests, and a paper drawn as a black and white scan with 200 dots per inch. Neither
program writes pictures here. By default Bloodling writes them, and then the 20 files take 21 seconds, or 4.4 seconds
with `--fast`, nearly all of it for one file with large pictures. `--image-export-mode placeholder` leaves them out.
Times and memory are medians of 3 to 5 runs on the same Mac. Bloodling's times are those of the whole command. For the
cold start Docling's are, too. For the 20 files and the scan it has loaded its models before, and that is not counted.

The Mac had other work. A run counts only if all other programs together kept less than 2.5 of its 14 cores busy, just
before and during the run. [bench/raw/pdf.json](bench/raw/pdf.json) lists the runs, also those that didn't count.

On a Mac, Docling runs its layout model on the graphics processor and Bloodling on the processor. So Bloodling is done
sooner, but needs twice the processor time for the PDF files and 1.5 times as much for the scan. `--threads 8` takes 0.8
GB less memory and 15% more time, and `--threads 4` 1.7 GB less and nearly twice the time. We have not timed Linux.

How close is the text to what the authors published? We compared the PDFs of 30 journal articles with the XML of their
publishers. 100 would be the same.

| 30 articles | Docling | Bloodling | Bloodling `--fast` |
|---|---:|---:|---:|
| Text | 93.8 | 95.2 | 96.7 |
| Reading order | 93.0 | 94.3 | 96.0 |
| Headings of the article that are found | 95.5 | 95.1 | 92.6 |
| Headings found that are in the article | 86.4 | 96.3 | 97.6 |
| Headings with the right level | 58.0 | 93.8 | 94.7 |
| List items (7 articles) | 55.6 | 65.4 | 68.8 |
| Grid of tables (18 articles) | 79.1 | 80.2 | 81.9 |
| Text in table cells (18 articles) | 65.4 | 66.7 | 65.9 |

| 52 scans of 20 article pages | Docling | Docling with RapidOCR | Bloodling | Bloodling with RapidOCR |
|---|---:|---:|---:|---:|
| Text | 96.8 | 89.9 | 99.3 | 98.7 |
| Words, in any order | 98.5 | 98.6 | 98.5 | 98.6 |
| Reading order | 96.7 | 92.7 | 97.9 | 97.9 |

These articles and scans were held back while we worked. Nobody looked at their results until the program was finished, and
it was scored on them once. The 30 articles that we did work with have [similar
scores](docs/pdf.md#against-the-publishers-text). For tables the differences are too small to say which program is better.

They are English articles of six journals, and other files can turn out differently. `--fast` is much worse on many of them:
where Docling finds 32 tables in five invoices, it finds 9.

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
  below 2 GB, and with the models below 2.5 GB at `--threads 4`.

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
