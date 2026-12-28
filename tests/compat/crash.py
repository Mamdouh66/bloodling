"""Run with heavy -- python3 tests/compat/crash.py. Only the temporary build has the trap."""
import shutil
import subprocess
from pathlib import Path

from scratch import workspace

ROOT = Path(__file__).resolve().parents[2]


def main():
    with workspace() as tmp:
        root = Path(tmp)
        shutil.copytree(ROOT / "src", root / "src")
        for name in ("package.blood", "package.lock"):
            shutil.copyfile(ROOT / name, root / name)
        converter = root / "src/cli/convert.blood"
        source = converter.read_text()
        hook = "    let o = Outcome"
        assert source.count(hook) == 1
        converter.write_text(source.replace(hook, '''    if job.path.ends_with("trap.md") {
        let empty: Vec<u64> = []
        return Outcome { error: "${empty[job.size]}", printed: [] }
    }
''' + hook))
        exe = root / "test-cli"
        subprocess.run(["blood", "build", "docling.cli.main", "-o", exe], cwd=root, check=True, timeout=240)
        folder = root / "in"
        folder.mkdir()
        for i in range(40):
            (folder / f"{i:02}.md").write_text(f"page {i:02}\n")
        (folder / "12trap.md").write_text("crash now")
        (folder / "30trap.md").write_text("crash now")
        (folder / "12trap.html").write_text("<p>same stem</p>")
        direct = subprocess.run([exe, folder / "12trap.md", "--output", "-"], capture_output=True, timeout=10)
        assert direct.returncode == 101, direct
        for threads in (1, 4):
            for out in (root / f"out-{threads}", "-"):
                run = subprocess.run([exe, folder, "--threads", str(threads), "--output", out],
                                     capture_output=True, text=True, timeout=20)
                assert run.returncode == 1, run
                lines = run.stderr.splitlines()
                for name in ("12trap.md", "30trap.md"):
                    lines.remove(f"error: {folder / name}: the converter crashed on this file, please report it")
                expected = [f"page {i:02}" for i in range(40)]
                if out == "-":
                    assert not lines and run.stdout == "\n".join(expected[:13] + ["same stem"] + expected[13:] + [""]), run
                else:
                    assert lines == ["converted 41 of 43 files, 2 failed"] and not run.stdout, run
                    assert len(list(out.iterdir())) == 41
                    assert (out / "12trap.html.md").read_text().strip() == "same stem"
                    for i, text in enumerate(expected):
                        assert (out / f"{i:02}.md").read_text().strip() == text
        print("Recovered from two traps with one and four threads, to files and stdout.")


if __name__ == "__main__":
    main()
