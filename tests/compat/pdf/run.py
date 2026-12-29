"""Run fetch, docling, ours and score separately. See README.md for the metrics."""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import corpus
import stages
import upstream
from metrics import METRICS, compare
from upstream import LOCAL


def cases(part):
    if part in ("upstream", "pdf"):
        for src in upstream.files():
            kind = src.parents[1].name
            if part == "upstream" or kind == "pdf":
                yield kind, src, src.name
    else:
        for row in corpus.listed(part):
            yield row["kind"], corpus.source(row), row["url"].split("/")[-1]


def output(folder, src):
    return LOCAL / folder / (src.name + ".json")


def ours(src, exe, flags):
    with tempfile.TemporaryDirectory(dir=LOCAL) as tmp:
        cmd = [exe, src, "--to", "json", "--output", tmp, "--image-export-mode", "placeholder", *flags]
        try:
            result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
        except subprocess.TimeoutExpired:
            return {"status": "timeout"}
        if result.returncode:
            status = "failure" if result.returncode == 1 else f"exit {result.returncode}"
            return {"status": status, "error": result.stderr.decode("utf-8", "replace").strip()[:500]}
        path = Path(tmp) / (src.stem + ".json")
        doc = read(path)
        return {"status": "success", "document": doc} if doc else {"status": "missing"}


def read(path):
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_bytes())
    except (ValueError, UnicodeError):
        print(f"invalid JSON in {path.name}", file=sys.stderr)
        return {}


def truth(src):
    folder = src.parents[1] / "groundtruth"
    if src.parents[1].name == "ocr":
        return folder / "ocrmac/pdf_aware_layout_regions" / (src.stem + ".ocrmac.pdf_aware_layout_regions.json")
    return folder / (src.stem + ".json")


def status(result):
    if not isinstance(result, dict):
        return "invalid"
    state = result.get("status", "missing")
    if state != "success":
        return state
    doc = result.get("document")
    if not isinstance(doc, dict) or not doc.get("pages") or not doc.get("body") or not any(
        doc.get(k) for k in ("texts", "tables", "pictures", "field_items")
    ):
        return "empty"
    return "success"


def score(a, b):
    left, right = status(a), status(b)
    if left == right == "success":
        try:
            result = compare(a["document"], b["document"])
        except (KeyError, TypeError, IndexError, ValueError, AttributeError) as exc:
            print(f"invalid document: {type(exc).__name__}: {exc}", file=sys.stderr)
            right = "invalid"
        else:
            if any(v is not None for k, v in result["scores"].items() if k != "pages"):
                equal = all(v is None or v == 1 for v in result["scores"].values())
                return dict(result, outcome="equal" if equal else "different")
            left = right = "empty"
    outcome = {("failure", "failure"): "both refuse", ("failure", "success"): "only Docling refuses",
               ("success", "failure"): "only ours refuses"}.get((left, right), f"{left} vs {right}")
    return dict(outcome=outcome, scores=dict.fromkeys(METRICS, 0), cer=None,
                page_count=[len(d["document"]["pages"]) if status(d) == "success" else 0 for d in (a, b)])


def summarize(rows):
    columns = {k: [r["scores"][k] for r in rows if r["scores"][k] is not None] for k in METRICS}
    rates = [r["cer"] for r in rows if r["cer"] is not None]
    edits = sum(r.get("edits", 0) for r in rows)
    chars = sum(r.get("chars", 0) for r in rows)
    return dict(files=len(rows), outcomes=Counter(r["outcome"] for r in rows),
                mean_cer=statistics.mean(rates) if rates else None, cer_count=len(rates),
                corpus_cer=edits / chars if chars else None, edits=edits, chars=chars,
                means={k: statistics.mean(v) if v else None for k, v in columns.items()},
                counts={k: len(v) for k, v in columns.items()})


