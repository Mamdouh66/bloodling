# PDF files, scans and images

`src/pdf/` reads PDF files and images in these steps:

    file -> a reader process, with PDFium for PDF files -> characters, bitmaps, lines, an image of the page
         -> layout model in a model process -> regions -> text recognition (OCR) -> table model -> cells
         -> reading order, captions, paragraphs -> Doc

An image is a page without any text in the file. A TIFF file can have several.

| File | What it does | Upstream code it follows |
|---|---|---|
| `pdfium`, `page`, `serve` | loads PDFium with `dlopen` and reads pages, in the reader process | |
| `show` | answers the same questions about an image, without PDFium | `image_backend.py` |
| `file`, `wire` | the other side: starts the reader and asks it for pages and pixels | |
| `pace` | the time that a file has | |
| `pipe` | sends questions to a helper process and takes the answers, with a time limit | |
| `cells`, `heights` | words and lines from characters, and how high they are | docling-parse 7.29 |
| `clusters` | gives lines to regions and settles overlaps | `layout_postprocessor.py` |
| `tables` | the words for the table model, the text of its cells, pictures in cells | `table_structure_model.py`, `base_table_model.py`, `readingorder_model.py` |
| `areas`, `ocr` | the parts of a page that need OCR, and its text beside that of the file | `base_ocr_model.py` |
| `turn` | turns pages that were scanned on their side or upside down | |
| `prose` | joins lines to texts, finds list markers | `page_assemble_model.py`, `text_normalization.py`, `list_marker_processor.py` |
| `order`, `separators` | reading order | `reading_order_rb.py` |
| `draft`, `document` | captions, footnotes, merged paragraphs, and the document | `readingorder_model.py` |
| `legible` | finds pages whose text is in their pictures | |
| `guess` | regions from the place and the font of the text: the simple mode | |

`src/image/` turns image files into pages: `scan` has the color, the orientation and the size of a page, `sheets` and `fax`
read TIFF files, and `resample` makes images smaller or larger with the same pixels as Pillow 13.

The models for layout, tables and text recognition are in `src/models/`. [models.md](models.md) tells where they and PDFium come from.

## With and without models

`bloodling models download` gets PDFium and the models. What is there decides what happens:

| There is | PDF file | Image |
|---|---|---|
| PDFium and the models | the full mode | the full mode |
| only PDFium | the simple mode, with a note on standard error | an error |
| neither | an error | an error |

In a folder, files that would be an error for this reason are left out, and the summary counts them.

`--artifacts-path DIR` names another folder for this run. `BLOODLING_PDFIUM` names another PDFium library, for example one
that you built. It is not checked against a sum. Nothing is looked for, loaded or started before a PDF file or an image arrives.

## The reader process

Bloodling starts itself again for each PDF file or image, with `--bloodling-pdf-reader`, and only this process loads
PDFium. The reasons:

- PDFium is C++ that reads files from anywhere. If it crashes, hangs or takes too much memory, one file fails. The
  other files go on, and so do models that are already loaded.
- PDFium has one global state and is not made for several threads. With one process for each file, several files can
  still be read at the same time.

The document and its password go through standard input. The environment of the process is empty. The converter doesn't
trust the answers: it checks every length, position and size, and an answer with anything after its end is an error.

A helper process ends when the process that started it is gone, however that ended. It looks five times a second, also
while a library is at work. `tests/compat/pdf/processes.py` checks this, and `hostile.py` next to it damages files in many
ways.

With `--pdf-password` other users of the computer can see the password in the list of processes, in the command as you
typed it. The processes that Bloodling starts itself get it through a pipe.

## The model processes

The models run in processes of their own, which all files of a run share. There is one for every four threads that
`--threads` allows, or for every four cores, but no more than one for each 8 GB of memory in the computer. Each starts only
when all others are busy. A file has one page more in work than there are such processes, so that PDFium draws the next page
while the models look at others. The pages come together in their order, and the output is the same as with one page at a
time.

- `--threads 1` reads one page after the other. So does a computer with one core.
- A page larger than A2 waits until it is the only one.
- If a model process ends without an answer beside others, its page gets a second chance alone, with a new process. The
  reason could be that all together needed too much memory. The program sees the memory of the computer and not the limit of
  a container, so in one with 2 GB this happens. The output is right, but `--threads 4` is faster there.
- If several pages fail, the error is the one of the first.

