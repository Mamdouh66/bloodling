# First comparison in simple mode

Bloodling `f03589cf35b2e2de0fd060fa0e2460040048fc44` used PDFium from
pypdfium2 5.16.1, placeholder images and no models. Docling 2.159.2 used
the [default pipeline and OCR settings](../README.md). The upstream PDFs
were visible during development. The [open list](../files.tsv) was frozen
at `b3c15ca` before these conversions. The held half has no scores.

## Agreement with a fresh Docling conversion

Percentages use the [scoring rules](../README.md#compare-a-conversion).
The JSON files link each input to every score, the number of character edits
and the outcome. They also give denominators and results by kind.

| Inputs | Pairs with output | All measured features equal | Text score | Prose equal after whitespace | Corpus CER | Mean file CER | Order |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Upstream PDFs](pdf-docling-simple.json) | 20/20 | 2 | 63.3 | 3/20 | 35.6 | 36.7 | 72.2 |
| [Open PDFs](open-docling-simple.json) | 73/78 | 1 | 60.8 | 1/77 | 27.4 | 32.2 | 66.8 |
| Open including images | 73/91 | 1 | 52.0 | 1/90 | 27.4 | 32.2 | 57.1 |

| Inputs | Heading precision | Recall | Level F1 | Lists | Grid | Table text | Pictures | Captions | Headers | Footers |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Upstream PDFs | 60.5 | 64.9 | 61.4 | 29.5 | 0 | 0 | 32.5 | 27.9 | 45.7 | 45.8 |
| Open PDFs | 58.1 | 57.5 | 52.7 | 44.5 | 0 | 0 | 56.5 | 43.1 | 16.9 | 31.3 |
| Open including images | 48.8 | 48.3 | 44.3 | 36.2 | 0 | 0 | 46.3 | 31.4 | 12.7 | 26.2 |

Every missing conversion gets zero in the score columns. CER requires paired
outputs. The 20 upstream PDFs had 96,812 edits over 272,213 characters.
The 73 open pairs had 416,645 edits over 1,520,386 characters. Of these
pairs 69 have a defined file CER. The other four have no reference prose.
One has no prose on either side, so prose equality is inapplicable.
The one open file equal on all measured features has six characters.

The 18 open files without a pair account for the following outcomes.

* Bloodling alone refused `poster.pdf`, `epson.pdf` and `masks.pdf` because
  there was no text layer. It also refused all 13 images. Docling had
  content for 11 images and empty results for `12.tif` and `779.tif`.
* Both refused `encrypted-40-bit-R3.pdf` without a password.
* Docling exceeded the five-minute per-file limit on `ERP-2024.pdf`.
  Bloodling returned 487 pages. This is a timeout, with no reference for
  assessing those pages. Neither converter had another one-sided refusal.

## Ten highest open prose error rates

Ranked by uncapped file CER where defined. Order is token sequence agreement
in percent. These are differences from Docling, which can also be wrong.
The first two invoices have distinct file hashes but the same visible prose.

| File | CER % | Order | Observed difference in simple mode |
|---|---:|---:|---|
| EN16931_Miete.pdf | 480.2 | 11.9 | Seven tables became prose. Found 28 headings against six. |
| EN16931_ElektronischeAdresse.pdf | 480.2 | 11.9 | Same seven missing grids and 1,820 prose edits as Miete. |
| XRECHNUNG_Einfach.pdf | 350.1 | 18.2 | Six grids became prose. Invoice number and date changed order. |
| EN16931_OEPNV.pdf | 330.7 | 21.1 | Seven missing grids and 30 headings against six. |
| EN16931_Einfach_DueDate.pdf | 306.3 | 19.1 | Six missing grids and 27 headings against five. |
| html_table_with_imgs_captions_and_colspan.pdf | 169.2 | 36.4 | The line Docling calls a page header appears in the body with the two captions. |
| qrCode.pdf | 131.1 | 45.7 | No pictures against six, no caption against one. QR example labels differ. |
| append-page-content-damaged.pdf | 94.5 | 5.9 | Classified 29 items as headers against five. Only 12 characters remained in prose. |
| sections.pdf | 88.7 | 47.5 | Found 11 headers against two. Landscape-page text runs into header and footer text. |
| ServerlessFirstSiliconSlopes.pdf | 73.0 | 58.3 | Found 149 headings against 74 and 66 pictures against 115. No captions against 19. |

Three more open tables are important even without a file CER.
`table_with_no_headers_nor_horizontal_lines.pdf`, `table_with_images.pdf`
and `html_table_line_separators.pdf` had one table each in Docling.
Simple mode put 117, 116 and 23 characters respectively into body prose.
All three got zero for text, order, grid and table text.
On `alias_in_rtl_text_side_by_side_parens_percent.pdf`, Docling found
12 tables and simple mode found none. Neither returned body prose.

## Ten highest upstream prose error rates

| File | CER % | Order | Observed difference in simple mode |
|---|---:|---:|---|
| skipped_2pages.pdf | 519.1 | 16.1 | Four Korean diagrams became prose. Found 20 headings against six. |
| skipped_1page.pdf | 209.1 | 29.9 | Two missing pictures. Diagram labels include replacement characters. |
| right_to_left_03.pdf | 105.2 | 39.3 | Lost all four headings, three checkbox labels and the table in a Persian form. |
| table_mislabeled_as_picture.pdf | 104.8 | 52.2 | Lost three tables and found six list items against 18. |
| table_misidentified_as_form.pdf | 49.6 | 49.2 | No tables or pictures against three and four. Found ten headings against one. |
| 2305.03393v1-pg9.pdf | 47.7 | 60.6 | The running title and table values entered the body. |
| elsevier-00.pdf | 46.7 | 72.0 | Two list items against 80, 63 headers against 37 and four missing tables. |
| redp5110_sampled.pdf | 45.5 | 58.7 | Six missing tables, 11 pictures against 17 and no captions against 13. |
| 2206.01062.pdf | 44.0 | 69.5 | Five missing tables, twice the header count and 80 list items against 35. |
| 2203.01017v2.pdf | 29.5 | 77.4 | Six missing tables, 25 pictures against 15 and 20 headers against one. |

## Published upstream fixtures

These are a separate baseline. Two of the 20 PDF inputs lack a published
fixture. The four OCR fixtures use ocrmac with PDF-aware layout regions.

| Candidate | Fixture set | All features equal | Corpus CER % | Order % |
|---|---|---:|---:|---:|
| [Simple mode](pdf-truth-simple.json) | 18 PDFs | 1/18 | 34.1 | 77.2 |
| [Docling](upstream-truth-stages.json) | 18 PDFs | 8/18 | 1.1 | 96.7 |
| Docling | 4 OCR PDFs | 4/4 | 0 | 100 |

The 31-document Docling self-comparison scored 100% for every applicable
feature. The self-comparison tests the scorer. Independent reruns of the
ten sample pages also matched exactly on this installation.

The file CER means above cap each rate at 100%. Per-file rates and the
pooled corpus edit ratio remain raw. The same saved outputs scored with
tables in reading order give 77.1% all-text agreement on upstream PDFs,
70.8% on open PDFs and 60.7% on open PDFs and images together.
