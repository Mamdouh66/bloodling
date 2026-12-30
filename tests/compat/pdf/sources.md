# Comparing with the published article

[The frozen list](sources.tsv) pairs 60 PDF files with independent JATS
XML from the same publication version. Each XML license links to CC BY
4.0. Ten pairs each come from the Journal of Open Source Software, Journal
of Open Source Education, PLOS ONE research articles, PLOS Computational
Biology editorials, BMC Public Health reviews and Journal of Medical Case
Reports. The first two use the journals' Git revisions. The other four
use [versioned PMC objects](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/).
This is a sample of journal publishing. It cannot establish performance
on other genres, scans or languages in the wider [corpus](files.tsv).

For the Open Journals repositories we considered JATS paths in SHA-256
order of path. For PMC we took Europe PMC search results by journal and
article type, CC BY with open PDF, publication years 2022–2024. We took
the first ten accessible pairs in each group with a section heading,
at least 600 body characters and PDF size at most 10 MB. PLOS ONE also
required an XML table. The manifest fixes the resulting selection,
including the hashes of both objects. Its PDFs have no SHA-256 in
`files.tsv`. Sort by kind then PDF SHA-256 and alternate open, held.
The 30 open pairs were in view during the work. The other 30 were held back until
beta.4 was final, and scored once. Please don't tune anything on them.

```sh
python -I tests/compat/pdf/test_sources.py
python -I tests/compat/pdf/run.py fetch --set sources
python -I tests/compat/pdf/run.py docling --set sources
python -I tests/compat/pdf/run.py ours --set sources --mode model --flag=--artifacts-path="$PWD/.local-pdf/models"
python -I tests/compat/pdf/source_score.py docling
python -I tests/compat/pdf/source_score.py model
python -I tests/compat/pdf/run.py ours --set sources --flag=--fast
python -I tests/compat/pdf/source_score.py simple
```

`--settings no-ocr` on `docling` turns its text recognition off, and `source_score.py no-ocr` scores that. The scores go to
`.local-pdf/sources-jats-CANDIDATE.json`. For the held half use `--set sources-held` and `source_score.py --held`.

## Scans

[The page list](scan_pages.tsv) has one page from each of 20 open and 20 held articles: the page, counted from one, where its
text begins and ends in the body of the XML, in characters, and the angle of the extra pair, if there is one. We used the
text layer of the PDF only to find the pages. We matched runs of at least six words. The share of a page is the number of
matched words divided by the words of the page or of the matched part of the XML, whichever has more. In the order of the
list we took the first three articles of each kind whose best page has over 850 characters and a share of 0.89 or more, and
four for research and reviews. For one held article another page has a slightly higher share. We kept ours, because the list
was fixed before the first conversion. So these are pages of prose. Headers, page numbers, sentences that begin on another
page, and figures still differ from the XML.

Poppler's `pdftoppm` draws them in gray with 200 and 300 dots per inch. The first page of each kind is there a second time,
turned by one degree, with noise of up to 6 of 255 gray levels. That makes 52 images for each half, of 20 pages. The
converters get only the pixels.

```sh
python -I tests/compat/pdf/scan_pages.py
python -I tests/compat/pdf/run.py docling --set scans
python -I tests/compat/pdf/run.py docling --set scans --settings rapidocr
python -I tests/compat/pdf/run.py ours --set scans --mode model --flag=--artifacts-path="$PWD/.local-pdf/models"
python -I tests/compat/pdf/scan_pages.py docling rapidocr model
```

`--set scans-held` and `scan_pages.py --held` take the held half.

## What enters the scores

* Use the article body in XML order. Include section titles, paragraphs,
  code, preformatted text and displayed formula text. Retain inline text,
  including citations. For alternative representations use the first.
  Exclude metadata, abstracts outside the body, generated labels, figures,
  supplements, table floats and back matter. Score the XML tables separately.
  There are no source page breaks or coordinates.
* Follow the converter's body tree, excluding captions, footnotes and
  picture and table children. Start with the first source heading if
  it begins the article, otherwise the first eight words. Match an exact
  item or a prefix followed by a space. If unmatched, keep the entire
  prefix. Stop at the first subsequent standalone back-matter heading
  from `BACK` in [source_score.py](source_score.py) that is absent from
  source headings, ignoring case only for this boundary. If absent,
  retain the tail. Record both boundary matches. Never shorten the
  reference to fit a candidate.
* On both sides normalize Unicode NFC, expand the seven Latin presentation
  ligatures and collapse whitespace. Preserve punctuation, letter case,
  digits and hyphens. Join items with one space. Character score is
  one minus whole-body CER, floored at zero. Each file keeps the raw CER.
  Words counts multiset F1 on Unicode word runs and separate punctuation
  tokens. Order divides token LCS by the larger token count. Each file
  reports source, candidate, common and in-order token counts.
* Compare headings by exact text with multiplicity. Level F1 also requires
  the nesting depth of the XML section, starting at one. Count wrong
  levels among text matches separately. Match list items by text, omitting
  separate markers because an XML list can leave marker choice to the
  publisher. Inline markers that remain in the text count as differences.
* Compare every XML body table to the corresponding output table in array
  order across pages. Expand row and column spans into occupied positions,
  preserving a single cell per span. Use the same grid and cell text F1 as
  [the converter comparison](README.md#compare-a-conversion). A split
  or extra table can affect later pairs.
* A missing conversion gets zero in every score. A feature absent from
  both documents has no denominator. Reports give the counts and list
  every file. A difference or missing input makes the check fail.

## Text that may have leaked into the body

These diagnostics flag candidates for inspection. They never repair the
output. Count repeated top or bottom lines wholly inside the outer 12%
of the page when absent from the XML prose. Mask digits to match across
at least two pages. Count consecutive triples of standalone decimal
numbers up to five digits as possible line numbering. Count hyphens,
Unicode hyphens and soft hyphens between letter sequences where the joined
word occurs in the source and the ASCII hyphenated spelling does not.
The output JSON may already have lost the line break, so these are
possible word breaks. Margins can contain real headings and short numbers
can be lists. Unique headers and numbers attached to prose can be missed.

The source gives a check independent of either converter. A score difference
can also arise from typesetting, publisher edits, citation rendering, math,
float order or boundaries. Inspect these before attributing a difference
to the converter.
