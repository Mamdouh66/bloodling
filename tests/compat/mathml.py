"""Compare our MathML with docling's (latex2mathml), equation by equation.

    .venv/bin/python tests/compat/mathml.py [--count N] [--seed N] [--show N]

Equations come from every `$$...$$` in upstream's test data, from a list below, and from a generator that
nests random commands and breaks some of the results on purpose.
"""

import argparse
import html
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree.ElementTree import tostring

import latex2mathml.converter
from latex2mathml import commands
from latex2mathml.symbols_parser import SYMBOLS
from scratch import scratch  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = re.compile(r"&amp;(#x[0-9A-Fa-f]+;)")

HAND = r"""
x
\frac{a}{b}
\sqrt[3]{x+1}
\sum_{i=0}^{n} i^2
\int_0^\infty e^{-x^2} dx
\begin{matrix}a&b\\c&d\end{matrix}
\begin{cases}x & y>0\\ z & \text{else}\end{cases}
\begin{array}{c|cc}1&2&3\\\hline 4&5&6\end{array}
\begin{align}a&=b\\c&=d\nonumber\end{align}
\begin{align*}a&=b\\c&=d\end{align*}
\left(\frac{a}{b}\right)^2
\left.\frac{a}{b}\right|_0
\binom{n}{k}
a \over b
{a \choose b}
\overbrace{a+b}^{n}
\underbrace{a+b}_{n}
\xrightarrow[under]{over}
\mathbf{x}\mathbb{R}\mathcal{L}
\lim_{x \to 0} f(x)
\operatorname{foo}(x)
\hbox{if $x>0$ then}
f'''(x)
x'_1^2
\not\in \not= \not a
\newcommand{\foo}[2]{#1+#2}\foo{a}{b}
\def\bar{x}\bar
\sideset{_1^2}{_3^4}\prod
\skew{4}\hat{A}
\genfrac{(}{)}{0pt}{}{n}{k}
\color{red} x + y
\textcolor{red}{x}
\boxed{x}
\LaTeX \TeX
\unicode{x263a}
\bra{x}\ket{y}\braket{z}
\substack{a\\b}
\begin{split}a&=b\end{split}
\big( \Big) \bigg[ \Bigg]
\hspace{1em} \kern1em \mkern3mu
\phantom{x} \vphantom{x} \hphantom{x}
\tag{1} \tag*{2}
\mod n \pmod{n} \bmod \pod{n}
12.5 3,4 .5 1.2.3
% a comment
a % comment
\{ \} \| \, \; \! \:
"""


def expected(latex, inline):
    """What `docling_core.transforms.serializer.html` writes; `None` where it falls back to `<pre>`."""
    try:
        element = latex2mathml.converter.convert_to_element(latex, display="inline" if inline else "block")
        text = REFERENCE.sub(r"&\1", tostring(element, encoding="unicode"))
    except RecursionError:
        return "recursion"
    except Exception:
        return None
    escaped = html.escape(latex, quote=False)
    return text.removesuffix("</math>") + f'<annotation encoding="TeX">{escaped}</annotation></math>'


