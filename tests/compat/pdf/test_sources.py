"""Exercise source extraction and both good and damaged candidate documents."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_pages
from source_score import FEATURES, compare
from sources import article
from test_scores import sample

XML = """<article><body><sec><title>Line 0</title>
<p>Line <italic>1</italic></p>
<sec><title>Line 2</title><list><list-item><label>1.</label><p>Line 3</p></list-item></list>
<table-wrap><caption><p>Caption</p></caption><table>
<tr><th>0</th><th>1</th></tr><tr><td>2</td><td>3</td></tr>
</table></table-wrap></sec></sec></body></article>"""


def extract(xml):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "paper.xml"
        path.write_text(xml)
        return article(path)


class Sources(unittest.TestCase):
    def setUp(self):
        self.ref = extract(XML)
        self.out = sample()
        self.nodes = self.out["document"]["texts"]
        self.nodes[0].update(label="section_header", level=1)
        self.nodes[2]["level"] = 2

    def test_exact(self):
        self.assertEqual(self.ref["text"], "Line 0 Line 1 Line 2 Line 3")
        self.assertEqual(self.ref["lists"], ["Line 3"])
        self.assertEqual(compare(self.ref, self.out)["scores"], dict.fromkeys(FEATURES, 1))

    def test_scans(self):
        """A scan has the same measures as an article, but its text is not cut to the article's body."""
        for text in ("Line 1", "Llne 1", "", "Line 1 Line 1"):
            self.nodes[1]["text"] = text
            whole = compare(self.ref, self.out)["scores"]
            self.assertEqual(scan_pages.compare(self.ref["text"], self.out), {k: whole[k] for k in ("text", "words", "order")})
        self.assertLess(scan_pages.compare("Line 1 Line 2 Line 3", sample())["text"], 1)
        self.assertEqual(scan_pages.compare("Line 1", {"status": "timeout"}), dict(text=0, words=0, order=0))

    def test_level(self):
        self.nodes[2]["level"] = 1
        scores = compare(self.ref, self.out)["scores"]
        self.assertEqual(scores["level"], .5)
        self.assertEqual(scores["heading_r"], 1)

    def test_merged(self):
        ref = extract(XML.replace("<th>0</th>", '<th rowspan="2">0</th>').replace("<td>2</td>", ""))
        cells = ref["tables"][0]["data"]["table_cells"]
        self.assertEqual(cells[0]["end_row_offset_idx"], 2)
        self.assertEqual(cells[-1]["start_col_offset_idx"], 1)
        self.assertLess(compare(ref, self.out)["scores"]["grid"], 1)

    def test_artifacts(self):
        self.ref["text"] = "Line 0 hyphen Line 2 Line 3"
        self.nodes[1]["text"] = "hy- phen"
        doc = self.out["document"]
        for i in range(1, 4):
            doc["pages"][str(i)] = dict(size=dict(height=100))
            for text, top in [("Journal", 1), ("Page " + str(i), 94), (str(10+i), 30)]:
                box = dict(l=0, r=5, t=top, b=top+4, coord_origin="TOPLEFT")
                ref = f"#/texts/{len(self.nodes)}"
                self.nodes.append(dict(self_ref=ref, label="text", text=text, prov=[dict(page_no=i, bbox=box)]))
                doc["body"]["children"].append({"$ref": ref})
        row = compare(self.ref, self.out)
        self.assertEqual(row["artifacts"], dict(header=3, footer=3, number_runs=1, hyphens=1))
        self.assertLess(row["scores"]["text"], 1)

    def test_empty(self):
        with self.assertRaises(ValueError):
            extract("<article><body/></article>")
        self.assertEqual(compare(self.ref, {})["scores"], dict.fromkeys(FEATURES, 0))


if __name__ == "__main__":
    unittest.main()
