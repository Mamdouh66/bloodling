"""Measures bloodling and Docling and writes bench/results.json.

usage: .venv/bin/python bench/run.py [PART...]      (bench/run.sh does the setup, then runs all parts)

parts: formats   one core, one warm process, upstream's test files, format by format
       large     one core, one warm process, six large generated files (or large:NAME for some of them)
       batch     every test file of all formats, on all cores
       folder    one command over a folder of 10,000 real files, some of them damaged, on all cores
       cold      a fresh process for one small file
       memory    peak memory of a fresh process
       size      what has to be installed
       pdf       Docling's test PDFs, and one article as a scan. Not part of a run without arguments, because it needs all of
                 Docling: BENCH_PDF_PYTHON names a Python with tests/compat/pdf/requirements.txt. A pair of runs doesn't count if
                 other programs kept more than 2.5 cores busy, or if the Mac saved power. pdf:scan makes only the next pair for the scan
       report    results.json and the README's tables from the raw numbers of the parts above

Each part keeps its raw numbers in bench/raw/PART.json, so parts can run at different times.
Only files whose Markdown, JSON, HTML and text are equal on both sides are timed (.local-bench/matching.json,
written by tests/compat/cli.py).
"""
import ctypes
import datetime
import importlib.metadata
import json
import os
import platform
import re
import statistics
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import build

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "bench" / "raw"
LOCAL = ROOT / ".local-bench"
OURS = ROOT / "build" / "bench"
CLI = ROOT / "build" / "bloodling"
PYTHON = ROOT / ".venv" / "bin" / "python"
UPSTREAM = [str(PYTHON), str(ROOT / "bench" / "upstream.py")]
RUNS = 5
OTHERS = 2.5
LARGE = {"long.docx": "docx", "long.pptx": "pptx", "big.xlsx": "xlsx", "large.html": "html", "long.md": "md", "big.csv": "csv"}
NAMES = {"docx": "DOCX", "pptx": "PPTX", "xlsx": "XLSX", "html": "HTML", "md": "Markdown", "csv": "CSV", "asciidoc": "AsciiDoc",
         "webvtt": "WebVTT", "epub": "EPUB", "jats": "JATS", "uspto": "USPTO patents", "odf": "OpenDocument", "latex": "LaTeX"}
# The parts of Docling that these formats need, from its own list of extras.
EXTRAS = ["convert-core", "format-office", "format-html", "format-markdown", "format-latex", "format-opendocument",
          "format-xml-jats", "format-xml-uspto"]


def corpus():
    """The matching files, by format: {format: [path, ...]}. Parts of LaTeX documents don't count as documents."""
    out = defaultdict(list)
    for p in json.loads((LOCAL / "matching.json").read_text()):
        fmt = Path(p).parts[Path(p).parts.index("data") + 1]
        if fmt == "latex" and (not p.endswith(".tex") or b"\\begin{document}" not in (ROOT / p).read_bytes()):
            continue
        out[fmt].append(p)
    return {f: sorted(out[f]) for f in NAMES if out[f]}


def timed(cmd, jobs, threads=1, warmup=2, runs=RUNS, passes=1):
    """Nanoseconds for one pass over the jobs, for each run."""
    args = [str(a) for a in [*cmd, "md", threads, warmup, runs, passes]] + [x for fmt, p in jobs for x in (fmt, str(p))]
    out = subprocess.run(args, cwd=ROOT, stdout=subprocess.PIPE, check=True, text=True).stdout.split()
    if len(out) != runs:
        sys.exit(f"{len(out)} results instead of {runs}: {args[:8]}")
    return [int(x) / passes for x in out]


def pair(jobs, threads=1, upstream_passes=1, upstream_warmup=2, runs=RUNS):
    """Time both sides. Ours repeats the jobs until a run takes about a quarter of a second."""
    first = min(timed([OURS], jobs, threads, 1, 2))
    passes = max(1, min(20000, round(250e6 / first)))
    ours = timed([OURS], jobs, threads, 2, runs, passes)
    theirs = timed(UPSTREAM, jobs, threads, upstream_warmup, runs, upstream_passes)
    print(f"  docling {statistics.median(theirs) / 1e6:10.2f} ms   bloodling {statistics.median(ours) / 1e6:9.3f} ms   "
          f"{multiple(statistics.median(theirs) / statistics.median(ours)):>6}x", flush=True)
    return {"before": theirs, "after": ours, "after_passes": passes, "before_passes": upstream_passes}


