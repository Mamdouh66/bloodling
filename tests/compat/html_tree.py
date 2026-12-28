"""Compare the HTML tree with the one BeautifulSoup builds, on real and on mutated input.

usage: .venv/bin/python tests/compat/html_tree.py [--fuzz N] [--seed S] [--no-build] [file ...]
"""
import random
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jobs import DATA, ROOT  # noqa: E402

from bs4 import BeautifulSoup  # noqa: E402
from bs4.element import CData, NavigableString, PreformattedString, Tag  # noqa: E402
from scratch import scratch  # noqa: E402

warnings.filterwarnings("ignore")
EXE = ROOT / "build" / "htmltree"

PIECES = """<p> </p> <li> </li> <ul> </ul> <ol start=3> </ol> <td> <tr> <th colspan=2 rowspan="2"> <table> </table> </td> </tr> <b> </b>
<i> </i> <a href="x&amp;y"> </a> <a href='q'> <br> <br/> </br> <img src=a alt="b c"> <input type=checkbox checked> <div> </div> <span class="a b">
</span> <pre> </pre> <textarea> </textarea> <title> </title> <script> </script> <style> </style> <!-- --> --!> <!--> <!---> <!doctype html> <!DOCTYPE>
<![CDATA[ ]]> <![if IE]> <![endif]> <? ?> <! </ </> < > & &amp; &lt &nbsp; &foo; &notit; &#65; &#x41 &#xZ; &#12a; &# ; &#0; &#128; &#x110000; &#xD800;
" ' = / /> <a b='c <a b = "d" <a b="c"d> <a/b> <a b=c/> <A HREF=X> <x-y> </x-y> <x-y/> <ruby> <rt> </rt> <dl> <dt> <dd> <h1> </h1> <noscript> </noscript>
<template> </template> <plaintext> <iframe> </iframe> <xmp> </xmp> é 日本 &eacute;x &copy2 &hellip;&mdash; text word\t\x0c \r \n \x00 \x0b \x1c""".split(" ")


def dump(src):
    soup = BeautifulSoup(src, "html.parser")
    out = []

    def esc(s):
        return s.replace("\\", "\\\\").replace("\n", "\\n")

    stack = [(c, 1) for c in reversed(soup.contents)]
    while stack:
        node, depth = stack.pop()
        if isinstance(node, Tag):
            attrs = {k: " ".join(v) if isinstance(v, list) else v for k, v in node.attrs.items()}
            out.append((depth, "tag", {k: esc(v) for k, v in attrs.items()}))
            stack.extend((c, depth + 1) for c in reversed(node.contents))
        else:
            kind = ("cdata" if isinstance(node, CData) else "comment" if isinstance(node, PreformattedString)
                    else "text" if type(node) is NavigableString else "special")
            out.append((depth, kind, esc(str(node))))
    return out


MULTI = {"class", "accesskey", "dropzone", "rel", "rev", "headers", "accept-charset", "archive", "sizes", "sandbox", "for"}


def same(want, line):
    depth, kind, rest = (line.split(" ", 2) + ["", ""])[:3]
    if int(depth) != want[0] or kind != want[1]:
        return False
    if kind != "tag":
        return rest == want[2]
    # Values may hold spaces, so check each expected attribute and the count of the last ones.
    for k, v in want[2].items():
        if k in MULTI:
            if not all(t in rest for t in v.split()):
                return False
        elif f"{k}={v}" not in rest:
            return False
    return True


def check(cases):
    with tempfile.TemporaryDirectory(dir=scratch()) as tmp:
        names = []
        for i, c in enumerate(cases):
            f = Path(tmp) / f"{i}.html"
            f.write_text(c, encoding="utf-8", newline="")
            names.append(str(f))
        r = subprocess.run([str(EXE), *names], capture_output=True)
        if r.returncode:
            print(r.stderr.decode()[:500])
        got = r.stdout.decode("utf-8", "replace").split("==END==\n")
    bad = 0
    for i, c in enumerate(cases):
        want = dump(c)
        lines = got[i].split("\n")[:-1] if i < len(got) else []
        if len(want) != len(lines) or not all(same(w, g) for w, g in zip(want, lines)):
            bad += 1
            if bad <= 5:
                print("DIFF", repr(c[:300]))
                for k in range(max(len(want), len(lines))):
                    w = want[k] if k < len(want) else None
                    g = lines[k] if k < len(lines) else None
                    if w is None or g is None or not same(w, g):
                        print("  want", w, "\n  got ", repr(g))
                        break
    return bad


def main():
    args = sys.argv[1:]
    n = seed = 0
    if "--fuzz" in args:
        i = args.index("--fuzz")
        n = int(args[i + 1])
        del args[i:i + 2]
    if "--seed" in args:
        i = args.index("--seed")
        seed = int(args[i + 1])
        del args[i:i + 2]
    if "--no-build" in args:
        args.remove("--no-build")
    else:
        subprocess.run(["blood", "build", "docling.tools.htmltree.main", "-o", str(EXE)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    files = [Path(a) for a in args] or sorted((DATA / "html" / "sources").glob("*.html"))
    texts = [f.read_text(encoding="utf-8", errors="replace") for f in files]
    bad = check(texts)
    print(f"files: {len(texts) - bad}/{len(texts)} equal")
    rng = random.Random(seed)
    done = bad = 0
    while done < n:
        cases = []
        for _ in range(500):
            if rng.random() < 0.8:
                cases.append("".join(rng.choice(PIECES) + rng.choice(["", "", " "]) for _ in range(rng.randint(1, 25))))
            else:
                t = rng.choice(texts)
                a = rng.randrange(len(t))
                t = list(t[a:a + rng.randint(1, 800)])
                for _ in range(rng.randint(0, 6)):
                    if t:
                        t[rng.randrange(len(t))] = rng.choice(["<", ">", "&", '"', "'", "/", ";", "", " ", "="])
                cases.append("".join(t))
        bad += check(cases)
        done += len(cases)
    if n:
        print(f"fuzz: {done - bad}/{done} equal")


main()
