"""Damages test files in many ways and checks that bloodling ends with an error or an output, never a crash or a hang.

usage: python3 tests/compat/hostile.py [--rounds N] [--seed N] [--keep DIR] [format ...]

Each round makes a folder of damaged files and converts it with one command to all outputs. If that command dies, runs
over the time limit or uses too much memory, the file that does it is searched for and kept in DIR.
Everything it writes is under .local-out/ and goes away after each round, also when the script is stopped.
"""
import argparse
import io
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jobs import DATA, PATTERNS, ROOT  # noqa: E402

EXE = Path(os.environ.get("DOCLING_EXE", ROOT / "build" / "bloodling"))
BATCH = 120
SECONDS = 60
MEMORY = 2 << 30
RUNNING = []


def stop(*_):
    """Leave no process and, through the `with` in main, no files behind."""
    for p in RUNNING:
        p.kill()
    sys.exit(143)
NUMBERS = [b"0", b"-1", b"1", b"2147483647", b"4294967295", b"4294967296", b"18446744073709551615", b"99999999999999999999999", b"1e308",
           b"NaN", b"", b"1048576", b"65536", b"16385", b"A1:XFD1048576", b"XFD1048576", b"\xd9\xa3", b"0.0000001"]


def edit_text(r, s):
    """Change markup: numbers, tags, copies of pieces, nesting, bytes."""
    s = bytearray(s)
    for _ in range(r.randrange(1, 6)):
        kind = r.randrange(10)
        n = len(s)
        if n < 4:
            break
        i = r.randrange(n)
        if kind < 3:
            found = [m.span(1) for m in re.finditer(rb'"([-+]?[0-9][0-9.:A-Z]*)"', bytes(s[max(0, i - 20000):i + 20000]))]
            if found:
                a, b = r.choice(found)
                base = max(0, i - 20000)
                s[base + a:base + b] = r.choice(NUMBERS)
        elif kind == 3:
            tags = [m.span() for m in re.finditer(rb"<[^<>]{1,200}>", bytes(s[max(0, i - 5000):i + 5000]))]
            if tags:
                a, b = r.choice(tags)
                base = max(0, i - 5000)
                piece = bytes(s[base + a:base + b])
                s[base + a:base + b] = r.choice([b"", piece * 2, piece * r.choice([50, 3000]), piece.replace(b"<", b"</", 1)])
        elif kind == 4:
            j = min(n, i + r.randrange(1, 3000))
            piece = bytes(s[i:j])
            s[i:i] = piece * r.choice([1, 2, 30])
        elif kind == 5:
            del s[i:i + r.randrange(1, 2000)]
        elif kind == 6:
            for _ in range(r.randrange(1, 20)):
                s[r.randrange(len(s))] = r.randrange(256)
        elif kind == 7:
            s[i:i] = r.choice([b"\x00", b"\xff\xfe", b"\xed\xa0\x80", b"&#0;", b"&#x110000;", b"&lol;", b"<!--", b"]]>", b"<![CDATA[", b"\xe2\x80\xa8",
                               b"<!DOCTYPE a [<!ENTITY b 'cc'>]>", b"{", b"}", b"$", b"\\begin{a}", b"[[", b"|" * 500, b"> " * 300, b"* " * 300, b"`" * 999])
        elif kind == 8:
            s = s[:i]
        else:
            j, k = sorted((r.randrange(n), r.randrange(n)))
            s[i:i] = s[j:min(k, j + 5000)]
        if len(s) > 4_000_000:
            break
    return bytes(s)


TAG = re.compile(rb"<([\w:.-]+)([^<>]*?)(/?)>")
SPANS = [b' table:number-rows-repeated="%d"', b' table:number-columns-repeated="%d"', b' table:number-columns-spanned="%d" table:number-rows-spanned="2"',
         b' table:number-rows-spanned="%d"', b' gridSpan="%d"', b' rowSpan="%d"', b' colspan="%d"', b' rowspan="%d"', b' morerows="%d"', b' text:c="%d"', b' lvl="%d"']


def edit_tree(r, s):
    """Change XML but keep it well formed, so that converters see it: wrap an element in copies of its own tag, move or repeat it, or add a span."""
    def element():
        for _ in range(8):
            m = TAG.search(s, r.randrange(max(1, len(s))))
            if not m:
                continue
            if m.group(3):
                return m, m.end()
            depth = 0
            for k in re.compile(rb"<(/?)" + re.escape(m.group(1)) + rb"(?![\w:.-])[^<>]*?(/?)>").finditer(s, m.start(), m.start() + 60000):
                depth += -1 if k.group(1) else 0 if k.group(2) else 1
                if depth <= 0:
                    return m, k.end()
        return None, 0

    for _ in range(r.randrange(1, 5)):
        m, end = element()
        if not m:
            continue
        a, piece, kind = m.start(), s[m.start():end], r.randrange(5)
        if kind == 0:
            s = s[:a] + s[end:]
        elif kind == 1:
            s = s[:end] + piece * r.choice([1, 2, 40]) + s[end:]
        elif kind == 2 and not m.group(3):
            n = r.choice([1, 3, 90, 200, 1500])
            s = s[:a] + m.group(0) * n + piece + (b"</" + m.group(1) + b">") * n + s[end:]
        elif kind == 3:
            other, _ = element()
            if other and not other.group(3):
                s = s[:other.end()] + piece + s[other.end():]
        else:
            at = m.end() - 1 - len(m.group(3))
            s = s[:at] + r.choice(SPANS) % r.choice([0, 2, 9, 1000, 70000, 1 << 31, 1 << 64]) + s[at:]
    return s