def formats():
    out = {}
    for fmt, files in corpus().items():
        print(f"{fmt}: {len(files)} files")
        jobs = [(fmt, p) for p in files]
        once = timed(UPSTREAM, jobs, 1, 1, 1)[0]
        out[fmt] = {"files": len(files), "bytes": sum(os.path.getsize(ROOT / p) for p in files),
                    **pair(jobs, upstream_passes=max(1, round(300e6 / once)))}
    return out


def large(names):
    different = [n for n in LARGE if not json.loads((LOCAL / f"matching-{n}.json").read_text())]
    if different:
        sys.exit(f"these large files do not convert to the same outputs: {different}")
    out = json.loads((RAW / "large.json").read_text())["data"] if names and (RAW / "large.json").exists() else {}
    for name in names or LARGE:
        print(name)
        path = LOCAL / name
        out[name] = {"bytes": path.stat().st_size, **pair([(LARGE[name], path)], upstream_warmup=1, runs=5)}
    return out


def batch():
    jobs = [(fmt, p) for fmt, files in corpus().items() for p in files]
    cores = os.cpu_count()
    print(f"{len(jobs)} files, {cores} threads or processes")
    return {"files": len(jobs), "cores": cores, **pair(jobs, threads=cores, upstream_passes=6, upstream_warmup=1)}


def spawn(cmd):
    """Wall time in nanoseconds, processor time in seconds, and peak memory in bytes of one process."""
    begin = time.perf_counter_ns()
    pid = os.posix_spawn(str(cmd[0]), [str(c) for c in cmd], os.environ)
    _, status, usage = os.wait4(pid, 0)
    took = time.perf_counter_ns() - begin
    if status:
        sys.exit(f"failed: {cmd}")
    return took, usage.ru_utime + usage.ru_stime, usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)


class Usage(ctypes.Structure):
    """rusage_info_v0 from macOS's libproc.h."""
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
        "user", "system", "idle_wakeups", "interrupts", "pageins", "wired", "resident", "footprint", "start", "exit")]


def footprint(pid):
    """Memory that belongs to a process, in bytes. Memory that processes share is not counted for each of them."""
    if sys.platform == "darwin":
        u = Usage()
        ok = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(pid, 0, ctypes.byref(u)) == 0
        return u.footprint if ok else 0
    try:
        text = Path(f"/proc/{pid}/smaps_rollup").read_text()
        return int(re.search(r"Pss: +(\d+) kB", text)[1]) * 1024
    except (OSError, TypeError):
        return 0


def below(pid):
    """The processes that a process started, and those that they started."""
    rows = [line.split() for line in subprocess.run(["ps", "-axo", "pid=,ppid="], stdout=subprocess.PIPE, text=True).stdout.splitlines()]
    mine = {str(pid)}
    for _ in range(3):
        mine |= {p for p, parent in rows if parent in mine}
    return mine - {str(pid)}


def whole(cmd, code=1, output=subprocess.DEVNULL):
    """Wall time in seconds, processor time in seconds and peak memory in bytes of a command with all its processes."""
    begin = time.perf_counter()
    errors = tempfile.TemporaryFile("w+", dir=LOCAL)
    p = subprocess.Popen([str(c) for c in cmd], stdout=output, stderr=errors)
    peak, children, looked = 0, [], 0.0
    while True:
        pid, status, usage = os.wait4(p.pid, os.WNOHANG)
        if pid:
            break
        if time.perf_counter() - looked > 0.5:
            children = below(p.pid)
            looked = time.perf_counter()
        peak = max(peak, sum(footprint(int(c)) for c in [p.pid, *children]))
        time.sleep(0.01)
    took = time.perf_counter() - begin
    p.returncode = os.waitstatus_to_exitcode(status)
    errors.seek(0)
    said = errors.read().strip().splitlines()
    if p.returncode != code:
        sys.exit(f"exit code {p.returncode}: {cmd} {said[-3:]}")
    return {"wall": took, "cpu": usage.ru_utime + usage.ru_stime, "memory": peak, "said": said[-1] if said else ""}