On a Mac with Apple silicon a model process needs about 330 MB for the layout, 660 MB from the first table on, and up to 1.2 GB with OCR for the scans we
measured. On a Mac with 14 cores and 48 GB there are three. All processes together then took up to 4.9 GB for the 20 PDF
files of Docling's tests, 3.6 GB with `--threads 8` and 2.0 GB with `--threads 4`. The system may count up to 150 MB more for the weights of the models, which are not copied but read from their
files. The reader and the converter together stay below 200 MB for ordinary pages. They take 500 MB or more for an image
without a resolution, such as a photo, because its page image has nearly 40 million pixels then.

| Limit | Value |
|---|---|
| Pages at once | 10,000. For a longer file the error names `--page-range` |
| Time for a file | none. `--document-timeout SECONDS` sets one |
| Time for one answer | 60 seconds for the reader, 10 minutes for a model |
| Size of one answer | 512 MB |
| Memory of the reader | 2 GB and twice the size of the file |
| Characters and objects of a page | 2 million and 1 million, the rest is ignored |
| Positions on a page | 10 million points. What is further away is left out |
| Pixels of an image file | 67 million for each page |
| Pixels of a page image | 40 million. A larger page gets a smaller scale |
| Lines of a page | 20 million points together. With more the image has 72 dots per inch, which takes PDFium a third of the time |

`--document-timeout` works as in Docling: when the time is over, the output has the pages that are ready, and a warning
tells how many of how many. The exit code is still 0. Without a single page the file is an error. In a folder the time
in which all pages of a file wait for other files does not count. In the simple mode the text of all pages comes first. If time runs out
for the pictures after that, the warning says so.

## Page images

