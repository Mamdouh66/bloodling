"""Run heavy -- python3 tests/compat/folder.py after building build/bloodling --release."""
import argparse
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / ".upstream/tests/data"
SAMPLES = [
    "docx/sources/word_tables.docx",
    "pptx/sources/powerpoint_run_hyperlink.pptx",
    "xlsx/sources/xlsx_05_table_with_title.xlsx",
    "html/sources/example_01.html",
    "md/sources/blocks.md",
    "csv/sources/csv-comma.csv",
    "webvtt/sources/webvtt_example_01.vtt",
    "asciidoc/sources/asciidoc_01.asciidoc",
]
OTHER = ["pdf/sources/acroform_sample.pdf"] * 2 + ["asciidoc/sources/rename-bookmark-menu.png"] * 3


def make_folder(target_dir, count, damaged_share, seed):
    """Return (good, bad) paths. The count includes up to five omitted files, in neither list."""
    if count < 0 or not 0 <= damaged_share <= 1:
        raise ValueError("invalid count or damaged share")
    root = Path(target_dir)
    root.mkdir(exist_ok=True, parents=True)
    if any(root.iterdir()):
        raise ValueError("expected an empty directory")
    rng = random.Random(seed)
    damaged = round(count * damaged_share)
    omitted = min(count - damaged, len(OTHER), count // 20)
    slots = list(range(count))
    rng.shuffle(slots)
    good, bad = [], []
    word = (DATA / SAMPLES[0]).read_bytes()
    for i, slot in enumerate(slots):
        folder = root / f"group-{slot % 100:02}"
        folder.mkdir(exist_ok=True)
        stem = f"document-{slot:05}"
        if i < omitted:
            source = DATA / OTHER[i]
            shutil.copyfile(source, folder / (stem + source.suffix))
        elif i < omitted + damaged:
            kind = (i - omitted) % 7
            path = folder / (stem + ".docx")
            if kind == 0:
                path.write_bytes(word[:len(word) // 2])
            elif kind == 1:
                flip = bytearray(word)
                flip[flip.rindex(b"PK\x05\x06")] ^= 255
                path.write_bytes(flip)
            elif kind == 2:
                path.touch()
            elif kind == 3:
                shutil.copyfile(DATA / SAMPLES[4], path)
            elif kind == 4:
                path.write_bytes(b"not a ZIP")
            elif kind == 5:
                path.write_bytes(word)
                path.chmod(0)
            else:
                path.symlink_to("missing.docx")
            bad.append(path)
        else:
            k = len(good)
            source = DATA / (SAMPLES[k] if k < 2 else rng.choice(SAMPLES))
            if k < 2:
                stem = "shared"
            elif k == 2:
                stem = "Grüße mit Leerzeichen \U0001f4c4"
            path = folder / (stem + source.suffix)
            shutil.copyfile(source, path)
            good.append(path)
    return good, bad


def run(cmd, stop=None, timeout=90):
    """Use files for both streams so that a full pipe cannot stall wait4."""
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        start = time.monotonic()
        proc = subprocess.Popen(cmd, stdout=stdout, stderr=stderr)
        sent = None
        try:
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    proc.returncode = os.waitstatus_to_exitcode(status)
                    break
                now = time.monotonic()
                if stop and sent is None and stop[0].exists() and next(stop[0].glob("*.md"), None):
                    proc.send_signal(stop[1])
                    sent = now
                if now - start > timeout or (sent and now - sent > 3):
                    raise TimeoutError(cmd)
                time.sleep(0.005)
        finally:
            if proc.returncode is None:
                proc.terminate()
                try:
                    proc.wait(3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        elapsed = time.monotonic() - start
        peak = usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)
        stdout.seek(0)
        stderr.seek(0)
        assert stdout.read() == b""
        lines = stderr.read().decode().splitlines()
        assert peak < 1_000_000_000, peak
        if stop:
            assert sent and proc.returncode in (-stop[1], 128 + stop[1]), (proc.returncode, lines[-1:])
            assert not lines, lines[:2]
        else:
            assert proc.returncode == 1, (proc.returncode, lines[-2:])
        print(f"{Path(cmd[-1]).name}: {elapsed:.3f} s, {peak / 1e6:.1f} MB", flush=True)
        return lines


def expected_outputs(exe, good):
    outputs = {}
    for path in good:
        name = path.name if path.stem == "shared" and len(good) >= 2 else path.stem
        run = subprocess.run([exe, path, "--output", "-"], check=True, capture_output=True, timeout=10)
        assert not run.stderr, run.stderr
        outputs[name + ".md"] = run.stdout
    assert len(outputs) == len(good)
    return outputs


def check(exe, folder, out, good, bad, expected, *flags, readonly=False):
    lines = run([exe, folder, *flags, "--output", out])
    failed = bad + good if readonly else bad
    n = len(good) + len(bad)
    summary = f"converted {n - len(failed)} of {n} files, {len(failed)} failed"
    summary += "; left out 5 files of other types (2 PDFs, 3 images)"
    assert lines and lines[-1] == summary, (lines[-2:], summary)
    errors = [line.split(": ", 2) for line in lines[:-1]]
    assert all(len(row) == 3 and row[0] == "error" and row[2] for row in errors)
    assert sorted(row[1] for row in errors) == sorted(map(str, failed))
    assert {p.name for p in out.iterdir()} == set(expected)
    for name, data in expected.items():
        assert (out / name).read_bytes() == data, name
    print(summary, flush=True)


def check_unsupported(exe, root):
    for name, message in [
        ("scan.PDF", "reading PDF files needs models and libraries. Run: bloodling models download. To read them without models, run: bloodling models download --fast"),
        ("scan.md", "this is a PDF file. Give it the extension .pdf"),
        ("scan.JPEG", "reading images needs models and libraries. Run: bloodling models download"),
        ("other.bin", "bloodling cannot read this type of file."),
    ]:
        path = root / name
        with path.open("wb") as f:
            if name == "scan.md":
                f.write(b"%PDF-1.7")
            f.truncate(2 ** 31)
        result = subprocess.run([exe, path, "--output", root / "unused"], capture_output=True, text=True, timeout=5)
        assert result.returncode == 1 and not result.stdout, result
        assert result.stderr == f"error: {path}: {message}\n", result
        path.unlink()


def main():
    sys.dont_write_bytecode = True
    from scratch import workspace

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=ROOT / "build/bloodling")
    exe = parser.parse_args().exe.resolve()
    with workspace() as tmp:
        root = Path(tmp)
        # Without the models and PDFium, also on a computer that has them.
        os.environ["BLOODLING_MODELS"] = str(root / "no-models")
        os.environ.pop("BLOODLING_PDFIUM", None)
        check_unsupported(exe, root)
        folder = root / "input"
        good, bad = make_folder(folder, 10_000, 0.05, 901)
        expected = expected_outputs(exe, good)
        check(exe, folder, root / "parallel", good, bad, expected)
        for sig in (signal.SIGINT, signal.SIGTERM):
            out = root / sig.name
            run([exe, folder, "--output", out], (out, sig))
            files = list(out.iterdir())  # also no temporary ones
            assert 0 < len(files) < len(expected)
            for path in files:
                assert path.read_bytes() == expected[path.name], path
            print(f"{len(files)} complete outputs before interruption")
        small = root / "subset"
        good, bad = make_folder(small, 500, 0.05, 902)
        expected = expected_outputs(exe, good)
        check(exe, small, root / "serial", good, bad, expected, "--threads", "1")
        locked = root / "read-only"
        locked.mkdir(mode=0o555)
        try:
            check(exe, small, locked, good, bad, {}, readonly=True)
        finally:
            locked.chmod(0o755)
        for _ in range(2):
            check(exe, small, small / "output", good, bad, expected)


if __name__ == "__main__":
    main()
