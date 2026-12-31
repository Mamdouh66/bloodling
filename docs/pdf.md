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
| `file`, `wire` | the other side: starts the readers and asks them for pages and pixels | |
| `pace` | the time that a file has | |
| `pipe` | sends questions to a helper process and takes the answers, with a time limit | |
| `cells`, `heights` | words and lines from characters, and how high they are | docling-parse 7.29 |
| `clusters` | gives lines to regions and settles overlaps | `layout_postprocessor.py` |
| `tables` | the words for the table model, the text of its cells, pictures in cells | `table_structure_model.py`, `base_table_model.py`, `readingorder_model.py` |
| `areas`, `ocr` | the parts of a page that need OCR, and its text beside that of the file | `base_ocr_model.py` |
| `turn` | turns pages that were scanned on their side or upside down | |
| `prose` | joins lines to texts, finds list markers | `page_assemble_model.py`, `text_normalization.py`, `list_marker_processor.py` |
| `order` | [reading order](#reading-order) | |
| `separators` | drawn lines that divide a page | `reading_order_rb.py` |
| `draft`, `document` | captions, footnotes, merged paragraphs, and the document | `readingorder_model.py` |
| `legible` | finds pages whose text is in their pictures | |
| `guess` | the [fast mode](#the-fast-mode): regions from the place and the font of the text, without models | |
| `strips`, `heads`, `floats`, `grid` | its paragraphs, its headings, its tables and figures, and the cells of a table from words and lines | |

`src/image/` turns image files into pages: `scan` has the color, the orientation and the size of a page, `sheets` and `fax`
read TIFF files, and `resample` makes images smaller or larger with the same pixels as Pillow 13.

The models for layout, tables and text recognition are in `src/models/`. [models.md](models.md) tells where they and PDFium come from.

## With and without models

`bloodling models download` gets PDFium and the models, and with `--fast` only PDFium. What is there decides what happens:

| There is | PDF file | Image |
|---|---|---|
| PDFium and the models | the full mode | the full mode |
| only PDFium | the fast mode, with a note on standard error | an error |
| neither | an error | an error |

`--fast` chooses the fast mode for PDF files also when the models are there. Images still use the full mode.

In a folder, files that would be an error for this reason are left out, and the summary counts them.

`--artifacts-path DIR` names another folder for this run. `BLOODLING_PDFIUM` names another PDFium library, for example one
that you built. It is not checked against a sum. Nothing is looked for, loaded or started before a PDF file or an image arrives.

## The reader process

Bloodling starts itself again for each PDF file or image, with `--bloodling-pdf-reader`, and only this process loads
PDFium. The reasons:

- PDFium is C++ that reads files from anywhere. If it crashes, hangs or takes too much memory, one file fails. The
  other files go on, and so do models that are already loaded.
- PDFium has one global state and is not made for several threads. With several processes, several files can still be
  read at the same time, and several pages of one file.

A file starts with one reader and gets another one for each 80 milliseconds that it takes, as long as its pages wait.
In a folder this begins when all files have started. `--threads` limits the readers of all files together. One file has at
most eight, which together have no more than 256 MB of copies of it in memory. So most files keep one, and a file with large
pictures gets more. The output is the same with any number of them.

The document and its password go through standard input. The process gets nothing from the environment. The converter doesn't
trust the answers: it checks every length, position and size, and an answer with anything after its end is an error.

A helper process ends when the process that started it is gone, however that ended. It looks five times a second, also
while a library is at work. `tests/compat/pdf/processes.py` checks this, and `hostile.py` next to it damages files in many
ways.

With `--pdf-password` other users of the computer can see the password in the list of processes, in the command as you
typed it. The processes that Bloodling starts itself get it through a pipe.

## The model processes

The models run in processes of their own, which all files of a run share. On a Mac one of them has only the layout model, which
runs [on the graphics processor](models.md#the-graphics-processor-of-a-mac). Of the others there is one for every four threads that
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

On a Mac with Apple silicon a model process needs about 330 MB for the layout and 660 MB from the first table on. For the scans
we measured it was 0.6 GB with the text recognition of macOS, and up to 1.4 GB with RapidOCR. On a Mac with 14 cores and 48 GB
there are three. All processes together then take 2.6 GB for the 20 PDF files of Docling's tests, 2.0 GB with `--threads 8` and
1.5 GB with `--threads 4`. The system may count up to 150 MB more for the
weights of the models, which are not copied but read from their files. The reader and the converter together stay below 200 MB
for ordinary pages. They take 500 MB or more for an image without a resolution, such as a photo, because its page image has
nearly 40 million pixels then.

| Limit | Value |
|---|---|
| Pages at once | 10,000. For a longer file the error names `--page-range` |
| Time for a file | none. `--document-timeout SECONDS` sets one |
| Time for one answer | 60 seconds for the reader, 10 minutes for a model |
| Size of one answer | 512 MB |
| Memory of a reader | 2 GB and twice the size of the file |
| Characters and objects of a page | 2 million and 1 million, the rest is ignored |
| Positions on a page | 10 million points. What is further away is left out |
| Pixels of an image file | 67 million for each page |
| Pixels of a page image | 40 million. A larger page gets a smaller scale |
| Lines of a page | 20 million points together. With more the image has 72 dots per inch, which takes PDFium a third of the time |

`--document-timeout` works as in Docling: when the time is over, the output has the pages that are ready, and a warning
tells how many of how many. The exit code is still 0. Without a single page the file is an error. In a folder the time
in which all pages of a file wait for other files does not count. In the fast mode the text of all pages comes first. If
time runs out for the pictures after that, the warning says so.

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

Drawing once at 216 dpi and shrinking the result changes the layout even when the image has the right size.
On the nine pages of `2206.01062.pdf` in Docling's tests, the separate drawing gave 289 candidate regions.
After shrinking with a box filter, 31 of those had no match and 28 new ones appeared. We paired regions of
the same kind once each, where the intersection covered at least 95 % of the union, before grouping the text.

## Tables

TableFormer finds the rows, the columns and the cells, and the words of the page fill them. `--table-mode fast` uses a
smaller model. As in Docling, a table that the model can make nothing of keeps its text as paragraphs.

For a simple table with a line drawn between each pair of rows, the lines can correct a missing or extra row.
The correction needs at least two separators across the full width of the text. Every row must have a single line of
text with something in each column. If a separator cuts a word, a cell spans rows or columns, or a word has no cell,
the model's rows stay as they are.

TableFormer reads the structure one tag at a time. It computes the keys and values for the picture once per
table. Each decoder layer keeps the keys and values for earlier tags and adds only the new pair at each step.
The boxes of up to four cells go through the model together. Tables on different pages can run in parallel.

## Reading order

Docling links each part of a page to its neighbours and follows the links. One box that is a little too wide is enough
to send it into the wrong column. The boxes of OCR lines often are. Here the order has two rules (`order.blood`):

- A part comes after the parts above it in its column. A drawn line across the page counts as a part.
- If nothing stands beside the topmost part that is left, it is next. Otherwise the leftmost part is.

A heading counts together with the text below it, and the caption of a table with its table. OCR lines don't make a
region larger than the layout model saw it.

We compared the text of 52 scans of article pages and of 30 articles as PDF files with that of the publisher. The scores
are those of [the comparison](../tests/compat/pdf/sources.md), from 0 to 100.

| | Text | Order |
|---|---|---|
| Scans, with Docling's rules and RapidOCR | 91.8 | 95.0 |
| Scans, with the rules above and RapidOCR | 99.5 | 99.2 |
| Articles, with Docling's rules | 92.4 | 91.9 |
| Articles, with the rules above | 93.4 | 92.7 |

No scan and no article got worse. Some of the gain in the articles comes from a sidebar on the first page. It now stands
before the text, and not between its first and its second page.

In 111 other PDF files and images the order of 98 of 714 pages changed. We looked at about half of them. Letters, reports,
slides and papers were better or as good. In forms and invoices the names of all fields can now come before their values,
where Docling had some of them in pairs. Columns are read from left to right also on pages in Arabic or Persian, as in Docling.

## Headings

Docling gives nearly all headings of a PDF file the same level. Here they have levels, with and without models
(`heads.blood`):

- A heading that starts with a number such as `2.1` has the level of that number.
- For all others the look decides: size, weight, capitals, slant and font. A look is one level below the look that it most
  often stands under in this document. A look that only one heading has, like that of a title, is above no other.
- When the layout model identifies two or more titles on the same page, their fonts do not set the levels of the
  sections below them. This can happen when the title appears in two languages.
- Text from OCR has no font. Without a number such headings are on the first level.

There are five levels, so that Markdown never has more than six `#`.

The layout model takes the names of parts of a figure for headings, such as `a. Picture of a table:`. If one that starts
with a small letter stands right above a picture or a table, it is a paragraph here.

## Images

PNG, JPEG, TIFF, WebP, BMP and GIF files are read. `tests/compat/pdf/scans.py` compares the pixels and the size of pages
with Docling's: all 297 page images of 99 generated pages are the same, among them fax compression, tiles, 16 bits and CMYK
in TIFF files, and all eight orientations of a camera. `tiffs.py` next to it goes through 19,000 combinations of what a TIFF
file can say about its colors, samples and compression. Each one gives the pixels of Docling or an error. Docling reads some
that are an error here: compressed with JPEG and with an alpha value, a palette or CMYK, YCbCr without JPEG, and numbers
below zero.

A page has the size in the file's resolution. Without one, a pixel is a point.

## Text recognition (OCR)

On a Mac the system reads the text, and elsewhere RapidOCR, see [models.md](models.md#text-recognition-on-a-mac). As in
Docling, only some parts of a PDF page go through it:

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
| `--ocr-lang LANG` | the language, see [models.md](models.md#languages) |
| `--ocr-engine` | `ocrmac` is the text recognition of macOS, and `rapidocr` works everywhere. `auto` takes `ocrmac` on a Mac |

OCR takes most of the time of a scan. On a Mac with Apple silicon, two pages with two columns of small print took 6
seconds with RapidOCR and 0.7 without OCR. For the [scan of nine pages](../README.md#pdf-files-and-scans) macOS took
half as long as RapidOCR.

## Turned pages

A page can be scanned upside down or on its side. OCR reads its lines, but Docling then has them in the wrong order, and the
models for layout and tables see a turned page. Here such a page is turned first, if both are true:

- The file has no text for the page itself, or `--force-ocr` ignores it.
- At least 90 % of the characters that OCR reads run in the same other direction, and there are at least 20 of them.

It then goes through layout and OCR a second time, so it takes up to twice as long. Upright pages take no more time. The
places in the JSON, the size of the page and the pictures are those of the page in the file, as in Docling.

We turned eight pages of PDF files by 90, 180 and 270 degrees, among them pages with two columns and with tables. The 21
images of seven pages have the text, the tables and the boxes of the upright page, apart from four characters. The eighth is
in Korean, which needs `--ocr-lang` with RapidOCR: without it too little can be read to see the direction. With the text
recognition of macOS we turned nine scans, and all 27 images have at least 99.8 % of the text of the upright page.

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

On a page with a caption, or with a heading if it is no scan, the pictures are the figures of an article. If the only text
that is missing in the file is in such figures, it is read only for `--to json` and `--to chunks`, and after everything else
on the page. So the other outputs are the same whichever formats you ask for, and labels at the edge of a figure don't get
into the text beside it. A table in a figure is always read.

`--to chunks` has this text too. The JSON is the same as Docling's: the lines are children of the picture. It does not
tell that they were in the other outputs, so converting the JSON to Markdown leaves them out again.

We looked at every page that this changes. It changes none in the 20 PDF files of Docling's tests and none in the papers
among 78 other PDF files. In those it adds the text of about 40 slides in two files, the first and the last page of a
report, and two pages with other text that the model takes for a picture. One of these two has a chart, whose labels come
with the text. Of 61 pages that we drew as pictures, it adds text on two slides and a cheat sheet.

The lines keep the order of the file, or that of text recognition, which goes from row to row. So columns beside each other
in a photo are mixed line by line. The rules for the reading order would keep columns together, but they pull the rows of
tables apart.

## Invisible text

A PDF file can have text that paints nothing. That is how the text of a searchable scan lies on its image. Some articles have
the notes of the publisher to the author in the same form, such as "AU: Please confirm that all heading levels are
represented correctly". Such text is left out if all of this is true:

- It is less than half of the text of its page.
- Neither it nor the invisible text next to it lies on an image or a drawing. Straight lines don't count.
- No text of the page is a clip path, which something else can show through.

In doubt it stays, with and without models. 4 of 134 open PDF files had such notes, all from PLOS. We made 48 searchable
scans with Tesseract, also with the image cut into strips and tiles, with a stamp on it, and between ordinary pages. The
output was the same with and without this rule for all of them.

## The fast mode

`--fast` reads a PDF file without any model. It looks for prose first: wide lines in the font of most of the text. What lies
between prose, captions and drawn lines is a table, a figure or small print.

- Headings are short blocks that are larger or bolder than most text, or in another font than the text below them.
- Tables need drawn lines. Rows and columns come from the lines and from how the words are aligned. Cells can span columns
  and rows.
- Text inside a figure stays out of the paragraphs. That includes small text less than four lines away from it, such as an
  address above it.
- Lines at the top or bottom that several pages share become page headers and footers.
- Pages whose text runs up or down are turned.

Everything after the regions is the same code as with models. These files come out badly:

- Pages with hardly any readable text: scans, also with a stamp or a page number on them, and pages whose font does not say
  what its characters are. If all pages are like that, the file is an error that names the full mode. Otherwise the output
  has what can be read, and a warning names the pages.
- Tables without lines come out as paragraphs. In tables with few lines, rows can be split or joined.
- Tax forms, slides and cheat sheets with many small boxes keep their text, but often in the wrong groups.
- Formulas and program code are plain text.

On articles of journals its text is nearly [as good as that of the full mode](#against-the-publishers-text). It finds fewer
headings and less of the tables. On the articles of six journals that we worked with it was better in most scores, because the
lines of their tables are drawn and their headings are set in bold. This did not hold for articles of other journals.

## Differences from Docling

- The JSON has no images of whole pages.
- On a Mac, OCR finds out the language of the text. Docling reads all of it as English, unless you pass `--ocr-lang`.
- Markdown, HTML, text and chunks have the [text in pictures](#text-in-pictures) if a page has little else.
- The [reading order](#reading-order) has other rules.
- [Headings](#headings) have levels.
- A table or a picture between two list items ends the list. In Docling the items after it come before it.
- A caption finds its picture or table also if there is text on the edge of the picture in between, such as a label.
- [Notes that no reader shows](#invisible-text) are left out.
- A link on its own next to a figure or a table, as some journals print it, does not go into the paragraph that runs around
  them. In Docling it does, and the paragraph ends there.
- Pages that were scanned on their side or upside down [are turned](#turned-pages) before the models see them. Docling has an
  option for that, `detect_orientation`, which is off.
- Where two parts for OCR overlap, Docling can have a line twice, or once more cut off. Here it is there once.
- Only the first picture of an animated GIF, WebP or PNG file is a page. In Docling each one is.
- Docling reads images up to 179 million pixels. The limit here is 67 million.
- Pillow gives noise or an error for some uncompressed TIFF files with a plane for each color. Here they are read.
- A turned TIFF page whose resolution differs in width and height keeps its proportions. In Docling it is stretched.
- With RapidOCR, `--ocr-lang` takes several languages only if one model reads them all. Docling uses the first one and warns.
- At the end of a line, the full mode treats a typographic hyphen (U+2010) or a nonbreaking one (U+2011) like a
  plain hyphen when deciding whether to join a divided word. Inside a line it keeps the original character.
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
| 2203.01017v2 | 100 | 100 | 98 | 98 | 97 | 96 | 100 |
| 2206.01062 | 97 | 98 | 100 | 100 | 100 | 100 | 100 |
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
| right_to_left_02 | 93 | 84 | - | - | - | - | - |
| right_to_left_03 | 99 | 92 | 25 | 0 | 100 | 6 | 100 |
| table_misidentified_as_form | 85 | 86 | 100 | 100 | 100 | 100 | 100 |
| table_mislabeled_as_picture | 60 | 77 | - | 33 | 24 | 0 | - |
| **mean, full mode** | 95 | 95 | 95 | 76 | 92 | 75 | 100 |
| mean, fast mode | 81 | 85 | 62 | 50 | 50 | 31 | 61 |
| mean, Docling itself | 98 | 97 | 89 | 90 | 99 | 95 | 100 |

The published results have Docling's [reading order](#reading-order), so another one costs points here even where it is right.
The score for headings compares their text, but not their levels, because Docling gives all of them the same one.

The low scores have these reasons:

- `table_mislabeled_as_picture`: a table is missing. Its score is 0.498 with our page image and 0.512 with
  Docling's. In front of most list items Docling prints one more control character, which nobody sees on the page.
- `right_to_left_03`: in the cells of the table, Docling puts the words of a line in the wrong order. In the headings it
  has spaces inside of words and beside hyphens.
- `redp5110_sampled`: Docling prints `SM590000`, the name of a glyph, for the marks of its lists, which are triangles. In
  the table of contents our table is 0.2 points wider on the left. The table model then mixes up three rows. Docling's
  table has two rows that hold only a dot.

### Against the publisher's text

Docling's output is not the truth. So we compare with the XML of the publishers, too.

**The check of beta.5** took 58 articles of ten other journals and in five other languages than English. The tables are in the
[README](../README.md#pdf-files-and-scans), and the rule, every group and the reasons in
[tests/compat/pdf/fresh.md](../tests/compat/pdf/fresh.md). The text of the full mode is as good as Docling's: the difference is
+0.1 points for English articles, and the middle 95 % of new samples go from -0.4 to +0.6. Headings with their level are 31 to
53 points better in English. In the other languages that is not sure. The grid of English tables is 0.2 to 2.8 points worse. The
fast mode finds 1 to 9 points fewer headings of the English articles than the full mode, and 2 to 29 points less of the
text in tables. beta.4 has the same scores as beta.5, except for 0.1 points or less in the text of four articles.

**The check of beta.4**, below, had better results. We took 60 articles of six journals, ten from each, with an open license
and the XML of the publisher: Journal of Open Source Software, Journal of Open Source Education, PLOS ONE, PLOS Computational
Biology, BMC Public Health and Journal of Medical Case Reports. 30 of them, the open ones, were in view while we worked. The
other 30 were held back. When the code was final, an agent that had not worked on it converted and scored them once. All
programs ran with their default options, Docling 2.159.2 on macOS 26.5.2.

| Open / held articles | Docling | Bloodling | Bloodling `--fast` |
|---|---:|---:|---:|
| Text | 92.5 / 93.8 | 93.4 / 95.2 | 95.4 / 96.7 |
| Words, in any order | 95.2 / 95.7 | 95.7 / 96.5 | 96.6 / 97.4 |
| Order | 91.9 / 93.0 | 92.7 / 94.3 | 94.5 / 96.0 |
| Headings of the article that are found | 94.8 / 95.5 | 93.4 / 95.1 | 92.7 / 92.6 |
| Headings found that are in the article | 88.1 / 86.4 | 95.4 / 96.3 | 98.0 / 97.6 |
| Headings with the right level | 56.5 / 58.0 | 94.2 / 93.8 | 95.0 / 94.7 |
| List items, 12 / 7 articles | 61.5 / 55.6 | 64.6 / 65.4 | 72.0 / 68.8 |
| Grid of tables, 20 / 18 articles | 75.7 / 79.1 | 76.4 / 80.2 | 89.1 / 81.9 |
| Text in table cells, 20 / 18 articles | 66.0 / 65.4 | 66.8 / 66.7 | 79.8 / 65.9 |

| Open / held scans, 52 each | Docling | Docling with RapidOCR | Bloodling | Bloodling with RapidOCR |
|---|---:|---:|---:|---:|
| Text | 98.9 / 96.8 | 93.0 / 89.9 | 99.6 / 99.3 | 99.5 / 98.7 |
| Words, in any order | 99.0 / 98.5 | 99.3 / 98.6 | 98.9 / 98.5 | 99.4 / 98.6 |
| Order | 98.4 / 96.7 | 95.5 / 92.7 | 98.8 / 97.9 | 99.2 / 97.9 |

- **Text** is 100 minus the share of characters that would have to change to get the publisher's text. It counts from the
  first heading to the end of the text, without captions, footnotes and tables. For some articles the comparison starts too
  early, which costs all programs about the same.
- **Order** is the longest sequence of words that both have in common.
- **Headings** and **list items** must have the same text.
- **Grid** compares the size of a table, its merged cells and which cells are neighbors.
- Lists and tables count only for articles that have them. In six of the held articles without lists Docling finds some, and
  the fast mode in one. Docling and the full mode find a table in one article that has none.

How sure is this? For both checks we drew new samples of the articles, over and over, and looked at the middle 95 % of the
results. In the check of beta.4 the full mode is better than Docling by 0.4 to 2.5 points for text, 0.2 to 2.5 for order, 26 to
46 for headings with their level, and 2 to 21 for list items. For tables and for headings that are found, the results go both
ways or are equal. The fast mode is better by 1.5 to 4.3 points for text and finds 1 to 5 points fewer headings. Its lead for
tables on the open articles did not show again on the held ones. On held scans the full mode is better by 0.2 to 5.4 points for
text and by 0 to 2.9 for order.

What neither check shows: other kinds of documents. For 78 more PDF files that we held back for beta.4, such as invoices,
forms, slides and papers, there is only Docling's output to compare with, without OCR. The text of the full mode agrees with
it by 83 of 100, that of the fast mode by 60. Where Docling finds 32 tables in five invoices, the fast mode
finds 9, and 10 instead of 32 in five files made of tables. It refuses 8 of the 78 files, and the full mode refuses 1.

The scans are pages of 20 articles of each half, drawn with 200 and 300 dots per inch. Six of the pages are there again,
turned by a degree and with noise. [tests/compat/pdf/sources.md](../tests/compat/pdf/sources.md) has the list, the method and the commands.

### Replay

`tests/compat/pdf_replay.py` runs the steps after the layout model on what Docling recorded for ten pages. Five documents
are equal. In two only the boxes of OCR text differ, in one only the order, and in two both.
`tests/compat/pdf_cells.py` compares the words and lines with those of docling-parse: 99.2 % of 52,501 words are the same.
