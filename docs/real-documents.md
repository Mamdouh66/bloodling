# Real documents

Docling's own test files and generated ones say little about files that neither program has seen. This comparison uses
the test data of other projects: Apache POI, Apache Tika, LibreOffice, Readability, EPUBCheck and the Ruby mail library,
each at a fixed commit. Many of these files were attached to bug reports, so they are odder than an ordinary folder of
documents.

<!-- table: written by tests/compat/real/run.py report -->
| Format | Files | Docling converts | Equal at first sight | Equal now | | Only Docling converts | Only Bloodling converts |
|---|---:|---:|---:|---:|---:|---:|---:|
| Word | 2,547 | 2,474 | 2,452 | 2,474 | 100.0% | 0 | 37 |
| Excel | 991 | 932 | 923 | 928 | 99.5% | 2 | 17 |
| PowerPoint | 752 | 719 | 715 | 719 | 100.0% | 0 | 16 |
| HTML | 462 | 462 | 451 | 455 | 98.4% | 0 | 0 |
| EPUB | 24 | 16 | 15 | 16 | 100.0% | 0 | 5 |
| OpenDocument | 2,533 | 2,466 | 2,407 | 2,464 | 99.9% | 1 | 46 |
| Email (`.eml` and `.msg`) | 157 | 156 | 87 | 156 | 100.0% | 0 | 1 |
| **All** | 7,466 | 7,225 | 7,050 | 7,212 | 99.8% | 3 | 122 |
<!-- end of table -->

A file is equal if both its Markdown and its JSON are the same bytes as Docling 2.159.2 writes with default options.
Embedded image data is left out, because it depends on the PNG writer, and so is the padding of Markdown table columns
that contain such data.

"At first sight" is the first score, taken before anything was changed for these files. "Now" is
after fixing what they showed. The first number says more about files of yours that differ from all of these.

Files were chosen in two steps. A list of 1,781 files was
[frozen](../tests/compat/real/files.tsv) before the first comparison. Then all other files of these types in the same
projects were added, 5,685 more, also before anything was fixed. Files that Docling refuses are not in the percentage.
Most of them are damaged on purpose or encrypted.

What still differs, 13 files:

- 7 web pages that are not UTF-8 and declare no encoding, or a wrong one. Docling guesses the encoding, this program takes
  Windows-1252. Two of them, one Russian and one Arabic, are readable only in Docling's output. The other five are damaged
  files with a few wrong characters in both.
- 2 workbooks with a chart that Docling leaves out and this program keeps, and 1 old OpenDocument chart of that kind.
- 2 spreadsheets with cells outside Excel's limits, which this program refuses, and 1 workbook of the Excel 2007 beta, which
  Docling turns into an empty document.

No file crashed the program, hung, or took more than 2 GB of memory. In Docling a few files went over the limits of this
comparison, which are two minutes and 3 GB for one file.

## Do it again

```sh
.venv/bin/python tests/compat/real/run.py fetch            # the files, about 150 MB
.venv/bin/python tests/compat/real/run.py docling          # what Docling makes of them
.venv/bin/python tests/compat/real/run.py score --diff 20  # compare, and show the differences
```

With `--rest` each step takes the larger set. The files are not in this repository. Their projects and licenses are in
[sources.json](../tests/compat/real/sources.json).