def edit_zip(r, data):
    """Change one or two members of an archive, and sometimes the archive itself."""
    try:
        src = zipfile.ZipFile(io.BytesIO(data))
        names = [i for i in src.infolist() if not i.is_dir()]
        texts = [i for i in names if i.filename.lower().endswith((".xml", ".rels", ".xhtml", ".html", ".opf", ".ncx"))]
        if not texts:
            return edit_text(r, data)
        main = [i for i in texts if re.search(r"document|content|workbook|sheet|slide|styles|numbering|shared|rels|footnotes", i.filename)]
        chosen = {r.choice(main or texts).filename for _ in range(r.randrange(1, 3))}
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", r.choice([zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED])) as dst:
            for i in names:
                body = src.read(i)
                if i.filename in chosen:
                    if r.random() < 0.05:
                        continue
                    body = edit_tree(r, body) if r.random() < 0.4 else edit_text(r, body)
                elif r.random() < 0.01:
                    continue
                dst.writestr(i.filename, body)
        data = out.getvalue()
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, zipfile.error, OSError, ValueError):
        pass
    if r.random() < 0.15:
        b = bytearray(data)
        for _ in range(r.randrange(1, 8)):
            i = r.randrange(max(0, len(b) - 3000), len(b)) if r.random() < 0.7 else r.randrange(len(b))
            b[i] = r.randrange(256)
        data = bytes(b[:r.randrange(len(b))] if r.random() < 0.2 else b)
    return data


def run(paths, out):
    """Convert the files. Returns what went wrong, or None, and how long it took."""
    cmd = [str(EXE), *map(str, paths), "-q", "--output", str(out)]
    for t in ("md", "json", "html", "text", "chunks"):
        cmd += ["--to", t]
    cmd += ["--max-output", "50"]
    begin = time.time()
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    RUNNING.append(p)
    ended, why = threading.Event(), []

    def watch():
        """Stop the command when it takes too long or too much memory."""
        while not ended.wait(0.1):
            rss = subprocess.run(["ps", "-o", "rss=", "-p", str(p.pid)], capture_output=True, text=True).stdout.strip()
            if time.time() - begin > SECONDS:
                why.append("time limit")
            elif rss and int(rss) * 1024 > MEMORY:
                why.append(f"{int(rss) >> 10} MB")
            if why:
                p.kill()
                return

    watcher = threading.Thread(target=watch)
    watcher.start()
    err = p.stderr.read()
    _, status, usage = os.wait4(p.pid, 0)
    ended.set()
    watcher.join()
    RUNNING.remove(p)
    p.returncode = status
    took = time.time() - begin
    shutil.rmtree(out, ignore_errors=True)
    peak = usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    if os.WIFSIGNALED(status):
        return (why[0] if why else f"signal {os.WTERMSIG(status)}: {err[-300:].decode(errors='replace')}"), took, peak
    if os.WEXITSTATUS(status) not in (0, 1):
        return f"exit {os.WEXITSTATUS(status)}: {err[-300:].decode(errors='replace')}", took, peak
    if b"converter crashed" in err:  # the command goes on after a crash and names the file
        return "crash", took, peak
    if peak > MEMORY:
        return f"{peak >> 20} MB", took, peak
    return None, took, peak


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--keep", type=Path, default=ROOT / ".local-out" / "hostile")
    parser.add_argument("formats", nargs="*")
    args = parser.parse_args()
    r = random.Random(args.seed)
    seeds = {}
    for f in args.formats or PATTERNS:
        if f == "json":  # upstream has one, a large one: use our own output for its DOCX files
            continue
        files = [p for pat in PATTERNS[f] for p in sorted((DATA / f / "sources").rglob(pat)) if p.stat().st_size < 600_000]
        seeds[f] = [(p.suffix, p.read_bytes()) for p in files]
    found, total, slowest, largest = 0, 0, 0.0, 0
    signal.signal(signal.SIGTERM, stop)
    (ROOT / ".local-out").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".local-out", prefix="hostile-") as t:
        t = Path(t)
        if "json" in (args.formats or PATTERNS):
            subprocess.run([EXE, DATA / "docx" / "sources", "--to", "json", "-q", "--output", t / "json"], check=True)
            seeds["json"] = [(".json", p.read_bytes()) for p in sorted((t / "json").iterdir()) if p.stat().st_size < 600_000]
            shutil.rmtree(t / "json")
        for n in range(args.rounds):
            folder = t / "in"
            folder.mkdir()
            paths = []
            for k in range(BATCH):
                fmt = r.choice(list(seeds))
                suffix, data = r.choice(seeds[fmt])
                data = edit_zip(r, data) if data[:2] == b"PK" else edit_tree(r, data) if b"<?xml" in data[:99] and r.random() < 0.4 else edit_text(r, data)
                paths.append(folder / f"{fmt}-{args.seed}-{n}-{k}{suffix}")
                paths[-1].write_bytes(data)
            total += len(paths)
            problem, took, peak = run(paths, t / "out")
            slowest, largest = max(slowest, took), max(largest, peak)
            if problem or took > 15:
                print(f"round {n}: {problem or 'slow'} ({took:.1f} s)", flush=True)
                for p in paths:
                    one, took, peak = run([p], t / "out")
                    if one or took > 5:
                        found += 1
                        args.keep.mkdir(parents=True, exist_ok=True)
                        shutil.copy(p, args.keep / p.name)
                        print(f"  {p.name}: {one or 'slow'} ({took:.1f} s, {peak >> 20} MB)", flush=True)
            shutil.rmtree(folder)
    print(f"{total} damaged files, {found} findings; slowest batch {slowest:.1f} s, largest {largest >> 20} MB")
    return found > 0


if __name__ == "__main__":
    sys.exit(main())