def busy():
    """Seconds of processor time that all programs on this Mac have used since it started, on all cores together."""
    ticks, libc = (ctypes.c_uint * 4)(), ctypes.CDLL(None)  # user, system, idle and nice, 100 a second
    libc.host_statistics(libc.mach_host_self(), 3, ticks, ctypes.byref(ctypes.c_uint(4)))
    return (ticks[0] + ticks[1] + ticks[3]) / 100


def beside(measure):
    """What measure() returns, and how many cores all other programs together kept busy meanwhile.
    That is too coarse for a run of less than a second, so there the two seconds before it count as well."""
    begin = busy()
    time.sleep(2)
    middle = busy()
    r = measure()
    short = r["wall"] < 1
    return r | {"others": round((busy() - (begin if short else middle) - r["cpu"]) / (r["wall"] + 2 * short), 2)}


def folder():
    """The folder that tests/compat/real/run.py made: files that both sides convert to the same outputs, or both refuse."""
    source, out, cores = LOCAL / "folder", LOCAL / "folder-out", os.cpu_count()
    files = [p for p in source.rglob("*") if p.is_file()]
    if len(files) != 10_000:
        sys.exit("no folder of 10,000 files: run bench/setup.sh first")
    sides = {"before": [PYTHON, ROOT / "bench" / "upstream_folder.py", source, out, cores], "after": [CLI, source, "--output", out]}
    data = {"files": len(files), "bytes": sum(p.stat().st_size for p in files), "cores": cores, "before": [], "after": []}
    for side, cmd in sides.items():
        for run in range(RUNS + 1):  # the first one fills the file cache and doesn't count
            shutil.rmtree(out, ignore_errors=True)
            r = whole(cmd)  # exit code 1: some files are damaged, and both commands say so
            print(f"  {side:6} {r['wall']:7.2f} s wall, {r['cpu']:7.1f} s processor, {r['memory'] / 1e6:7.0f} MB, {r['said']}", flush=True)
            if run:
                data[side].append(r)
    shutil.rmtree(out, ignore_errors=True)
    done = {re.search(r"converted ([\d,]+) of ([\d,]+)", r["said"]).groups() for s in sides for r in data[s]}
    if len(done) != 1:
        sys.exit(f"the two sides did not convert the same number of files: {done}")
    data["converted"] = int(done.pop()[0].replace(",", ""))
    return data


