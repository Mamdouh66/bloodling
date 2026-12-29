"""Run with python -I tests/compat/pdf/test_scores.py. Needs RapidFuzz, no Docling."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import METRICS, read, report, score, summarize


def sample():
    labels = ["text", "text", "section_header", "list_item", "caption", "page_header", "page_footer"]
    nodes = [dict(self_ref=f"#/texts/{i}", label=label, text=f"Line {i}") for i, label in enumerate(labels)]
    nodes[2]["level"] = 1
    cells = [dict(text=str(2*r+c), start_row_offset_idx=r, end_row_offset_idx=r+1,
                  start_col_offset_idx=c, end_col_offset_idx=c+1) for r in range(2) for c in range(2)]
    body = dict(label="unspecified", children=[{"$ref": t["self_ref"]} for t in nodes[:4]])
    doc = dict(body=body, pages={"1": {}}, texts=nodes, pictures=[{"captions": [{"$ref": "#/texts/4"}]}],
               tables=[{"data": dict(num_rows=2, num_cols=2, table_cells=cells)}])
    return {"status": "success", "document": doc}


class Scores(unittest.TestCase):
    def setUp(self):
        self.actual = sample()
        self.doc = self.actual["document"]

    def changes(self, *names):
        result = score(sample(), self.actual)
        self.assertEqual(set(result["scores"]), set(METRICS))
        self.assertEqual({k for k, v in result["scores"].items() if v != 1}, set(names))
        self.assertEqual(result["outcome"] == "equal", not names)

    def test_self(self):
        self.changes()
        fixtures = list(Path(__file__).with_name("stages").glob("*.json"))
        self.assertEqual(len(fixtures), 10)
        for path in fixtures:
            ref = read(path)
            self.assertEqual(score(ref, copy.deepcopy(ref))["outcome"], "equal", path.name)

    def test_swap(self):
        refs = self.doc["body"]["children"]
        refs[0], refs[1] = refs[1], refs[0]
        self.changes("order")

    def test_column(self):
        table = self.doc["tables"][0]["data"]
        table["num_cols"] = 1
        table["table_cells"] = table["table_cells"][::2]
        self.changes("grid", "table_text")

    def test_cell(self):
        self.doc["tables"][0]["data"]["table_cells"][0]["text"] = "changed"
        self.changes("table_text")

    def test_heading(self):
        self.doc["texts"][2]["level"] = 2
        self.changes("level")
        self.doc["texts"][2]["label"] = "text"
        self.changes("heading_p", "heading_r", "level")

    def test_caption(self):
        self.doc["pictures"][0]["captions"] = []
        self.changes("captions")

    def test_whitespace_and_error_rate(self):
        self.doc["texts"][0]["text"] = " Line\n  0"
        self.changes()
        self.doc["texts"][0]["text"] = "Line A"
        self.changes("text", "equal_ws", "order")
        self.assertAlmostEqual(score(sample(), self.actual)["cer"], 1 / 27)

    def test_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "absent"
            for actual in (read(path), {"status": "success", "document": {}}, {"status": "timeout"}):
                row = score(sample(), actual)
                self.assertEqual(row["scores"], dict.fromkeys(METRICS, 0))
                self.assertTrue(report([dict(row, key="missing", file="missing", kind="pdf")], Path(tmp) / "report"))
            with self.assertRaises(SystemExit):
                report([], path)

    def test_no_reference_prose(self):
        ref = sample()
        ref["document"]["body"]["children"] = []
        row = score(ref, sample())
        self.assertIsNone(row["cer"])
        self.assertEqual(row["scores"]["text"], 0)
        self.assertEqual(row["edits"], 27)
        self.assertEqual(summarize([row, score(sample(), sample())])["corpus_cer"], 1)


if __name__ == "__main__":
    unittest.main()
