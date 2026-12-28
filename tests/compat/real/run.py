"""Compare bloodling with Docling on real documents from the test data of other projects.

usage: .venv/bin/python tests/compat/real/run.py STEP

  select         write files.tsv, the list of files. It was frozen before the first comparison: don't run it again.
  fetch [KIND...]
                 get those files from GitHub into .local-real/files/ (about 400 MB)
  docling [KIND...]
                 convert them with Docling once and keep its Markdown and JSON in .local-real/docling/
  score [--save FILE] [--diff N] [--jobs N] [KIND...] [PART OF A PATH...]
                 convert them with build/bloodling (or DOCLING_EXE) and compare
  folder         make .local-bench/folder with 10,000 files for bench/run.py: all files of both sets that the two sides
                 convert to equal outputs or both refuse, some of them twice
  report         score both sets, save now.json and now-rest.json, and write the numbers into docs/real-documents.md
                 and bench/notes.json, next to the first ones

With --rest, `fetch`, `docling` and `score` take all other files of these types in the same
projects instead of the list. That set is larger, and nobody chose it.

The files come from sources.json: test data of Apache POI, Apache Tika, LibreOffice, Readability, EPUBCheck and the
Ruby mail library, each at a fixed commit. None of them is stored in this repository; the licenses are in sources.json.

How files.tsv was chosen: all files of a type that Docling 2.159.2 reads, without copies (same Git blob), sorted by
the SHA-256 of their path, and from that order the first QUOTA of each project and type.

A file counts as equal if both the Markdown and the JSON are the same bytes, with the default options of both
commands. Base64 image data is left out, because it depends on the PNG writer, and so is the padding of Markdown
table columns that contain such data. Files that Docling refuses are counted apart.
"""
import functools
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
from scratch import scratch  # noqa: E402

LOCAL = ROOT / ".local-real"
FILES, THEIRS, LIST = LOCAL / "files", LOCAL / "docling", HERE / "files.tsv"
SOURCES = json.loads((HERE / "sources.json").read_text())
KINDS = {
    "docx": ["docx", "dotx", "docm", "dotm"], "xlsx": ["xlsx", "xlsm", "xltx", "xltm"],
    "pptx": ["pptx", "potx", "ppsx", "pptm", "potm", "ppsm"], "html": ["html", "htm"], "epub": ["epub"],
    "odf": ["odt", "ott", "ods", "ots", "odp", "otp"], "email": ["eml", "msg"],
}
QUOTA = {
    "poi": {"docx": 150, "xlsx": 200, "pptx": 110, "email": 45},
    "tika": {"docx": 90, "xlsx": 40, "pptx": 35, "html": 50, "epub": 5, "odf": 30, "email": 25},
    "libreoffice": {"docx": 300, "xlsx": 150, "pptx": 130, "html": 50, "odf": 210},
    "readability": {"html": 100},
    "epubcheck": {"epub": 30},
    "mail": {"email": 105},
}
WORKERS, SECONDS, MEGABYTES = 5, 120, 3000  # limits for one file in Docling
OUR_SECONDS, OUR_MEGABYTES = 30, 2048
IMG = re.compile(r"(data:image/[^;,]+;base64,)[A-Za-z0-9+/]+={0,2}")


def kind(path):
    ext = path.rsplit(".", 1)[-1].lower()
    return next((k for k, v in KINDS.items() if ext in v), None)


def git(name, *args, **kw):
    return subprocess.run(["git", "-C", LOCAL / name, *args], check=True, stdout=subprocess.PIPE, text=True, **kw).stdout


def clone(name):
    if not (LOCAL / name).is_dir():
        LOCAL.mkdir(exist_ok=True)
        subprocess.run(["git", "init", "--quiet", LOCAL / name], check=True)
        git(name, "remote", "add", "origin", SOURCES[name]["url"])
        git(name, "config", "remote.origin.promisor", "true")
        git(name, "config", "remote.origin.partialclonefilter", "blob:none")
    if subprocess.run(["git", "-C", LOCAL / name, "cat-file", "-e", SOURCES[name]["commit"]], stderr=subprocess.DEVNULL).returncode:
        git(name, "fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", SOURCES[name]["commit"])


