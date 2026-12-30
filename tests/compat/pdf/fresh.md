# The check of beta.5 with fresh articles

We wrote this rule and [its script](fresh.py) down before we downloaded any of the articles. Before that we only asked Europe
PMC how many articles each search finds, and tried the script with PLOS ONE and with articles in Russian, which are not in
the sample. The program was final by then. A worker who did not write or tune any of it runs the check once. The
[articles that we worked with](sources.md) come from six English journals, so this sample has none of those, and other
languages.

## Which articles

- **Ten English journals**, one for each of ten publishers that were not in the earlier list: ACS Omega, BMJ Open, eLife, Data
  in Brief (Elsevier), Frontiers in Psychology, Sensors (MDPI), Scientific Reports (Springer Nature), Nucleic Acids Research
  (Oxford), PeerJ and Royal Society Open Science. Articles first published from April to June 2025.
- **Five other languages**: Chinese, French, German, Portuguese and Spanish. Any journal, 2022 to 2025, at most two articles
  from one journal, because there are few articles for some languages.

Each of the 15 groups gets four articles. The search takes articles with a CC BY license, a PDF file and their full text in
PMC. Their order is that of the SHA-256 of `bloodling-beta.5` and the PMC number. We take the first four that fit:

- PMC's open data has the PDF and the XML of the same version, and the PDF has at most 10 MB and 40 pages.
- The XML has the language of the group and only one language, and links to CC BY.
- The body of the article has at least 3,000 characters, and at least 70 % of its words are in the text of the PDF, by
  Poppler's `pdftotext`. This leaves out PDF files that hold another text, or scans.

