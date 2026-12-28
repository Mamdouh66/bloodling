"""Compare random and damaged LaTeX with docling-slim, including JSON and Markdown.

Run with the reference Python, e.g. .venv/bin/python tests/compat/fuzz_latex.py -n 1000.
Use --failures PATH to retain the first differences as JSON lines for diagnosis.
"""
import argparse
import json
import logging
import random
import subprocess
from io import BytesIO
from pathlib import Path

from scratch import limited_exports, local_output, workspace
from jobs import DATA, ROOT

WORDS = ["one", "Two words", "école", "日本", "α", "–", "1", "x", "and", "a~b", "a---b",
         r"a\%b", r"\LaTeX{}", r"\&", r"\emph{hot}", r"\alpha", r"\'{e}", r"\unknown{tag}"]
MATH = ["$x$", r"\( x^2 \)", r"$a + \frac{1}{2}$", r"\ensuremath{\eta}"]
SEP = [" ", "  ", "\n", "\n\n", "% skip\n ", " ~ ", ", "]
MACROS = ["emph", "textbf", "textit", "texttt", "title", "section", "subsection", "paragraph",
          "author", "footnote", "ref", "cite", "citep", "url", "caption", "label", "unknown"]
ENVS = ["quote", "center", "abstract", "equation", "theorem", "verbatim", "figure", "align*"]


def random_latex(rng):
    def phrase():
        return rng.choice(SEP).join(rng.choices(WORDS + MATH, k=rng.randrange(1, 6)))

    def block():
        kind = rng.randrange(6)
        if kind == 0:
            return "\\" + rng.choice(MACROS) + "{" + phrase() + "}"
        if kind == 1:
            env = rng.choice(ENVS)
            return rf"\begin{{{env}}}{phrase()}\end{{{env}}}"
        if kind == 2:
            env = rng.choice(["enumerate", "itemize", "description"])
            return rf"\begin{{{env}}}\item {phrase()}\item {phrase()}\end{{{env}}}"
        if kind == 3:
            return rf"\begin{{tabular}}{{cc}}{phrase()} & B \\ C & {phrase()}\end{{tabular}}"
        if kind == 4:
            return rf"\pair{{{phrase()}}} \pair[A]{{{phrase()}}}"
        return phrase()

    body = rng.choice(SEP).join(block() for _ in range(rng.randrange(1, 5)))
    return (r"\documentclass{article}\newcommand{\pair}[2][X]{#1:#2}\begin{document}" +
            body + r"\end{document}")


def mutated(rng, sources):
    s = rng.choice(sources)
    for _ in range(rng.randint(1, 6)):
        i = rng.randrange(len(s) + 1)
        j = i + rng.randrange(0, 15)
        s = s[:i] + rng.choice(WORDS + MATH + ["", "{", "}", "\\", "%", "]", "[", "\n\n", "$"]) + s[j:]
    return s


def expected(data, name):
    from docling.backend.latex_backend import LatexDocumentBackend as Backend
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.document import InputDocument

    doc = InputDocument(path_or_stream=BytesIO(data), format=InputFormat.LATEX, backend=Backend, filename=name)
    result = Backend(in_doc=doc, path_or_stream=BytesIO(data)).convert()
    return result.export_to_dict(coord_precision=2, confid_precision=3), result.export_to_markdown(compact_tables=True)


def compare(exe, cases, base, failures):
    out = base / "latex"
    out.mkdir(exist_ok=True)
    equal = refused = 0
    for i, source in enumerate(cases):
        path = base / f"{i}.tex"
        path.write_text(source)
        with limited_exports():
            proc = subprocess.run([exe, base, "latex", path, str(i)], capture_output=True, timeout=60)
        if proc.returncode < 0:
            raise RuntimeError(proc.stderr[-500:])
        j = out / f"{i}.json"
        m = j.with_suffix(".md")
        got = json.loads(j.read_text()) if j.exists() else {}
        actual = m.read_text() if m.exists() else ""
        path.unlink()
        for result in out.iterdir():
            result.unlink()
        try:
            want, md = expected(source.encode(), f"{i}.tex")
        except Exception:
            refused += 1
            continue
        for obj in (want, got):
            obj.pop("version", None)
        if want == got and md == actual:
            equal += 1
        elif failures is not None and failures.tell() < 16_000_000:
            failures.write(json.dumps(dict(source=source, want=want, got=got, md=md, actual=actual),
                                      ensure_ascii=False) + "\n")
    return equal, refused


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-n", type=int, default=500, help="number of documents of each kind")
    parser.add_argument("--seed", type=int, default=1246)
    parser.add_argument("--failures", type=Path)
    parser.add_argument("--no-build", action="store_true")
    opts = parser.parse_args()
    logging.disable(logging.CRITICAL)
    exe = ROOT / "build/groundtruth"
    if not opts.no_build:
        subprocess.run(["blood", "build", "docling.tools.groundtruth.main", "-o", exe], cwd=ROOT, check=True)
    rng = random.Random(opts.seed)
    sources = [p.read_text() for p in sorted((DATA / "latex/sources").glob("*.tex"))]
    sources += [random_latex(rng) for _ in range(50)]
    with workspace() as tmp:
        failures = local_output(opts.failures).open("w") if opts.failures else None
        for label, make in [("random", random_latex), ("mutated", lambda r: mutated(r, sources))]:
            equal = refused = 0
            for start in range(0, opts.n, 100):
                cases = [make(rng) for _ in range(min(opts.n - start, 100))]
                ok, bad = compare(exe, cases, Path(tmp), failures)
                equal += ok
                refused += bad
            print(f"seed {opts.seed} {label} {equal}/{opts.n - refused} equal, {refused} upstream errors", flush=True)
    if failures:
        failures.close()


if __name__ == "__main__":
    main()
