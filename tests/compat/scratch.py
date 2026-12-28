"""Where the scripts here put temporary files: under .local-out/, and gone when the script ends or is stopped."""
import os
import signal
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


OUT = Path(__file__).resolve().parents[2] / ".local-out"


def scratch():
    """The folder for temporary files. From now on SIGTERM ends the script the normal way, so `with` blocks clean up."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    OUT.mkdir(exist_ok=True)
    return OUT


def local_output(path):
    path = path.resolve()
    if OUT not in path.parents:
        raise ValueError(f"Use an output path inside {OUT}")
    return path


@contextmanager
def limited_exports():
    # The ground-truth tool emits five files per input. Restrict each one
    # before invoking it on a malformed document.
    import resource
    limit = resource.getrlimit(resource.RLIMIT_FSIZE)
    size = 32_000_000
    if limit[0] != resource.RLIM_INFINITY:
        size = min(size, limit[0])
    try:
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, limit[1]))
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limit)


@contextmanager
def workspace():
    """Redirect even third-party temporary files to this test run."""
    previous = signal.getsignal(signal.SIGTERM)
    old_tmp, old_env = tempfile.tempdir, os.environ.get("TMPDIR")
    try:
        with tempfile.TemporaryDirectory(dir=scratch()) as tmp:
            # Third-party readers also create temporary files, including EPUB
            # extraction directories that may survive a failed conversion.
            tempfile.tempdir = os.environ["TMPDIR"] = tmp
            yield tmp
    finally:
        signal.signal(signal.SIGTERM, previous)
        tempfile.tempdir = old_tmp
        if old_env is None:
            os.environ.pop("TMPDIR", None)
        else:
            os.environ["TMPDIR"] = old_env
