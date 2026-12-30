"""Checks that no helper process is left after bloodling was stopped, or after one of its processes died.

usage: python3 tests/compat/pdf/processes.py EXE PDF

It needs the models. The PDF file needs about ten pages, so that they are still at work when the signal comes.
"""
import contextlib
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# A process that nobody waits for is gone after this many seconds.
PATIENCE = 1


def tree(pid):
    """The command lines of a process and of everything below it."""
    rows = [line.split(None, 2) for line in subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True, check=True).stdout.splitlines()]
    mine = {pid}
    for _ in range(4):
        mine |= {int(row[0]) for row in rows if int(row[1]) in mine}
    return {int(row[0]): row[2] for row in rows if int(row[0]) in mine}


def is_alive(pid):
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


def check(exe, name, files, sent, target=None):
    """Send a signal while the models work: to the command, or to the process with `target` in its command line."""
    with tempfile.TemporaryDirectory() as out:
        p = subprocess.Popen([exe, *files, "--output", out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        seen, end = {}, time.monotonic() + 20
        while not any("--bloodling-models" in command for command in seen.values()):
            assert time.monotonic() < end and p.poll() is None, f"{name}: the models never started"
            seen = tree(p.pid)
        time.sleep(0.4)
        seen = tree(p.pid)
        assert p.poll() is None and any("--bloodling-models" in command for command in seen.values()), f"{name}: the models are done already"
        try:
            os.kill(next(pid for pid, command in seen.items() if target in command) if target else p.pid, sent)
            if not target:
                p.wait()
            time.sleep(PATIENCE)
            # The command itself goes on after a crash of its worker, with new processes.
            left = [command for pid, command in seen.items() if is_alive(pid) and pid != p.pid]
        finally:
            for pid in {**seen, **tree(p.pid)}:
                if is_alive(pid):
                    with contextlib.suppress(ProcessLookupError):
                        os.kill(pid, signal.SIGKILL)
            p.wait()
    print(f"{name}: {left or 'ok'}", flush=True)
    return len(left)


def check_orphan(exe, *args):
    """A helper whose parent was gone before it could look."""
    gone = subprocess.Popen(["true"])
    gone.wait()
    helper = subprocess.Popen([exe, *args, str(gone.pid)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    try:
        left = helper.wait(PATIENCE) != 3
    except subprocess.TimeoutExpired:
        helper.kill()
        left = True
    print(f"{args[0]} without a parent: {'still there' if left else 'ok'}", flush=True)
    return left


def main():
    exe, pdf = (Path(a).resolve() for a in sys.argv[1:3])
    with tempfile.TemporaryDirectory() as tmp:
        second = Path(tmp) / "second.pdf"
        second.write_bytes(pdf.read_bytes())
        left = sum(check(exe, f"one file, {s.name}", [pdf], s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGKILL))
        left += sum(check(exe, f"two files, {s.name}", [pdf, second], s) for s in (signal.SIGTERM, signal.SIGKILL))
        left += check(exe, "two files, the worker crashes", [pdf, second], signal.SIGSEGV, "--docling-batch-worker")
    left += check_orphan(exe, "--bloodling-pdf-reader", "", "") + check_orphan(exe, "--bloodling-models", "", "0")
    return left > 0


if __name__ == "__main__":
    sys.exit(main())