PDFium draws a page up to three times, and twice more if it has to be [turned](#turned-pages). The layout
model gets a small image at 72 dots per inch, the size that Docling uses. OCR gets one at 216 dots per inch, and the table
model and the pictures one at 144, but only a page with something for them needs it.

Many scores of the layout model are close to the limit of 0.5, and small things in the image move them over it. Docling
draws pages with its own code, so PDFium draws the small image by Docling's rules: letters and boxes at their exact
places instead of whole pixels, no line thinner than a pixel, and dashed lines without gaps (`drawing.blood`).

With Docling's own image our layout model finds exactly the regions that Docling recorded, on all seven pages where we
have both. To measure the rest, we gave it Docling's image and ours for 176 pages of 76 other documents. 97.2 % of the
regions are the same. With PDFium's usual drawing it was 94.9 %.

## Tables

TableFormer finds the rows, the columns and the cells, and the words of the page fill them. `--table-mode fast` uses a
smaller model. As in Docling, a table that the model can make nothing of keeps its text as paragraphs.

## Images

PNG, JPEG, TIFF, WebP, BMP and GIF files are read. `tests/compat/pdf/scans.py` compares the pixels and the size of pages
with Docling's: all 297 page images of 99 generated pages are the same, among them fax compression, tiles, 16 bits and CMYK
in TIFF files, and all eight orientations of a camera. `tiffs.py` next to it goes through 19,000 combinations of what a TIFF
file can say about its colors, samples and compression. Each one gives the pixels of Docling or an error. Docling reads some
that are an error here: compressed with JPEG and with an alpha value, a palette or CMYK, YCbCr without JPEG, and numbers
below zero.

A page has the size in the file's resolution. Without one, a pixel is a point.

## Text recognition (OCR)

The recognition is that of RapidOCR, see [models.md](models.md#text-recognition). As in Docling, only some parts of a PDF
page go through it:

- a region of the layout model with a bitmap in it,
- a region without any text that can be seen. Many scans have an invisible text layer, which counts only where OCR finds
  nothing,
- a region with a drawing that is no line, no frame and no background. It can be a letter.

What the file says wins over OCR where both have text. For 171 of 176 pages of open PDF files these parts are the same as
those of Docling's own code. The others have form fields, a bitmap inside a pattern, or a drawing right at a limit.

| Option | |
|---|---|
| `--no-ocr` | leaves OCR out. It is faster, and pages without text in the file are empty |
| `--force-ocr` | reads whole pages and ignores the text in the file. It is for files whose text is wrong |
| `--ocr-lang LANG` | another script, see [models.md](models.md#languages) |
| `--ocr-engine` | `rapidocr` is the only one. `auto` means the same |

OCR takes most of the time of a scan. On a Mac with Apple silicon, two pages with two columns of small print took 6
seconds with OCR and 0.7 without.

## Turned pages

A page can be scanned upside down or on its side. OCR reads its lines, but Docling then has them in the wrong order, and the
models for layout and tables see a turned page. Here such a page is turned first, if both are true:

- The file has no text for the page itself, or `--force-ocr` ignores it.
- At least 90 % of the characters that OCR reads run in the same other direction, and there are at least 20 of them.

It then goes through layout and OCR a second time, so it takes up to twice as long. Upright pages take no more time. The
places in the JSON, the size of the page and the pictures are those of the page in the file, as in Docling.

We turned eight pages of PDF files by 90, 180 and 270 degrees, among them pages with two columns and with tables. The 21
images of seven pages have the text, the tables and the boxes of the upright page, apart from four characters. The eighth is
in Korean, which needs `--ocr-lang`: without it too little can be read to see the direction.

Pages with vertical Japanese or Chinese are turned too. Their columns then follow each other from right to left, as they
are read. Otherwise they come from left to right.

## Text in pictures

The layout model often takes a photo of a bill or a slide for one large picture. Docling's Markdown, HTML and text have no
text of pictures, so nothing of such a page is left. Here they have it after the picture, one paragraph for each line, if
all of this is true:

- More than half of the letters of the page are in pictures, page headers and footers apart, and at least 20 letters.
- The page has no caption, also not inside a picture. Pictures with a caption are the figures of a text.
- The page has no heading, unless it is a scan or an image file. The model takes some captions for headings.
- At least half of the lines in the pictures have a letter. In a chart most lines are the numbers of its axes.

`--to chunks` has this text too. The JSON is the same as Docling's: the lines are children of the picture. It does not
tell that they were in the other outputs, so converting the JSON to Markdown leaves them out again.

We looked at every page that this changes. It changes none in the 20 PDF files of Docling's tests and none in the papers
among 78 other PDF files. In those it adds the text of about 40 slides in two files, the first and the last page of a
report, and two pages with other text that the model takes for a picture. One of these two has a chart, whose labels come
with the text. Of 61 pages that we drew as pictures, it adds text on two slides and a cheat sheet.

The lines keep the order of the file, or that of text recognition, which goes from row to row. So columns beside each other
in a photo are mixed line by line. Docling's rules for the reading order would keep some columns together, but they pull
the rows of tables apart and put the titles of slides in the middle.

## The simple mode

Without models, `guess.blood` finds the regions. It knows the size and the weight of most of the text in the file.
Larger or bolder short blocks become headings, blocks that start with a marker list items. Lines at the top or bottom that
several pages share become page headers and footers. Everything after the regions is the same code as with models.

It has clear limits, and the program says on standard error that this mode was used:

- It finds no tables. Their text comes out as paragraphs, cell by cell.
- The text inside drawn figures, such as the axes of a chart, comes out as paragraphs. Bitmaps become pictures.
- All headings have the same level, as in Docling's default.

## Differences from Docling

- The JSON has no images of whole pages.
- OCR is always RapidOCR. Docling on a Mac uses the recognition of macOS, unless you pass `--ocr-engine rapidocr`.
- Markdown, HTML, text and chunks have the [text in pictures](#text-in-pictures) if a page has little else.
- Pages that were scanned on their side or upside down [are turned](#turned-pages) before the models see them. Docling has an
  option for that, `detect_orientation`, which is off.
- Where two parts for OCR overlap, Docling can have a line twice, or once more cut off. Here it is there once.
- Only the first picture of an animated GIF, WebP or PNG file is a page. In Docling each one is.
- Docling reads images up to 179 million pixels. The limit here is 67 million.
- Pillow gives noise or an error for some uncompressed TIFF files with a plane for each color. Here they are read.
- A turned TIFF page whose resolution differs in width and height keeps its proportions. In Docling it is stretched.
- `--ocr-lang` takes several languages only if one recognition model reads them all, as in `en,fr`. Docling uses the first
  one and warns.
- A soft hyphen at the end of a line joins the halves of the word. Docling keeps it in some texts, with a space after it.
- Where a font names a character only by its glyph, such as `SM590000`, Docling prints that name. Here it is the character
  that PDFium knows, or a replacement character.
- In a table cell whose text runs from right to left, the words are in reading order. In Docling they are in the order
  from left to right.
- Close decisions of the layout model can differ, see [above](#page-images).

## Scores

`tests/compat/pdf/run.py` compares conversions with Docling's published results for 18 of its test files.
[Its README](../tests/compat/pdf/README.md) tells how each score, from 0 to 100, is made. `-` stands for a file without
that part. These files were in view during the work, so other files can have worse results. The last line is Docling
2.159.2 on macOS, compared in the same way. It does not reach 100 either. Docling made the published results without OCR,
so all lines here are for `--no-ocr`. With OCR, tables that are bitmaps have cells and pictures have text, which the
published results don't have.

| File | Text | Order | Headings | Lists | Table cells | Text in cells | Pictures |
|---|---|---|---|---|---|---|---|
| 2203.01017v2 | 100 | 100 | 100 | 98 | 97 | 96 | 100 |
| 2206.01062 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| 2305.03393v1-pg9 | 100 | 100 | 100 | - | 100 | 100 | - |
| 2305.03393v1 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| acroform_sample | 89 | 91 | - | - | - | - | - |
| amt_handbook_sample | 100 | 100 | 100 | - | - | - | 100 |
| code_and_formula | 100 | 100 | 100 | - | - | - | - |
| elsevier-00 | 100 | 97 | 98 | 100 | 98 | 94 | 100 |
| multi_page | 100 | 100 | 100 | 100 | - | - | - |
| newspaper-00 | 99 | 100 | 100 | - | - | - | 100 |
| normal_4pages | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| picture_classification | 100 | 100 | 100 | - | - | - | 100 |
| redp5110_sampled | 99 | 99 | 100 | 31 | 97 | 51 | 100 |
| right_to_left_01 | 95 | 95 | 100 | - | - | - | - |
| right_to_left_02 | 94 | 85 | - | - | - | - | - |
| right_to_left_03 | 99 | 92 | 25 | 0 | 100 | 6 | 100 |
| table_misidentified_as_form | 95 | 98 | 100 | 100 | 100 | 100 | 100 |
| table_mislabeled_as_picture | 60 | 77 | - | 33 | 24 | 0 | - |
| **mean, full mode** | 96 | 96 | 95 | 76 | 92 | 75 | 100 |
| mean, simple mode | 72 | 79 | 58 | 38 | 0 | 0 | 40 |
| mean, Docling itself | 98 | 97 | 89 | 90 | 99 | 95 | 100 |

The low scores have these reasons:

- `table_mislabeled_as_picture`: a table is missing. Its score is 0.498 with our page image and 0.512 with
  Docling's. In front of most list items Docling prints one more control character, which nobody sees on the page.
- `right_to_left_03`: in the cells of the table, Docling puts the words of a line in the wrong order. In the headings it
  has spaces inside of words and beside hyphens.
- `redp5110_sampled`: Docling prints `SM590000`, the name of a glyph, for the marks of its lists, which are triangles. In
  the table of contents our table is 0.2 points wider on the left. The table model then mixes up three rows. Docling's
  table has two rows that hold only a dot.

### Against the publisher's text

Docling's output is not the truth. For the tables in the [README](../README.md#pdf-files-and-scans) we took 30 articles of
six journals, five from each, with an open license and the XML of the publisher: Journal of Open Source Software, Journal of
Open Source Education, PLOS ONE, PLOS Computational Biology, BMC Public Health and Journal of Medical Case Reports. Both
programs ran with their default options, Docling 2.159.2 on macOS.

- **Text** is 100 minus the share of characters that would have to change to get the publisher's text. It counts from the
  first heading to the end of the text, without captions, footnotes and tables. For eight articles the comparison starts too
  early, which costs both programs about three points.
- **Order** is the longest sequence of words that both have in common.
- **Headings** and **list items** must have the same text. With their level only 56 of 100 headings are right in both
  programs, because Docling gives nearly all headings of a file the same level.
- **Grid** compares the size of a table, its merged cells and which cells are neighbors.

The scans are pages of 20 of these articles, drawn with 200 and 300 dots per inch, some of them turned by a degree and with
noise. The scripts and the list of articles are not in this version. They will come with the next one.

### Replay

`tests/compat/pdf_replay.py` runs the steps after the layout model on what Docling recorded for ten pages. The regions,
the reading order and the document are equal on all ten. `tests/compat/pdf_cells.py` compares the words and lines with
those of docling-parse: 99.2 % of 52,501 words are the same.
