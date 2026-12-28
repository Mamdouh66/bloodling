"""Compare JSON Lines with the records docling's CLI produces.

.venv/bin/python tests/compat/chunks.py [--show N] PATH...
.venv/bin/python tests/compat/chunks.py --hybrid .local-tokenizer --limits 32,64,256,512 PATH...

The reference CLI itself requires the PDF packages, so call the same methods from Python.
"""
import argparse
import faulthandler
import signal
import json
import logging
import os
import subprocess
import sys
import warnings
from pathlib import Path

from scratch import local_output, workspace

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
warnings.filterwarnings("ignore")
logging.disable(logging.CRITICAL)
ROOT = Path(__file__).resolve().parents[2]


def records(chunker, doc, stem):
    from docling.datamodel.service.responses import ChunkedDocumentResultItem
    for i, chunk in enumerate(chunker.chunk(dl_doc=doc)):
        meta = chunk.meta
        text = chunker.contextualize(chunk)
        count = chunker.tokenizer.count_tokens(text) if hasattr(chunker, "tokenizer") else None
        item = ChunkedDocumentResultItem(
            filename=stem, chunk_index=i, text=text, raw_text=chunk.text, num_tokens=count,
            headings=meta.headings, captions=meta.captions, doc_items=[x.self_ref for x in meta.doc_items],
            page_numbers=sorted({p.page_no for x in meta.doc_items for p in x.prov}),
            metadata={"origin": meta.origin.model_dump(mode="json")} if meta.origin else {})
        yield json.dumps(item.model_dump(mode="json"), ensure_ascii=False) + "\n"


def read_chunks(path, tokenizer=None, limit=None):
    # Compare one file in memory. A long run, interrupted or otherwise, never
    # accumulates a directory of exports (or overwrites a duplicate stem).
    cmd = [ROOT / "build/bloodling", "--to", "chunks", "--output", "-", "--num-threads", "1", "-q"]
    if tokenizer:
        cmd.extend(["--chunks-type", "hybrid", "--chunks-tokenizer", tokenizer])
        if limit:
            cmd.extend(["--chunks-max-tokens", str(limit)])
    result = subprocess.run(cmd + [path], capture_output=True, timeout=180)
    if result.returncode == 1:
        if tokenizer:
            print(result.stderr.decode(errors="replace")[:2000], file=sys.stderr)
        return None
    result.check_returncode()
    return result.stdout


def timeout(signum, frame):
    faulthandler.dump_traceback()
    raise TimeoutError("upstream exceeded the per-file time limit")


def compare(args, tmp):
    os.environ["HF_HOME"] = str(tmp / "hf")
    from docling.document_converter import DocumentConverter
    from docling_core.transforms.chunker.hierarchical_chunker import HierarchicalChunker
    files = sorted(f for p in args.paths for f in (p.rglob("*") if p.is_dir() else [p]) if f.is_file())
    supported = 0
    converter = DocumentConverter()
    if args.hybrid:
        from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
        from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
        folder = args.hybrid if args.hybrid.is_dir() else args.hybrid.parent
        limits = [int(n) for n in args.limits.split(",")] if args.limits else [None]
        modes = {}
        for n in limits:
            model = HuggingFaceTokenizer.from_pretrained(folder, local_files_only=True, max_tokens=n)
            if args.index_tokenizer:
                from indexed_tokenizer import IndexedTokenizer
                model = IndexedTokenizer.from_model(model)
            mode = f"hybrid {model.get_max_tokens()}"
            modes[mode] = HybridChunker(tokenizer=model), n
    else:
        modes = {"hierarchical": (HierarchicalChunker(), None)}
    skipped = 0
    total = {key: 0 for key in modes}
    good, chunks = total.copy(), total.copy()
    shown = saved = 0
    if args.timeout:
        signal.signal(signal.SIGALRM, timeout)
    for f in files:
        base = read_chunks(f)
        if base is None:
            continue
        supported += 1
        if args.progress:
            print(f"Checking {f}", flush=True)
        try:
            signal.alarm(args.timeout)
            doc = converter.convert(f).document
        except Exception as e:
            print(f"{f}: docling: {type(e).__name__}: {str(e)[:200]}")
            continue
        finally:
            signal.alarm(0)
        for key, (chunker, limit) in modes.items():
            output = read_chunks(f, args.hybrid, limit) if args.hybrid else base
            try:
                signal.alarm(args.timeout)
                want = list(records(chunker, doc, f.stem))
            except AssertionError:
                raise
            except Exception as e:
                skipped += 1
                print(f"{f} ({key}): docling: {type(e).__name__}: {str(e)[:200]}")
                continue
            finally:
                signal.alarm(0)
            total[key] += 1
            chunks[key] += len(want)
            if output is None:
                print(f"{f} ({key}): missing Blood output")
                continue
            expected = "".join(want).encode()
            if output == expected:
                good[key] += 1
                continue
            got = [x + "\n" for x in output.decode().split("\n")[:-1]]
            print(f"{f} ({key}): {len(got)} chunks, docling has {len(want)}")
            if args.diff_dir and saved + len(output) + len(expected) < 16_000_000:
                saved += len(output) + len(expected)
                folder = local_output(args.diff_dir / key / f.stem)
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "want").write_bytes(expected)
                (folder / "got").write_bytes(output)
            for a, b in zip(want, got):
                if a != b and shown < args.show:
                    shown += 1
                    at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                    print(f"  want ..{a[max(0, at - 80):at + 120]!r}\n  got  ..{b[max(0, at - 80):at + 120]!r}")
                    break
    print(f"Blood read {supported}/{len(files)} files")
    for key in modes:
        print(f"{key}: {good[key]}/{total[key]} files equal, {chunks[key]} chunks")
    if skipped:
        print(f"{skipped} chunking runs failed upstream")
    return good != total or not all(total.values()) or bool(skipped)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout", type=int, default=120, help="seconds per upstream operation, 0 to disable")
    parser.add_argument("--index-tokenizer", action="store_true", help="Reuse verified transformers token offsets on large tables")
    parser.add_argument("--progress", action="store_true")
    parser.add_argument("--show", type=int, default=3)
    parser.add_argument("--hybrid", type=Path, help="local tokenizer folder or file")
    parser.add_argument("--limits", help="comma-separated content budgets (default: read tokenizer config)")
    parser.add_argument("--diff-dir", type=Path, help="Retain up to 16 MB of mismatches under .local-out/")
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args()
    if args.diff_dir:
        args.diff_dir = local_output(args.diff_dir)
    with workspace() as tmp:
        return compare(args, Path(tmp))


if __name__ == "__main__":
    sys.exit(main())
