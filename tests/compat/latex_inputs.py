"""Check confinement and resource limits with real sidecars and hostile sources.

Run after building docling.tools.groundtruth.main as build/groundtruth.
"""
import os
import subprocess
from pathlib import Path

from scratch import limited_exports, workspace
from jobs import ROOT


def check(base: Path):
    folder = base / "doc"
    (folder / "sections").mkdir(parents=True)
    (base / "latex").mkdir()
    (base / "outside.tex").write_text("outside content")
    (folder / "jump.tex").symlink_to(base / "outside.tex")
    (folder / "dir").symlink_to(base)
    os.mkfifo(folder / "pipe.tex")
    (folder / "sections/start.tex").write_text(r"\input{sections/start}inside content")
    main = folder / "main.tex"
    main.write_text(r"""
\begin{document}
\input{sections/start}
\input{pipe}
\input{../outside}
\include{dir/outside}
\input{jump}
\input{missing}
\end{document}
""")
    exe = ROOT / "build/groundtruth"
    subprocess.run([exe, base, "latex", main, "safe"], timeout=5, check=True)
    assert (base / "latex/safe.md").read_text() == "inside content"

    for path in (base / "latex").iterdir():
        path.unlink()

    definitions = [r"\newcommand{\dup}[1]{#1#1}", r"\newcommand{\root}{x}"]
    last = "root"
    for i in range(24):
        key = "step" + chr(ord("a") + i)
        definitions.append(r"\newcommand{" + "\\" + key + "}{" + ("\\" + last) * 2 + "}")
        last = key
    hostile = [
        "".join(definitions) + r"\begin{document}" + "\\" + last + r"\end{document}",
        r"\newcommand{\bomb}[1]{\bomb{#1#1}}\bomb{x}",
        r"\newcommand{\oarg}[1][a]{#1}" + r"\oarg[" * 30000,
        r"\newcommand{" * 100000,
        r"\def\x" * 200000,
        "{" * 100000,
        r"\begin{document}" * 100000,
        r"\begin{equation}x" * 100000,
        r"\section{Title} \begin{verbatim}" + "{" * 100000,
        r"\begin{tabular}{cc}\multicolumn{9999999999999}{l}{X} & Y\end{tabular}",
    ]
    for i, source in enumerate(hostile):
        main.write_text(source)
        proc = subprocess.run([exe, base, "latex", main, "hostile"], timeout=10, capture_output=True)
        if proc.returncode not in (0, 1) or (proc.returncode and b"TooLarge" not in proc.stderr):
            raise AssertionError((i, proc.returncode, proc.stderr[-500:]))
        for path in (base / "latex").iterdir():
            path.unlink()
    print(f"Confined includes and {len(hostile)} hostile inputs passed")


if __name__ == "__main__":
    with workspace() as tmp, limited_exports():
        check(Path(tmp))
