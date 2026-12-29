# Notices

Bloodling is a port of [Docling](https://github.com/docling-project/docling) ([MIT](LICENSE), Copyright The Docling
Contributors) and [docling-core](https://github.com/docling-project/docling-core)
([MIT](docs/licenses/docling-core.txt), Copyright (c) 2024 International Business Machines).
Its converters, exporters, chunkers and the style sheet of its web pages follow their code.

Docling uses other packages. Where the output depends on their behavior, code here follows theirs, and some tables
come from them. Nothing of them is needed to run Bloodling.

| Project | License | Used for |
|---|---|---|
| [CPython](https://github.com/python/cpython) | [Python license](docs/licenses/python.txt) | Parts of the email address parser and CSV dialect detection adapted to Blood, HTML parsing behavior, and the tables in `src/cjk`, made with its codecs |
| [latex2mathml](https://github.com/roniemartinez/latex2mathml) | [MIT](docs/licenses/latex2mathml.txt) | `src/mathml`, equations in HTML output |
| unimathsymbols.txt by Günter Milde, through latex2mathml | [LPPL 1.3](docs/licenses/unimathsymbols.txt) | the symbol table in `src/mathml/tables.blood`, which holds the commands and code points of that file in another form |
| [pylatexenc](https://github.com/phfaist/pylatexenc) | [MIT](docs/licenses/pylatexenc.txt) | `src/latex`, and character names in `src/omml` |
| [python-docx](https://github.com/python-openxml/python-docx) | [MIT](docs/licenses/python-docx.txt) | `src/docx` |
| [python-pptx](https://github.com/scanny/python-pptx) | [MIT](docs/licenses/python-pptx.txt) | `src/pptx` |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | [MIT](docs/licenses/openpyxl.rst) | `src/xlsx` |
| [Marko](https://github.com/frostming/marko) | [MIT](docs/licenses/marko.txt) | `src/md` |
| [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) | [MIT](docs/licenses/beautifulsoup4.txt) | the tree that `src/html` builds |
| [tabulate](https://github.com/astanin/python-tabulate) | [MIT](docs/licenses/tabulate.txt) | widths and alignment of Markdown tables |
| [docling-parse](https://github.com/docling-project/docling-parse) | [MIT](docs/licenses/docling-parse.txt) | `src/pdf/cells.blood` and `src/pdf/heights.blood`, words and lines of PDF pages |
| [semchunk](https://github.com/isaacus-dev/semchunk) | [MIT](docs/licenses/semchunk.txt) | `src/chunk`, splitting of long texts for the hybrid chunker |
| [tokenizers](https://github.com/huggingface/tokenizers) by Hugging Face | [Apache 2.0](docs/licenses/tokenizers.txt) | `src/chunk`, how the hybrid chunker counts tokens |
| [mail-parser](https://github.com/SpamScope/mail-parser) | [Apache 2.0](docs/licenses/mail-parser.txt) | `src/email` |
| [python-oxmsg](https://github.com/scanny/python-oxmsg) | [MIT](docs/licenses/python-oxmsg.txt) | Outlook messages in `src/email` |
| [olefile](https://github.com/decalage2/olefile) | [BSD](docs/licenses/olefile.txt) | the compound file format in `src/email` |
| [odfdo](https://github.com/jdum/odfdo) | [Apache 2.0](docs/licenses/odfdo.txt) | `src/odf` |
| [docling-ibm-models](https://github.com/docling-project/docling-ibm-models) | [MIT](docs/licenses/docling-ibm-models.txt) | `src/models`, the table model and how its cells get their words |
| [OpenCV](https://github.com/opencv/opencv) | [Apache 2.0](docs/licenses/opencv.txt) | resizing, line detection, outlines and smallest rectangles in `src/models` |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) | [Apache 2.0](docs/licenses/rapidocr.txt) | text recognition in `src/models` |
| [Clipper](http://www.angusj.com) by Angus Johnson | [Boost](docs/licenses/clipper.txt) | how boxes of text grow in `src/models/shapes.blood` |
| [PyTorch](https://github.com/pytorch/pytorch) | [BSD](docs/licenses/pytorch.txt) | resizing in `src/models` |
| Symbol font mapping by Adobe and Unicode | [notice](docs/licenses/adobe-symbol.txt) | symbols in DOCX files |
| Unicode Character Database | [Unicode License](docs/licenses/unicode.txt) | `src/unicode.blood`, `src/text_space.blood`, and tables in `src/chunk` |

The program also contains Blood's standard library and its `html`, `image` and `yaml` packages. See
[Blood's MIT license](docs/licenses/blood.txt).
