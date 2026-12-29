"""Checks of the command itself on a real disk: links, name clashes, standard output, --from and bad arguments.

usage: python3 tests/compat/command.py [EXE]
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from scratch import workspace

ROOT = Path(__file__).resolve().parents[2]


def main():
    exe = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "build/bloodling").resolve()

    def run(*args, code=0):
        r = subprocess.run([exe, *args], capture_output=True, timeout=20)
        assert r.returncode == code, r
        return r.stdout.decode(), r.stderr.decode()

    with workspace() as tmp:
        os.chdir(tmp)
        os.environ["BLOODLING_MODELS"] = str(Path(tmp) / "no-models")
        os.environ.pop("BLOODLING_PDFIUM", None)

        def files(folder, **names):
            Path(folder).mkdir(parents=True)
            for name, text in names.items():
                (Path(folder) / name.replace("_", ".")).write_text(text)

        # The output of one input would be another input.
        files("own", a_txt="one", a_html="<p>two</p>", a_txt_md="three")
        out, err = run("own/a.txt", "own/a.html", "own/a.txt.md", "--output", "own", code=1)
        assert "own/a.txt: the output would replace the input file own/a.txt.md" in err, err
        assert Path("own/a.txt.md").read_text() == "three"
        assert Path("own/a.html.md").read_text().strip() == "two", err

        # A link in the input folder leads to where the output would go.
        files("target", a_md="precious *text*")
        files("linked", b_md="other")
        Path("linked/a.md").symlink_to("../target/a.md")
        for source, done in (("linked/a.md", False), ("linked", True)):
            out, err = run(source, "--output", "target", code=1)
            assert "the output would replace the input file target/a.md" in err, err
            assert Path("target/a.md").read_text() == "precious *text*"
            assert Path("target/b.md").exists() == done

        # Names that are one file on most Macs.
        files("case", UPPER_txt="one", upper_md="two")
        run("case", "--output", "case-out")
        texts = {p.name: p.read_text().strip() for p in Path("case-out").iterdir()}
        assert texts == {"UPPER.txt.md": "one", "upper.md.md": "two"}, texts

        # The output folder is inside the input folder, but named through a link.
        files("nested", a_html="<p>one</p>")
        files("nested/results", old_md="old")
        Path("link").symlink_to("nested/results")
        for _ in range(2):
            out, err = run("nested", "--output", "link")
            assert err == "converted 1 of 1 file\n", err
        assert sorted(p.name for p in Path("nested/results").iterdir()) == ["a.md", "old.md"]

        # Several outputs on standard output are separate lines, one is not changed.
        files("two", a_md="one", b_md="two")
        assert run("two/a.md", "--output", "-")[0] == "one"
        assert run("two", "--output", "-")[0] == "one\ntwo\n"
        text = run("two", "--to", "json", "--output", "-")[0]
        first, end = json.JSONDecoder().raw_decode(text)
        assert first["name"] == "a" and text[end] == "\n" and json.loads(text[end:])["name"] == "b"
        text = run("two/a.md", "--to", "json", "--to", "md", "--output", "-")[0]
        first, end = json.JSONDecoder().raw_decode(text)
        assert first["name"] == "a" and text[end:] == "\none\n", text[end:]

        # --abort-on-error also counts an input that is not there.
        out, err = run("missing.md", "two/a.md", "--abort-on-error", "--output", "aborted", code=1)
        assert err == "error: missing.md: cannot find this file\n" and not Path("aborted/a.md").exists(), err
        run("missing.md", "two/a.md", "--output", "aborted", code=1)
        assert Path("aborted/a.md").exists()

        # --from leaves other files of a folder out. A file that was named is an error.
        files("mixed", a_md="one", b_html="<p>two</p>", c_pdf="%PDF-1.4")
        Path("mixed/~$c.docx").write_bytes(b"lock")
        out, err = run("mixed", "--from", "md", "--output", "mixed-out")
        assert err == "converted 1 of 1 file; left out 2 files of other types (1 PDF, 0 images)\n", err
        out, err = run("mixed/b.html", "--from", "md", "--output", "mixed-out", code=1)
        assert "--from does not include this format" in err, err

        # What --from leaves out is still not replaced, and the content of a file decides.
        files("kept", a_html="<p>new</p>", a_md="original", b_html="<p>two</p>", notes_txt="only text", page_txt="<html><p>page</p></html>")
        out, err = run("kept", "--from", "html", "--output", "kept", code=1)
        assert "kept/a.html: the output would replace the input file kept/a.md" in err and "converted 2 of 3 files, 1 failed" in err, err
        assert Path("kept/a.md").read_text() == "original" and Path("kept/b.md").exists() and Path("kept/page.md").exists()

        # A PDF file with another name is one, too, and it is left out like the others when nothing can read it.
        files("disguised", real_pdf="%PDF-1.4", fake_txt="%PDF-1.4")
        out, err = run("disguised", "--from", "pdf", "--output", "disguised-out")
        assert err == "converted 0 of 0 files; left out 2 files of other types (1 PDF, 0 images)\n", err

        # Several files go through another process, which gets every argument as it is.
        out, err = run("two/a.md", "two/b.md", "--output", "--pdf-password=x")
        assert Path("--pdf-password=x/a.md").read_text() == "one" and not Path("--pdf-password=").exists(), err

        # Links: to a folder as an input, to nothing, and to the output folder inside the input folder.
        Path("shortcut").symlink_to("two")
        assert run("shortcut", "--output", "-")[0] == "one\ntwo\n"
        Path("broken.txt").symlink_to("gone.txt")
        run("broken.txt", "two/a.md", "--abort-on-error", "--output", "stopped", code=1)
        assert not Path("stopped/a.md").exists()
        files("alias", a_html="<p>one</p>")
        Path("alias/generated").mkdir()
        Path("alias/output.md").symlink_to("generated")
        out, err = run("alias", "--output", "alias/output.md")
        assert err == "converted 1 of 1 file\n", err

        # A name that is not text must not turn into the name of another file.
        Path("bad\ufffd.md").write_text("another file")
        out, err = run(b"bad\xff.md", "--output", "-", code=2)
        assert not out and err.startswith("error: an argument is not valid UTF-8"), err

        # --help shows one default for --num-threads, and models download refuses unknown --ocr-lang with exit code 2.
        help_out, _ = run("--help")
        assert "[default: one for each core]" in help_out and "[default: 0]" not in help_out, help_out
        out, err = run("models", "download", "--ocr-lang", "klingon", code=2)
        assert not out and "klingon" in err, err
        os.chdir(ROOT)
    print("The command keeps its inputs, names its outputs apart and separates them on standard output.")


if __name__ == "__main__":
    main()
