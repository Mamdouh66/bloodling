# Known differences from Docling

Compared with docling-slim 2.159.2 and docling-core 2.110.0. What is missing altogether is in the
[README](../README.md#what-is-missing).

## Outputs that differ

- **LaTeX, PDF figures.** Without the [PDFium helper](../tools/pdfium/README.md) such a figure is a picture without
  image data. This is the only difference in Docling's own test files.
- **LaTeX, damaged input.** A lone `$` in a macro argument, `\multicolumn` without its arguments, and a column
  specification that is not closed can give other text.
- **ODP, tables on slides.** Docling prints `-` for a list nested in an otherwise empty list item. Here it is left out.
- **ODS, invalid merged cells.** A covered cell that belongs to no merged range gives an extra empty table.
- **ODT, comments.** A comment inside a list in a table cell is attached to the list item. Docling puts it at the end of
  the document.
- **PDF.** The JSON has no images of whole pages. Docling puts one there for each page and prints it only in some
  formats. Pictures have their image data as in Docling. More is in [pdf.md](pdf.md#differences-from-docling).
- **PDF files and images on a Mac.** The layout model runs on the graphics processor, and on the processor where that is not
  possible, on Linux, and for a single page. The positions it gives then differ in the last digits. We converted 205 PDF
  files, scans and pictures in both ways. Markdown, HTML, text and chunks were the same for all of them. The JSON of 184
  was not: some positions in it differ, by at most 0.005 points. `--device cpu` always takes the processor.
- **Invisible notes in PDF files.** Some articles still have the notes of the publisher to the author in the file, as text that
  no reader shows. Docling prints them in the middle of the sentence. Here they are left out. The invisible text of a scan
  stays. More is in [pdf.md](pdf.md#invisible-text).
- **Pages that are pictures.** If most text of a page is in pictures, as in a photo of a bill, Markdown, HTML, text and
  chunks have it after the picture. Docling leaves it out. The JSON is the same. More is in [pdf.md](pdf.md#text-in-pictures).
- **Reading order of PDF files and images.** It has other rules than in Docling. On scans with two columns Docling often
  changes the column in the middle of the text. More is in [pdf.md](pdf.md#reading-order).
- **Scans and images.** Pages that lie on their side or upside down are turned before the models see them, so their text is in
  the right order. Of an animated GIF, WebP or PNG file only the first picture is a page. Where two parts of a page
  for text recognition overlap, a line is there once, and not twice as in Docling. On a Mac the language of the text is
  found out, where Docling takes it for English unless you name another. Images over 67 million pixels are
  refused. More is in [pdf.md](pdf.md#differences-from-docling).
- **PPTX.** A placeholder without an index that is not in a group gets its position from the layout. Docling uses the
  whole slide. This only shows in the JSON.
- **Pictures in documents.** PNG data has the same pixels but other bytes. ICO, JPEG 2000, WMF and EMF pictures become a
  placeholder, and so do rarer kinds of TIFF (tiles, 16 bits, CMYK, JPEG inside). EXIF rotation is not applied. Image
  files that are converted themselves are read [in another way](pdf.md#images).
- **XLSX, charts.** A chart that openpyxl cannot read, for example one with a reference to an external file but no id,
  is missing in Docling's output. Here it is kept.
- **DOCX.** List and heading levels stop at 64. A list number over one million is written in digits, whatever its format.
- **Text encodings.** Docling guesses the encoding of a page that is not UTF-8 and declares none, or a wrong one, from
  how often characters occur. Here such a page is read as Windows-1252, or as damaged UTF-8 if that does not fit.
- **ODF, old files.** Some files of early OpenOffice versions use `http://www.w3.org/2000/svg` as a namespace. Docling
  leaves out such a chart, and refuses a text document with it. Here both are read.

## Inputs that only one of the two reads

- Docling refuses some files that this program converts: notes in ODP slides, ODS cells with invalid dates or
  durations, PowerPoint placeholders of an unknown type, empty `.tex` files.
- Docling's `convert` also refuses EPUB and ODP files that it takes for an archive with several documents, for example
  an EPUB without a `mimetype` entry at the start. This program converts them.
- This program refuses more than 1,000 nested HTML elements, more than 200 nested Markdown blocks, spans that ask for
  more than a million extra table cells, documents with over 4 GiB of text, and files over 2 GiB.
- This program refuses spreadsheets with cells outside Excel's limits (row 1,048,576, column XFD) and workbooks in the
  format of the Excel 2007 beta. Docling reads the first and gives an empty document for the second.
- An output over 1 GiB is an error unless `--max-output` allows more.

## Memory on very large text

A document takes about 100 to 200 bytes for each paragraph or piece of formatted text, besides the text itself. A 6.5 MB
AsciiDoc file with 320,000 short paragraphs of nine formatted pieces each, exported to Markdown, JSON and HTML, needed
2.2 GB.

A run over many files keeps a list of them, about 0.9 kB for each: 580 MB for 688,000 files.

## Names of output files

If two inputs would write the same file, both keep their extension: `a.docx` and `a.html` become `a.docx.md` and
`a.html.md`. If that is not enough, they get a number. Docling overwrites the first file. Names that differ only in case
count as the same, on every system, because they are one file on most Macs.

An output never replaces any of the input files, also not through a link. Such a file is an error, and the others are
converted. This includes files that `--from` leaves out of a folder. So a second run of
`bloodling docs --from docx --output docs` refuses to replace the results of the first: use another output folder.

## Standard output

`--output -` does not exist in Docling. A single output is printed as it is. If there are several, each ends with a line
end. A JSON document that turns out to be over the size limit breaks off, with an error and exit code 1.