def choose(quota, seen):
    """Rows for files.tsv: up to `quota(project, kind)` files of each project and kind whose blobs are not in `seen`."""
    rows = []
    for name in SOURCES:
        clone(name)
        found = defaultdict(list)
        for line in git(name, "-c", "core.quotePath=false", "ls-tree", "-r", SOURCES[name]["commit"]).splitlines():
            meta, path = line.split("\t", 1)
            blob = meta.split()[2]
            k = kind(path)
            if k in QUOTA[name] and '"' not in path:
                found[k].append((hashlib.sha256(path.encode()).hexdigest(), path, blob))
        for k in QUOTA[name]:
            taken = 0
            for _, path, blob in sorted(found[k]):
                if taken < quota(name, k) and blob not in seen:
                    seen.add(blob)
                    taken += 1
                    rows.append([name, k, blob, path])
    return rows


def select():
    rows = choose(lambda name, k: QUOTA[name][k], set())
    LIST.write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")
    print(Counter(r[1] for r in rows), len(rows))


@functools.cache
def listed():
    rows = [line.split("\t") for line in LIST.read_text(encoding="utf-8").splitlines()]
    return choose(lambda *_: sys.maxsize, {r[2] for r in rows}) if REST else rows


def key(name, path):
    return hashlib.sha256(f"{name}/{path}".encode()).hexdigest()[:20]


def fetch(kinds):
    def one(name):
        clone(name)
        rows = [r for r in listed() if r[0] == name and (not kinds or r[1] in kinds)]
        if not rows:
            return
        # One request for all files. A checkout alone asks for them one by one.
        git(name, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "--quiet", "origin", "--no-tags", "--no-write-fetch-head",
            "--filter=blob:none", "--stdin", input="".join(r[2] + "\n" for r in rows))
        tree = FILES / name
        tree.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "--git-dir", LOCAL / name / ".git", "--work-tree", tree, "--literal-pathspecs", "checkout",
                        "--quiet", SOURCES[name]["commit"], "--pathspec-from-file=-"], input="\n".join(r[3] for r in rows), text=True, check=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, SOURCES))
    missing = [r for r in listed() if (not kinds or r[1] in kinds) and not (FILES / r[0] / r[3]).is_file()]
    print(f"{len(listed())} files listed, {len(missing)} missing")


def image_table(match):
    table = match[0]
    rows = table.split("\n")
    if not IMG.search(table) or len(rows) < 2 or not re.fullmatch(r"\|(?:-{3,}\|)+", rows[1]):
        return table
    rows[1] = re.sub(r"-{3,}", "---", rows[1])
    return "\n".join(re.sub(r" +(?=\|)", "", row) for row in rows)


def normalize(text, ext):
    if ext == "md" and IMG.search(text):
        text = re.sub(r"(?m)^\|[^\n]*\|(?:\n\|[^\n]*\|)*$", image_table, text)
    return IMG.sub(r"\1", text)


def load(path):
    return path.read_bytes().decode("utf-8", errors="surrogateescape")


def worker():
    """Child process: reads `path<TAB>key` lines, converts with Docling as its command does, answers one line for each."""
    import logging
    import warnings
    warnings.filterwarnings("ignore")
    logging.disable(logging.CRITICAL)
    out = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)
    from docling.datamodel.base_models import ConversionStatus
    from docling.document_converter import DocumentConverter
    from docling_core.types.doc import ImageRefMode
    conv = DocumentConverter()
    print("ready", file=out, flush=True)
    for line in sys.stdin:
        path, k = line.rstrip("\n").split("\t")
        started = time.process_time()
        info = {"error": ""}
        try:
            result = conv.convert(Path(path), raises_on_error=False)  # a str would be read as a stream, unlike in the command
            if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
                raise ValueError(f"{result.status}: " + "; ".join(e.error_message for e in result.errors))
            for ext, save in (("md", result.document.save_as_markdown), ("json", result.document.save_as_json)):
                target = THEIRS / f"{k}.{ext}"
                save(target, image_mode=ImageRefMode.EMBEDDED)
                info[ext] = hashlib.sha256(target.read_bytes()).hexdigest()
                with gzip.open(f"{target}.gz", "wt", encoding="utf-8", errors="surrogateescape", newline="", compresslevel=3) as f:
                    f.write(normalize(load(target), ext))
                target.unlink()
        except Exception as e:  # noqa: BLE001
            info["error"] = f"{type(e).__name__}: {e}"[:300]
        info["cpu"] = round(time.process_time() - started, 4)
        print(json.dumps(info), file=out, flush=True)