**Scans:** in the order above, the first two articles of each group with a suitable page also give one page, as in
[the earlier list](sources.md#scans): the page with the highest share of words that match the article in runs of six, at
least 89 %, over more than 850 characters. It is drawn in gray at 200 and at 300 dots per inch.

[`fresh.tsv`](fresh.tsv) has the result.

## How they are scored

As before, against the XML of the publisher: text, words, order, headings, their levels, lists and tables, with the
measures of [source_score.py](source_score.py). Three things are different:

- Headings count without their number, their case and the signs around them. Each publisher sets these in its own way.
- The part after the article begins at more headings than before, such as "Funding", in all six languages, also if a
  heading has two of them, such as "Referencias | References".
- Each Chinese character counts as a word, because Chinese has no spaces. Without this a whole sentence would be one word.
  The score for text also counts spaces, so a space at the end of each line costs points there.

A file that a program cannot convert counts as zero.

The programs are Docling with its own settings, beta.4, beta.5, and beta.5 with `--fast`. Nobody tells them the language. By
itself, Docling has the text recognition of macOS read English, French, German and Spanish, and Bloodling lets it find out the
language. So the scans that are not in English are converted a second time by programs that know the language.

We give the means for the English articles, for the other articles and for both kinds of scans, with the differences between
the programs and the middle 95 % of 20,000 samples of the articles. We also give the means of every journal and every
language. **Four articles, or two pages, do not say how well a program does for a language or a publisher.** They only show
where to look. All of these numbers go into the report, also where Bloodling is worse.

```sh
python -I tests/compat/pdf/fresh.py select
python -I tests/compat/pdf/fresh.py convert docling docling
python -I tests/compat/pdf/fresh.py convert beta4 path/to/beta.4/bloodling
python -I tests/compat/pdf/fresh.py convert beta5 build/bloodling
python -I tests/compat/pdf/fresh.py convert fast build/bloodling --fast
python -I tests/compat/pdf/fresh.py score docling beta4 beta5 fast --pairs beta5-docling beta5-beta4 fast-docling fast-beta5
python -I tests/compat/pdf/fresh.py convert docling-told docling --told
python -I tests/compat/pdf/fresh.py convert beta5-told build/bloodling --told
python -I tests/compat/pdf/fresh.py score docling-told beta5-told --told
```

## What came out

The [README](../../../README.md#pdf-files-and-scans) has the means. Every conversion of all programs succeeded. In each cell
below are Docling, Bloodling and Bloodling with `--fast`. beta.4 has the scores of beta.5, except for 0.1 points or less in the
text of four articles.

| Articles | Text | Order | Headings found | Headings with the right level | Grid of tables |
|---|---|---|---|---|---|
| ACS Omega, 4 | 98.2 / 97.8 / 76.9 | 95.7 / 95.1 / 79.3 | 13.8 / 13.8 / 12.2 | 23.7 / 23.7 / 19.1 | 64.0 / 59.7 / 11.2 |
| BMJ Open, 2 | 89.6 / 87.3 / 90.5 | 87.4 / 86.7 / 89.6 | 92.9 / 92.9 / 85.7 | 55.5 / 77.0 / 89.2 | 80.7 / 80.7 / 100.0 |
| eLife, 4 | 86.4 / 86.8 / 85.3 | 89.1 / 90.6 / 90.5 | 98.8 / 98.8 / 98.8 | 33.3 / 79.0 / 97.1 | 46.8 / 46.8 / 36.7 |
| Data in Brief, 4 | 74.7 / 75.5 / 72.0 | 82.3 / 82.8 / 79.5 | 87.1 / 87.1 / 77.2 | 48.3 / 54.2 / 70.6 | 80.2 / 74.3 / 66.4 |
| Frontiers in Psychology, 4 | 99.6 / 99.6 / 99.6 | 98.0 / 98.0 / 97.9 | 100.0 / 100.0 / 95.2 | 33.6 / 100.0 / 97.4 | 83.8 / 83.8 / 89.4 |
| Sensors, 4 | 76.0 / 75.2 / 76.2 | 80.7 / 80.7 / 81.4 | 89.0 / 90.7 / 61.8 | 22.2 / 91.1 / 66.1 | 0.0 / 0.0 / 0.0 |
| Scientific Reports, 4 | 67.7 / 67.3 / 68.5 | 66.6 / 66.4 / 67.2 | 57.8 / 54.2 / 69.9 | 14.5 / 52.0 / 67.6 | 73.6 / 73.6 / 63.1 |
| Nucleic Acids Research, 4 | 91.0 / 93.6 / 93.5 | 88.4 / 89.9 / 90.2 | 82.3 / 88.5 / 82.2 | 16.5 / 90.4 / 89.6 | 92.4 / 92.4 / 86.2 |
| PeerJ, 4 | 98.3 / 98.4 / 99.2 | 97.4 / 97.4 / 98.3 | 90.2 / 90.2 / 82.4 | 48.2 / 86.0 / 87.5 | 58.6 / 58.7 / 65.3 |
| Royal Society Open Science, 4 | 94.1 / 94.3 / 93.0 | 92.6 / 92.0 / 91.1 | 98.8 / 98.8 / 98.8 | 45.3 / 96.5 / 97.7 | 41.5 / 40.0 / 49.9 |
| Chinese, 4 | 33.0 / 33.0 / 34.8 | 78.1 / 77.9 / 80.7 | 36.0 / 36.0 / 16.7 | 25.3 / 23.7 / 7.1 | 85.9 / 85.9 / 80.1 |
| French, 4 | 85.4 / 85.4 / 86.0 | 84.7 / 84.7 / 84.7 | 93.8 / 93.8 / 68.8 | 72.6 / 72.6 / 35.0 | 37.3 / 37.3 / 42.1 |
| German, 4 | 89.4 / 89.5 / 88.5 | 89.0 / 89.3 / 89.2 | 91.9 / 91.9 / 85.4 | 52.5 / 55.1 / 42.6 | 73.1 / 76.1 / 57.9 |
| Portuguese, 4 | 89.3 / 89.3 / 86.7 | 90.1 / 90.2 / 87.4 | 100.0 / 100.0 / 97.2 | 57.2 / 77.3 / 42.8 | 79.8 / 79.5 / 82.6 |
| Spanish, 4 | 94.1 / 94.5 / 95.0 | 93.5 / 93.9 / 94.3 | 100.0 / 100.0 / 91.7 | 83.3 / 75.0 / 70.0 | 48.8 / 49.0 / 21.9 |

**Not as the rule says:** only two articles of BMJ Open fit, so there are 58 instead of 60. The script leaves out every article
that has another one inside its XML, not only a translation, and BMJ Open and eLife may keep their reviews there. 26 pages
instead of 30 became scans, and none of them is Chinese. So this says nothing about scans in Chinese. To be told the language
changed nothing for the 14 others.

**What Bloodling did worse than Docling**, by more than one point in at least one score:

- Rows of a table merged into one, or split, in 7 articles. In one of them 1 of 26 cells was right instead of all.
- Levels the wrong way round, one too deep, or uneven, in 5 articles.
- Labels of a chart in the text in one article, and a sidebar joined to the first paragraph in another.
- Words that are divided at the end of a line with a non-breaking hyphen stay divided, in one article.
- One page scanned at 200 dots per inch, which lost about 54 words.

**What `--fast` did worse:** it missed the end of two articles, so that 3,980 and 860 words after it count as mistakes. It
finds fewer headings and much less of the text in tables.

**What the comparison gets wrong**, for all programs. We saw this only afterwards, and did not change it and score again:

- It did not cut off the front page of 13 or 14 articles, or the part after the end of 17. That is why Chinese and Data in Brief
  have low scores for text. In one article of Scientific Reports it cut off nearly everything.
- It does not see the tables of Sensors, which its XML has in another place. 6 of the 42 articles with a score for tables have
  none in the XML at the place where we look.
- Cells without text count in the XML, but the programs leave them out.
- Levels count from the top of the article. If a whole article may be one level off, English and other languages together go
  from 41.7 to 54.4 for Docling and from 70.0 to 72.5 for Bloodling.
- Twice the place of the cut changed the comparison itself, once in favor of each program.
