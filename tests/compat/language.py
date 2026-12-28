"""Compare the code language detection with upstream on random snippets.

    .venv/bin/python tests/compat/language.py build/language_probe [cases] [seed]
"""

import random
import subprocess
import sys
import tempfile

from docling.utils.code_language import detect_code_language
from scratch import scratch  # noqa: E402

PIECES = """select from where join group by order insert into values update set delete create table view index
database if not exists as alter add drop modify rename def elif __name__ import package main func fmt.Print
fmt.Println fmt.Printf fn let mut println! -> => public private protected readonly static void string number
boolean [] ( ) { } [ ] ; : , = . * < > / | std:: cout template namespace int printf scanf #include <?php
<!doctype html </html> <head> <body </body> FROM RUN CMD COPY ADD ENV WORKDIR ENTRYPOINT EXPOSE
import\tjava. System.out.print using System Console.Write Console.WriteLine console.log require module.exports
document.getElementById document.querySelector #!/bin/bash #!/usr/bin/env python3.11 #! zsh sh node perl ruby
canvas myvalues x foo bar_1 é ß 7 0 -1 1.5e3 "a" "b": null true NaN \\" \\u00e9 null, a.b.c \u00a0 \u2028""".split(" ")
PIECES += ["select a", "from b", "group by", "order by", "create table", "create view", "if not exists", "drop index", "if exists",
           "insert into t", "insert into tvalues", "update t set", "delete from t", "alter table t", "create table canvas", "as",
           "def f(a)", "def f(", ") -> x:", "func (a *b)", "func (a b)", "fn main(", "fn go", "int main(", "public static void main",
           "namespace a.b", "from x import", "private x:", ": string[]", ": number", '{"a": [1, 2]}', "[1]"]
SPACES = [" ", " ", " ", "", "\n", "\n", "  ", "\t", "\n\n", "\r\n", "\u00a0"]


def snippet(rng):
    out = []
    for _ in range(rng.randint(1, 14)):
        piece = rng.choice(PIECES).strip("\n")
        if rng.random() < 0.15:
            piece = piece.upper()
        out.append(piece + rng.choice(SPACES))
    return "".join(out)


def main():
    probe = sys.argv[1]
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 100_000
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    cases = [snippet(rng) for _ in range(count)]
    with tempfile.NamedTemporaryFile(dir=scratch()) as f:
        f.write(b"".join(c.encode() + b"\0" for c in cases))
        f.flush()
        got = subprocess.run([probe, f.name], capture_output=True, check=True).stdout.decode().split("\n")[:-1]
    assert len(got) == count
    bad = 0
    seen = {}
    for case, mine in zip(cases, got):
        want = detect_code_language(case).value
        want = "" if want == "unknown" else want
        seen[want] = seen.get(want, 0) + 1
        if want != mine:
            bad += 1
            if bad <= 10:
                print(f"want {want!r} got {mine!r}: {case!r}")
    print(f"{count - bad}/{count} match", dict(sorted(seen.items())))
    sys.exit(bad > 0)


main()