def report(rows, dest):
    if not rows:
        sys.exit("no inputs")
    groups = defaultdict(list)
    for row in rows:
        groups[row["kind"]].append(row)
        if row["outcome"] != "equal":
            print(row["file"], row["outcome"], row.get("error", ""))
    groups["total"] = rows
    if any(r["key"].endswith(".pdf") for r in rows) and any(not r["key"].endswith(".pdf") for r in rows):
        groups["all_pdfs"] = [r for r in rows if r["key"].endswith(".pdf")]
    totals = {kind: summarize(group) for kind, group in groups.items()}
    stages.write(dest, dict(summary=totals, files=rows))
    print("kind files CER%", *METRICS)
    for kind, group in totals.items():
        values = [group["mean_cer"], *group["means"].values()]
        print(kind, group["files"], *("-" if v is None else f"{v*100:.1f}" for v in values))
    print(dict(totals["total"]["outcomes"]))
    return any(row["outcome"] not in ("equal", "both refuse") for row in rows) or all(
        row["outcome"] == "both refuse" for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["fetch", "docling", "ours", "score"])
    parser.add_argument("--set", choices=["open", "held", "pdf", "upstream"], default="open")
    parser.add_argument("--mode", choices=["simple", "model"], default="simple")
    parser.add_argument("--exe", default=os.environ.get("DOCLING_EXE", "build/bloodling"))
    parser.add_argument("--flag", action="append", default=[])
    parser.add_argument("--reference", choices=["docling", "truth"], default="docling")
    parser.add_argument("--candidate", choices=["ours", "docling", "repeat"], default="ours")
    parser.add_argument("--repeat", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    upstream_set = args.set in ("upstream", "pdf")
    if args.step == "fetch":
        return upstream.fetch() if upstream_set else corpus.fetch(args.set)
    if args.reference == "truth" and not upstream_set:
        parser.error("ground truth is available only for upstream inputs")
    if args.step == "ours" and args.mode == "model" and not args.flag:
        parser.error("supply the model mode options with --flag=...")
    inputs = list(cases(args.set))
    if not inputs:
        sys.exit("no inputs")
    baseline = "stages" if upstream_set else "docling"
    candidate = {"ours": args.mode, "docling": baseline, "repeat": "second"}[args.candidate]
    rows, failed = [], []
    for kind, src, name in inputs:
        if args.step == "score":
            if args.reference == "truth":
                path = truth(src)
                if kind == "tiff" or (kind == "pdf" and src.stem in ("skipped_1page", "skipped_2pages")) or (
                    kind == "ocr" and not src.stem.startswith("ocr_test")
                ):
                    print(name, "no ground truth")
                    continue
                a = dict(status="success", document=read(path))
            else:
                a = read(output(baseline, src))
            b = read(output(candidate, src))
            result = score(a, b)
            if isinstance(b, dict) and b.get("error"):
                result["error"] = b["error"]
            rows.append(dict(file=name, key=src.name, kind=kind, **result))
            continue
        folder = args.mode if args.step == "ours" else ("second" if args.repeat else baseline)
        dest = output(folder, src)
        if args.resume and dest.is_file():
            state = status(read(dest))
            if state not in ("missing", "invalid"):
                if state != "success":
                    failed.append((name, state))
                continue
        print(name, flush=True)
        dest.unlink(missing_ok=True)
        if args.step == "docling":
            code = upstream.record(src, dest, final_only=not upstream_set)
            if code and not dest.exists():
                stages.write(dest, {"status": "timeout" if code == 124 else f"exit {code}"})
        else:
            stages.write(dest, ours(src, args.exe, args.flag))
        state = status(read(dest))
        if state != "success":
            failed.append((name, state))
    if args.step == "score":
        dest = LOCAL / f"{args.set}-{args.reference}-{candidate}.json"
        return report(rows, dest)
    if failed:
        sys.exit(str(failed))


if __name__ == "__main__":
    sys.exit(main())