class Generator:
    def __init__(self, rng):
        self.rng = rng
        names = [v for k, v in vars(commands).items() if isinstance(v, str) and v.startswith("\\")]
        self.commands = sorted(set(names) | {k for k in commands.CONVERSION_MAP} | set(commands.LOCAL_FONTS) | set(commands.GLOBAL_FONTS))
        self.symbols = sorted(SYMBOLS)
        self.environments = ["matrix", "pmatrix", "bmatrix", "Bmatrix", "vmatrix", "Vmatrix", "smallmatrix", "cases", "split",
                             "align", "align*", "array", "equation", "foo", "matrix*"]

    def atom(self):
        r = self.rng
        return r.choice([
            lambda: r.choice("abcxyzABC"), lambda: str(r.randrange(200)), lambda: r.choice("+-=<>,.;:!?/|()[]'*~&\"@"),
            lambda: r.choice(self.symbols) + " ", lambda: r.choice(self.commands) + " ", lambda: r.choice(["é", "中", "٣", "𝑥", "α", " ", "  "]),
            lambda: r.choice(["\\alpha ", "\\beta ", "\\sum ", "\\int ", "\\lim ", "\\to ", "\\infty ", "\\cdot ", "\\ ", "\\\\"]),
            lambda: r.choice(["1em", "2pt", "3", "-1", "red", "#fff"]),
        ])()

    def make(self, depth):
        r = self.rng
        if depth <= 0:
            return self.atom()
        g = lambda: self.make(depth - r.randrange(1, 3))
        kind = r.randrange(16)
        if kind < 4:
            return "".join(g() for _ in range(r.randrange(1, 4)))
        if kind == 4:
            return g() + r.choice("_^") + "{" + g() + "}"
        if kind == 5:
            return g() + "_{" + g() + "}^{" + g() + "}"
        if kind == 6:
            return "\\frac{" + g() + "}{" + g() + "}"
        if kind == 7:
            return r.choice(self.commands) + "{" + g() + "}"
        if kind == 8:
            return r.choice(self.commands) + "{" + g() + "}{" + g() + "}"
        if kind == 9:
            return r.choice(self.commands) + "[" + g() + "]{" + g() + "}"
        if kind == 10:
            left = r.choice(["(", "[", ".", "|", "\\{", "\\langle ", "\\lbrace ", "\\Vert "])
            right = r.choice([")", "]", ".", "|", "\\}", "\\rangle ", "\\rbrace "])
            return "\\left" + left + g() + (r.choice(["\\middle|", ""]) + g()) + "\\right" + right
        if kind == 11:
            name = r.choice(self.environments)
            option = r.choice(["", "", "{c|c}", "{rl}", "[r]", "{l|c|r}", "[c|r]"])
            rows = []
            for _ in range(r.randrange(1, 4)):
                rows.append(r.choice(["", "", "\\hline ", "\\hdashline ", "\\hfil "]) + "&".join(g() for _ in range(r.randrange(1, 4)))
                            + r.choice(["", "", "\\nonumber ", "\\hfil ", "\\notag "]))
            return "\\begin{" + name + "}" + option + r.choice(["\\\\", "\\\\ ", "\\cr "]).join(rows) + r.choice(["", "\\\\"]) + "\\end{" + name + "}"
        if kind == 12:
            return "{" + g() + r.choice(["\\over ", "\\atop ", "\\choose ", "\\brack ", "\\brace ", "\\above 1pt "]) + g() + "}"
        if kind == 13:
            return "{" + g() + "}"
        if kind == 14:
            name = r.choice(["\\foo", "\\bar", "\\x"])
            args = r.randrange(0, 3)
            body = g() + "".join(f"#{i + 1}" for i in range(args))
            define = r.choice([f"\\newcommand{{{name}}}[{args}]{{{body}}}", f"\\newcommand{{{name}}}{{{body}}}", f"\\def{name}{{{body}}}",
                               f"\\def{name}#1{{{body}}}", f"\\DeclareMathOperator{{{name}}}{{{body}}}",
                               f"\\newenvironment{{foo}}[{args}]{{{g()}}}{{{g()}}}"])
            return define + name + " " + "".join("{" + g() + "}" for _ in range(args))
        return g() + "'" * r.randrange(1, 5) + g()

    def equation(self):
        s = self.make(self.rng.randrange(0, 6))
        if self.rng.random() < 0.25 and s:
            for _ in range(self.rng.randrange(1, 4)):
                i = self.rng.randrange(len(s) + 1)
                s = self.rng.choice([s[:i] + s[i + 1:], s[:i] + self.rng.choice("{}\\_^&$%[]#' ") + s[i:], s[:i], s[i:] or s])
        return s.replace("\0", "")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--show", type=int, default=10)
    args = parser.parse_args()
    cases = [(s, i) for s in HAND.strip("\n").split("\n") for i in (True, False)]
    for path in sorted((ROOT / ".local-ref").glob("*/*.md")):
        for m in re.finditer(r"\$\$?(.+?)\$\$?", path.read_text(errors="replace")):
            cases.append((m[1], False))
    known = len(cases)
    make = Generator(random.Random(args.seed))
    while len(cases) < known + args.count:
        cases.append((make.equation(), make.rng.random() < 0.5))
    sys.setrecursionlimit(4000)
    with tempfile.NamedTemporaryFile(dir=scratch()) as f:
        f.write(b"".join(s.encode("utf-8", "replace") + b"\0" + (b"i" if inline else b"b") for s, inline in cases))
        f.flush()
        ours = subprocess.run([ROOT / "build/math-probe", f.name], stdout=subprocess.PIPE, check=True).stdout.decode().split("\0")
    good = failed = deep = shown = 0
    if len(ours) != len(cases) + 1:
        sys.exit(f"{len(ours) - 1} results for {len(cases)} equations")
    for (latex, inline), got in zip(cases, ours):
        want = expected(latex, inline)
        if want == "recursion":
            deep += 1
        elif want == (None if got == "!" else got):
            good += 1
            failed += want is None
        elif shown < args.show:
            shown += 1
            a, b = want or "(error)", "(error)" if got == "!" else got
            at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            print(f"--- {latex!r}\n  want ..{a[max(0, at - 60):at + 100]}\n  got  ..{b[max(0, at - 60):at + 100]}")
    print(f"{good}/{len(cases) - deep} equal ({failed} of them errors on both sides; {known} not generated; "
          f"{deep} more overflow Python's stack)")
    return good != len(cases) - deep


if __name__ == "__main__":
    sys.exit(main())