def memory(pid):
    r = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True)
    return int(r.stdout or 0) // 1024


def docling(kinds):
    THEIRS.mkdir(parents=True, exist_ok=True)
    rows = [r for r in listed() if not kinds or r[1] in kinds]
    todo = [r for r in rows if not (THEIRS / f"{key(r[0], r[3])}.info").exists()]
    todo.sort(key=lambda r: -(FILES / r[0] / r[3]).stat().st_size)
    lock = threading.Lock()

    def serve():
        child = None
        while True:
            with lock:
                if not todo:
                    break
                name, _, _, path = todo.pop(0)
            if child is None:
                child = subprocess.Popen([sys.executable, __file__, "worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, text=True)
                child.stdout.readline()
            k = key(name, path)
            answer = []
            child.stdin.write(f"{FILES / name / path}\t{k}\n")
            child.stdin.flush()
            reader = threading.Thread(target=lambda c=child: answer.append(c.stdout.readline()))
            reader.start()
            began, failure = time.monotonic(), ""
            while reader.is_alive():
                reader.join(0.5)
                if reader.is_alive() and time.monotonic() - began > SECONDS:
                    failure = f"stopped after {SECONDS} seconds"
                elif reader.is_alive() and memory(child.pid) > MEGABYTES:
                    failure = f"stopped at {MEGABYTES} MB of memory"
                if failure:
                    child.kill()
                    reader.join()
                    break
            if failure or not answer or not answer[0]:
                info = {"error": failure or "the process died", "limit": True}
                child.wait()
                child = None
                for ext in ("md", "json"):
                    (THEIRS / f"{k}.{ext}").unlink(missing_ok=True)
            else:
                info = json.loads(answer[0])
            (THEIRS / f"{k}.info").write_text(json.dumps(info))
            if child is not None and memory(child.pid) > MEGABYTES // 2:  # Docling keeps memory between files
                child.stdin.close()
                child.wait()
                child = None
        if child is not None:
            child.stdin.close()
            child.wait()

    threads = [threading.Thread(target=serve) for _ in range(WORKERS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    infos = [json.loads((THEIRS / f"{key(r[0], r[3])}.info").read_text()) for r in rows]
    print(f"{len(infos)} files, {sum(not i['error'] for i in infos)} converted, {sum(bool(i.get('limit')) for i in infos)} over a limit")


def convert(exe, src, out):
    """Run our command. Returns the exit code (or a text), the message, seconds and megabytes."""
    began = time.monotonic()
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen([exe, src, "--to", "md", "--to", "json", "--output", out, "-q"], stdout=subprocess.DEVNULL, stderr=err)
        timer = threading.Timer(OUR_SECONDS, p.kill)
        timer.start()
        _, status, usage = os.wait4(p.pid, 0)
        timer.cancel()
        p.returncode = os.waitstatus_to_exitcode(status)
        err.seek(0)
        text = err.read().decode("utf-8", "replace")
    peak = usage.ru_maxrss / (1_048_576 if sys.platform == "darwin" else 1024)
    return p.returncode, text.strip(), time.monotonic() - began, peak


def report():
    """The first scores are in first-*.json. They were taken with the alpha, before anything was changed for these files."""
    def tables(names):
        out = defaultdict(Counter)
        for name in names:
            for k, row in json.loads((HERE / name).read_text())["table"].items():
                if k != "total":
                    out[k].update(row)
                    out["total"].update(row)
        return out
    for rest in (False, True):
        subprocess.run([sys.executable, __file__, "score", "--save", HERE / f"now{'-rest' if rest else ''}.json", *(["--rest"] if rest else [])],
                       check=True, stdout=subprocess.DEVNULL)
    first = tables(["first-office.json", "first-office-rest.json", "first-web.json", "first-web-rest.json"])
    now = tables(["now.json", "now-rest.json"])
    titles = {"docx": "Word", "xlsx": "Excel", "pptx": "PowerPoint", "html": "HTML", "epub": "EPUB", "odf": "OpenDocument",
              "email": "Email (`.eml` and `.msg`)", "total": "**All**"}
    lines = ["| Format | Files | Docling converts | Equal at first sight | Equal now | | Only Docling converts | Only Bloodling converts |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    parity = []
    for k, title in titles.items():
        a, b = first[k], now[k]
        if a["converted"] != b["converted"]:
            sys.exit(f"{k}: the two scores are over different files")
        lines.append(f"| {title} | {b['files']:,} | {b['converted']:,} | {a['equal']:,} | {b['equal']:,} | "
                     f"{int(b['equal'] / b['converted'] * 1000) / 10}% | {b['only docling']} | {b['only ours']} |")
        parity.append({"suite": f"Real documents: {title.replace('`', '').replace('*', '')}", "passed": b["equal"], "total": b["converted"],
                       "note": f"Files from the test data of Apache POI, Tika, LibreOffice and others that Docling converts. Markdown and JSON "
                               f"with default options must be equal apart from embedded image data and the table padding that depends on it. "
                               f"At first sight, before any fix for these files, {a['equal']:,} of {a['converted']:,} were equal."})
    page = ROOT / "docs" / "real-documents.md"
    begin, end = "<!-- table: written by tests/compat/real/run.py report -->\n", "<!-- end of table -->"
    head, tail = page.read_text(encoding="utf-8").split(begin)
    page.write_text(head + begin + "\n".join(lines) + "\n" + end + tail.split(end)[1], encoding="utf-8")
    notes = ROOT / "bench" / "notes.json"
    data = json.loads(notes.read_text(encoding="utf-8"))
    data["parity"] = [p for p in data["parity"] if not p["suite"].startswith("Real documents")] + parity
    notes.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\n".join(lines))


def folder():
    """Hard links in 100 subfolders. The order is that of the hashes, so it says nothing about the kind of a file."""
    target, count = ROOT / ".local-bench" / "folder", 10_000
    shutil.rmtree(target, ignore_errors=True)
    good = []
    for rest in (False, True):
        out = LOCAL / "folder.json"
        subprocess.run([sys.executable, __file__, "score", "--save", out, "--all", *(["--rest"] if rest else [])], check=True, stdout=subprocess.DEVNULL)
        good += [r["file"] for r in json.loads(out.read_text())["not_equal"] if r["class"] in ("equal", "both refuse") and "bad" not in r]
        out.unlink()
    good.sort(key=lambda f: hashlib.sha256(f.encode()).hexdigest())
    for i in range(count):
        path = FILES / good[i % len(good)]
        place = target / f"{i % 100:02}" / f"{i:05}-{path.name}"
        place.parent.mkdir(parents=True, exist_ok=True)
        os.link(path, place)
    print(f"{count} files in {target.relative_to(ROOT)}, {len(good)} of them different")


def short(error):
    """The message without the folder of this machine, because the results are published."""
    return error.replace(f"{FILES}/", "").replace(f"{ROOT}/", "")[-200:]


def score(args):
    import difflib
    everything = "--all" in args
    if everything:
        args.remove("--all")
    options = {"--diff": 0, "--jobs": 6, "--save": None}
    for o in options:
        if o in args:
            i = args.index(o)
            options[o] = args[i + 1] if o == "--save" else int(args[i + 1])
            del args[i:i + 2]
    exe = os.environ.get("DOCLING_EXE", ROOT / "build/bloodling")
    kinds = [a for a in args if a in KINDS]
    names = [a for a in args if a not in KINDS]
    rows = [r for r in listed() if (not kinds or r[1] in kinds) and (not names or any(a in f"{r[0]}/{r[3]}" for a in names))]

    temporary = scratch()

    def one(row):
        name, k, _, path = row
        src, base = FILES / name / path, key(name, path)
        info = json.loads((THEIRS / f"{base}.info").read_text())
        with tempfile.TemporaryDirectory(dir=temporary) as t:
            code, err, seconds, peak = convert(exe, src, t)
            r = {"file": f"{name}/{path}", "kind": k, "seconds": round(seconds, 3), "mb": round(peak, 1), "notes": []}
            if code not in (0, 1) or seconds > OUR_SECONDS or peak > OUR_MEGABYTES:
                r["bad"] = f"exit {code}, {seconds:.1f} s, {peak:.0f} MB, {err[-200:]}"
            if info["error"]:
                r["class"] = "stopped" if info.get("limit") else "only ours" if code == 0 else "both refuse"
                r["docling"], r["ours"] = info["error"], short(err)
                return r
            if code:
                r["class"], r["ours"] = "only docling", short(err)
                return r
            r["exact"] = True
            for ext in ("md", "json"):
                mine = Path(t) / f"{src.stem}.{ext}"
                if hashlib.sha256(mine.read_bytes()).hexdigest() == info[ext]:
                    r[ext] = True
                    continue
                r["exact"] = False
                with gzip.open(THEIRS / f"{base}.{ext}.gz", "rt", encoding="utf-8", errors="surrogateescape", newline="") as f:
                    a = f.read()
                b = normalize(load(mine), ext)
                r[ext] = a == b
                if a != b:
                    a, b = a.split("\n"), b.split("\n")
                    r["first"] = r.get("first") or next(
                        (f"{ext}:{i + 1}: {x[:160]!r} | {y[:160]!r}" for i, (x, y) in enumerate(zip(a, b)) if x != y), f"{ext}: length")
                    if options["--diff"] and len(a) + len(b) < 400_000:
                        n = 0
                        for line in difflib.unified_diff(a, b, "docling", "bloodling", lineterm="", n=2):
                            r["notes"].append(f"    {line[:240]}")
                            n += 1
                            if n >= options["--diff"]:
                                break
            r["class"] = "equal" if r["md"] and r["json"] else "different"
            return r

    with ThreadPoolExecutor(options["--jobs"]) as pool:
        results = list(pool.map(one, rows))
    table = defaultdict(Counter)
    for r in results:
        for k in (r["kind"], "total"):
            t = table[k]
            t[r["class"]] += 1
            t["files"] += 1
            for x in ("md", "json", "exact"):
                t[x] += bool(r.get(x))
            t["bad"] += "bad" in r
        if r["class"] not in ("equal", "both refuse"):
            print(f"{r['class'].upper()} {r['file']} {r.get('first') or r.get('ours') or r.get('docling', '')}")
            print("\n".join(r["notes"])) if r["notes"] else None
        if "bad" in r:
            print(f"BAD {r['file']} {r['bad']}")
    columns = ["files", "converted", "equal", "md", "json", "exact", "different", "only docling", "only ours", "both refuse", "stopped", "bad"]
    print(f"{'':8}" + "".join(f"{c:>13}" for c in columns))
    for k in [*KINDS, "total"]:
        if k in table:
            table[k]["converted"] = table[k]["equal"] + table[k]["different"] + table[k]["only docling"]
            print(f"{k:8}" + "".join(f"{table[k][c]:>13}" for c in columns))
    if not results:
        sys.exit("no such files")
    print(f"slowest {max(r['seconds'] for r in results)} s, most memory {max(r['mb'] for r in results)} MB")
    if options["--save"]:
        rest = [{k: v for k, v in r.items() if k != "notes"} for r in results if everything or r["class"] != "equal" or "bad" in r]
        Path(options["--save"]).write_text(json.dumps({"table": {k: dict(v) for k, v in table.items()}, "not_equal": rest}, indent=1) + "\n")


REST = "--rest" in sys.argv
if REST:
    sys.argv.remove("--rest")
step = sys.argv[1] if len(sys.argv) > 1 else ""
if step in ("fetch", "docling", "score"):
    globals()[step](sys.argv[2:])
elif step in ("select", "worker", "folder", "report"):
    globals()[step]()
else:
    sys.exit(__doc__)