def small_docx():
    """The middle one of the matching DOCX files by size."""
    files = sorted(corpus()["docx"], key=lambda p: os.path.getsize(ROOT / p))
    return ROOT / files[len(files) // 2]


def fresh(path, runs, field):
    out = {}
    with tempfile.TemporaryDirectory(dir=LOCAL) as t:
        t = Path(t)
        for side, cmd in [("before", [PYTHON, ROOT / "bench" / "upstream_once.py", path, t / "a.md"]),
                          ("after", [CLI, path, "--output", t, "-q", "--image-export-mode", "placeholder"])]:
            spawn(cmd)
            out[side] = [spawn(cmd)[field] for _ in range(runs)]
    return out


def cold():
    p = small_docx()
    out = {"file": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, **fresh(p, 10, 0)}
    print(f"{p.name}: {statistics.median(out['before']) / 1e6:.0f} ms, {statistics.median(out['after']) / 1e6:.1f} ms")
    return out


def memory():
    out = {}
    for p in [small_docx(), LOCAL / "long.docx", LOCAL / "big.xlsx"]:
        out[p.name] = {"bytes": p.stat().st_size, **fresh(p, 5, 2)}
        print(f"{p.name}: {statistics.median(out[p.name]['before']) / 1e6:.0f} MB, {statistics.median(out[p.name]['after']) / 1e6:.1f} MB")
    return out


def size():
    """Bytes of the packages that Docling needs for these formats, without PDF, OCR, speech and chunking models."""
    from packaging.requirements import Requirement
    known = {}
    todo = [("docling-slim", e) for e in ["", *EXTRAS]]
    missing = set(EXTRAS) - set(importlib.metadata.metadata("docling-slim").get_all("Provides-Extra"))
    if missing:
        sys.exit(f"docling-slim has no extras {missing}")
    while todo:
        name, extra = todo.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if (key, extra) in known:
            continue
        try:
            dist = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            sys.exit(f"{name} is not installed")
        known[key, extra] = sum(f.locate().stat().st_size for f in dist.files if f.locate().is_file()) if not extra else 0
        if extra:
            todo.append((name, ""))
        for r in map(Requirement, dist.requires or []):
            if r.marker is None or r.marker.evaluate({"extra": extra}):
                todo += [(r.name, e) for e in ["", *r.extras]]
    sizes = {k: v for (k, e), v in known.items() if not e}
    top = sorted(sizes.items(), key=lambda x: -x[1])[:8]
    out = {"before": sum(sizes.values()), "after": CLI.stat().st_size, "packages": len(sizes), "largest": dict(top)}
    print(f"{out['before'] / 1e6:.0f} MB in {len(sizes)} packages, {out['after'] / 1e6:.1f} MB")
    return out


PDF_SIDES = {"default": "Docling", "rapidocr": "Docling, RapidOCR", "after": "Bloodling", "after_rapidocr": "Bloodling, RapidOCR", "after_fast": "Bloodling `--fast`"}


# These runs belong together: each pair has one of each, directly after each other.
PDF_PAIRS = {"files": ("default", "after", "after_fast"), "pictures": ("default", "after", "after_fast"), "scan": ("default", "after"),
             "scan_rapidocr": ("rapidocr", "after_rapidocr"), "one": ("default", "after", "after_fast"),
             "threads": ("after", "after_8", "after_4")}
PDF_FLAGS = {"after": [], "after_rapidocr": ["--ocr-engine", "rapidocr"], "after_fast": ["--fast"], "after_8": ["--threads", "8"], "after_4": ["--threads", "4"]}


def power():
    """A MacBook that saves power is slower, on battery by default and with low power mode always."""
    if sys.platform != "darwin":
        return {"mains": True, "powermode": 0}
    mode = re.search(r"powermode\s+(\d)", run(["pmset", "-g"]))
    return {"mains": "'AC Power'" in run(["pmset", "-g", "batt"]), "powermode": int(mode[1]) if mode else 0}


def full_power(x):
    """For the first pairs the mode was not recorded, and the Mac's power log showed later that it was on mains."""
    return x["mains"] and (x["powermode"] == 0 or x["powermode"] is None and x.get("mains_from") == "power log")


def counted(name, row):
    """The pairs that count: at full power, and other programs kept less than OTHERS cores busy during each of the runs."""
    return [p for p in row["pairs"] if full_power(p) and all(s in p and p[s]["others"] < OTHERS for s in PDF_PAIRS[name])]


def pdf(names):
    """Whole commands of bloodling against a Docling that has loaded its models already; for one page both are whole commands.
    Each side has a run before that isn't timed. Docling is first in one pair, bloodling in the next. A pair that doesn't count is
    made again in the same order. Only `pictures` writes pictures."""
    python, sources = os.environ.get("BENCH_PDF_PYTHON"), ROOT / ".upstream" / "tests" / "data" / "pdf" / "sources"
    if not python:
        sys.exit("BENCH_PDF_PYTHON is not set")
    out = json.loads((RAW / "pdf.json").read_text())["data"] if names else {}
    with tempfile.TemporaryDirectory(dir=LOCAL) as t:
        scan, answers, commit = Path(t) / "scan.tiff", Path(t) / "answers", built()
        if not names or any(n.startswith("scan") for n in names):
            # An office scanner: 200 dots per inch, black and white.
            subprocess.run([python, "-c", "import sys, pypdfium2\n"
                            "a, *b = [p.render(scale=200 / 72).to_pil().convert('1') for p in pypdfium2.PdfDocument(sys.argv[1])]\n"
                            "a.save(sys.argv[2], save_all=True, append_images=b, compression='group4', dpi=(200, 200))",
                            str(sources / "2206.01062.pdf"), str(scan)], check=True)

        def once(name, side, files):
            if side in PDF_FLAGS:
                mode = "embedded" if name == "pictures" else "placeholder"
                cmd = [CLI, *files, *PDF_FLAGS[side], "--image-export-mode", mode, "--output", t, "-q"]
            else:
                cmd = [python, ROOT / "bench" / "upstream_pdf.py", "pictures" if name == "pictures" else side, int(name != "one"), *files]
                if name != "one":
                    with answers.open("w") as f:
                        memory = whole(cmd, 0, f)["memory"]
                    return json.loads(answers.read_text()) | {"memory": memory}
            whole(cmd, 0)
            return beside(lambda: whole(cmd, 0))

        for name in names or PDF_PAIRS:
            files = {"scan": [scan], "scan_rapidocr": [scan], "one": [sources / "2305.03393v1-pg9.pdf"]}.get(name) or sorted(sources.glob("*.pdf"))
            if out.get(name, {}).get("commit") != commit:
                out[name] = {"commit": commit, "files": len(files), "pairs": []}
            row, sides, wanted = out[name], PDF_PAIRS[name], RUNS if name == "one" else 3
            while len(counted(name, row)) < wanted:
                order = sides if len(counted(name, row)) % 2 == 0 else (*sides[1:], sides[0])
                pair = {"at": datetime.datetime.now().isoformat(" ", "minutes"), "first": order[0], **power()}
                row["pairs"].append(pair)
                for side in order:
                    r = once(name, side, files)
                    if "pages" in r:
                        row["pages"] = r["pages"]
                    pair[side] = {k: r[k] for k in ("wall", "cpu", "others", "memory")}
                    if full_power(pair):
                        pair |= power()
                    save("pdf", out)
                    if r["others"] >= OTHERS or not full_power(pair):
                        break
                else:
                    pair["times_as_fast"] = {s: round(pair[sides[0]]["wall"] / pair[s]["wall"], 3) for s in sides[1:]}
                    save("pdf", out)
                print(f"{name}: {len(counted(name, row))} of {wanted} pairs, the last one: {pair}", flush=True)
                if names:
                    break
    return out


def metric(id, label, unit, before, after, higher, how, headline=False):
    """One entry of results.json. `before` and `after` are lists with one value per run."""
    def spread(xs):
        return [round(min(xs), 4), round(max(xs), 4)]
    return {"id": id, "label": label, "unit": unit, "before": round(statistics.median(before), 4), "after": round(statistics.median(after), 4),
            "higher_is_better": higher, "headline": headline, "runs": len(after), "before_spread": spread(before),
            "after_spread": spread(after), "how": how}


def report():
    raw = {}
    for part in ["formats", "large", "batch", "folder", "cold", "memory", "size"]:
        p = RAW / f"{part}.json"
        if not p.exists():
            sys.exit(f"no {p.relative_to(ROOT)}: run that part first")
        raw[part] = json.loads(p.read_text())
    commits = {part: x["commit"] for part, x in raw.items()}
    if len(set(commits.values())) > 1:
        sys.exit(f"the parts were measured with different builds, run them again: {commits}")
    info = raw["batch"]
    m = []
    b = raw["batch"]["data"]
    m.append(metric("batch", "Mixed documents, all cores", "files/s", [b["files"] / (x / 1e9) for x in b["before"]],
                    [b["files"] / (x / 1e9) for x in b["after"]], True,
                    f"{b['files']} test files of {len(raw['formats']['data'])} formats to Markdown in warm processes: {b['cores']} threads here, "
                    f"a pool of {b['cores']} processes for Docling; reading the files is included.", True))
    for fmt, d in raw["formats"]["data"].items():
        m.append(metric(f"format_{fmt}", f"{NAMES[fmt]}, one core", "files/s", [d["files"] / (x / 1e9) for x in d["before"]],
                        [d["files"] / (x / 1e9) for x in d["after"]], True,
                        f"{d['files']} of upstream's test files, {d['bytes'] / 1e6:.2f} MB together, to Markdown, over and over in one warm "
                        "process with one thread."))
    for name, d in raw["large"]["data"].items():
        m.append(metric(f"large_{name.replace('.', '_')}", f"Large {NAMES[LARGE[name]]} file, one core", "ms", [x / 1e6 for x in d["before"]],
                        [x / 1e6 for x in d["after"]], False,
                        f"{name} from bench/generate.py, {d['bytes'] / 1e6:.1f} MB, to Markdown in one warm process with one thread.",
                        name == "long.docx"))
    f = raw["folder"]["data"]
    how = (f"One command over a folder of {f['files']:,} files, {f['bytes'] / 1e6:.0f} MB, to Markdown files with embedded pictures, from "
           f"start to exit, on all {f['cores']} cores. The files are real documents from the test data of Apache POI, Tika, LibreOffice and "
           f"others (tests/compat/real). Both sides convert the same {f['converted']:,} and refuse the rest, which are damaged or encrypted. "
           "For Docling this is a pool of processes, because its own command converts one file after the other.")
    for id, label, unit, value, higher in [
            ("folder_rate", "10,000 real files, all cores", "files/s", lambda r: f["files"] / r["wall"], True),
            ("folder_wall", "10,000 real files, wall time", "s", lambda r: r["wall"], False),
            ("folder_cpu", "Processor time for 1,000 real files", "s", lambda r: r["cpu"] / f["files"] * 1000, False),
            ("folder_memory", "10,000 real files, peak memory of all processes", "MB", lambda r: r["memory"] / 1e6, False)]:
        m.append(metric(id, label, unit, [value(r) for r in f["before"]], [value(r) for r in f["after"]], higher, how))
    c = raw["cold"]["data"]
    m.append(metric("cold", "Cold start, one small DOCX", "ms", [x / 1e6 for x in c["before"]], [x / 1e6 for x in c["after"]], False,
                    f"A new process that converts {Path(c['file']).name} ({c['bytes'] / 1000:.0f} kB) to a Markdown file. For Docling this is a "
                    "five-line script, not its command line tool, which loads more."))
    for name, d in raw["memory"]["data"].items():
        m.append(metric(f"memory_{Path(name).stem}", f"Peak memory, {name}", "MB", [x / 1e6 for x in d["before"]],
                        [x / 1e6 for x in d["after"]], False,
                        f"Largest resident size of a new process that converts {name} ({d['bytes'] / 1e6:.2f} MB) to a Markdown file."))
    s = raw["size"]["data"]
    m.append(metric("size", "Install size", "MB", [s["before"] / 1e6], [s["after"] / 1e6], False,
                    f"Files of the {s['packages']} Python packages that docling-slim needs for these formats (Python itself, PDF, OCR and "
                    "chunking left out) against the one binary."))
    notes = json.loads((ROOT / "bench" / "notes.json").read_text())
    out = {"project": "bloodling",
           "upstream": {"name": "Docling", "version": info["docling"], "runtime": info["runtime"]},
           "machine": info["machine"], "blood": info["blood"], "commit": info["commit"], "date": info["date"],
           "metrics": m, "parity": notes["parity"], "works": notes["works"], "missing": notes["missing"], "caveats": notes["caveats"]}
    (ROOT / "bench" / "results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    into_readme("benchmark", readme_tables(m))


def into_readme(name, tables):
    readme = ROOT / "README.md"
    begin, end = f"<!-- {name}: written by bench/run.py -->\n", f"<!-- end of {name} -->"
    head, rest = readme.read_text().split(begin)
    readme.write_text(head + begin + tables + end + rest.split(end)[1])
    print(tables)


def pdf_table():
    """The table for PDF files. It has numbers of its own build, while `report` wants all other parts from one build."""
    data = json.loads((RAW / "pdf.json").read_text())["data"]
    out = f"| | {' | '.join(PDF_SIDES.values())} |\n|---{'|---:' * len(PDF_SIDES)}|\n"
    for name, label in [("files", "{files} PDF files, {pages} pages"), ("pictures", "The same, with their pictures"), ("scan", "Scan, {pages} pages"), ("one", "Cold start, one page")]:
        runs = {s: [p[s] for p in counted(n, data[n])] for n in (name, f"{name}_rapidocr") if n in data for s in PDF_PAIRS[n]}
        for key, unit, scale in (("wall", "s", 1), ("memory", "MB", 1e6)):
            cells = [f"{number(statistics.median(r[key] for r in runs[side]) / scale)} {unit}" if side in runs else "–" for side in PDF_SIDES]
            out += f"| {label.format(**data[name]) if key == 'wall' else 'Its memory, all processes'} | {' | '.join(cells)} |\n"
    into_readme("pdf benchmark", out + "\n")


def number(x):
    return f"{x:,.0f}" if x >= 100 else f"{x:.1f}" if x >= 10 else f"{x:.2f}"


def multiple(ratio):
    """Never round a claimed improvement up."""
    return f"{int(ratio):,}" if ratio >= 2 else f"{int(ratio * 100) / 100:.2f}"


def readme_tables(metrics):
    """The tables of the README: files per second, then time, memory and size."""
    out = ""
    for unit_first, title in [(True, "Files per second"), (False, "Time, memory and size")]:
        out += f"| {title} | Docling | Bloodling | |\n|---|---:|---:|---:|\n"
        for x in metrics:
            if x["higher_is_better"] != unit_first:
                continue
            unit = "" if unit_first else f" {x['unit']}"
            ratio = x["after"] / x["before"] if unit_first else x["before"] / x["after"]
            timing = x["unit"] in ("files/s", "ms", "s")
            if ratio == 1:
                comparison = "equal"
            elif ratio < 1:
                comparison = multiple(1 / ratio) + ("x slower" if timing else "x larger")
            else:
                comparison = multiple(ratio) + ("x faster" if timing else "x smaller")
            out += f"| {x['label']} | {number(x['before'])}{unit} | {number(x['after'])}{unit} | {comparison} |\n"
        out += "\n"
    return out


def built():
    """The commit that the binaries were built from. They must be the ones that bench/build.py made."""
    note = ROOT / "build" / "built.json"
    if not note.exists():
        sys.exit("no build/built.json: run bench/setup.sh first")
    note = json.loads(note.read_text())
    for name, want in note["sha256"].items():
        if build.digest(name) != want:
            sys.exit(f"build/{name} was not built by bench/build.py: run bench/setup.sh again")
    return note["commit"]


def run(cmd):
    return subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, text=True).stdout.strip()


def machine():
    cores, mem = os.cpu_count(), os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2**30
    if sys.platform == "darwin":
        return f"{run(['sysctl', '-n', 'machdep.cpu.brand_string'])}, {cores} cores, {mem} GB, macOS"
    return f"{platform.machine()}, {cores} cores, {mem} GB, {platform.system()}"


def save(part, data):
    (RAW / f"{part}.json").write_text(json.dumps({
        "date": datetime.date.today().isoformat(), "commit": built(), "machine": machine(),
        "docling": importlib.metadata.version("docling-slim"), "runtime": f"Python {platform.python_version()}",
        "blood": re.search(r'toolchain: "([^"]+)"', (ROOT / "package.blood").read_text())[1], "data": data}, indent=1) + "\n")


def main():
    parts = sys.argv[1:] or ["formats", "large", "batch", "folder", "cold", "memory", "size", "report"]
    RAW.mkdir(exist_ok=True)
    built()
    for arg in parts:
        part, _, names = arg.partition(":")
        if part == "report":
            report()
            continue
        print(f"== {arg}", flush=True)
        save(part, globals()[part]([n for n in names.split(",") if n]) if part in ("large", "pdf") else globals()[part]())
        if arg == "pdf":
            pdf_table()


if __name__ == "__main__":
    main()
