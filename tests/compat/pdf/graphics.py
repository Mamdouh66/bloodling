"""What happens on a Mac when the layout model cannot run on the graphics processor, and when several programs use it at once.

    BLOODLING_MODELS=DIR python3 tests/compat/pdf/graphics.py build/bloodling FILE.pdf

DIR needs the model that `bloodling models download` compiles. The file needs several pages. Positions in its JSON differ in the
last digits between the graphics processor and the processor, so the output shows which of them did the work.
"""
import atexit, os, pathlib, shutil, subprocess, sys, tempfile, time

source = os.path.abspath(sys.argv[2])
# macOS keeps a copy of each compiled model in a folder with the name of the program. This one is removed at the end.
scratch = tempfile.TemporaryDirectory(dir=os.environ.get("SCRATCH"))
exe = shutil.copy(sys.argv[1], os.path.join(scratch.name, "bloodling-check"))
copies = pathlib.Path.home() / "Library/Caches/bloodling-check"
atexit.register(shutil.rmtree, copies, ignore_errors=True)
models = pathlib.Path(os.environ["BLOODLING_MODELS"]).resolve()
compiled = "layout-heron/coreml-1.28.3"


def start(folder, *flags, before=()):
    command = [*before, exe, source, "--to", "json", "--output", "-", "--image-export-mode", "placeholder", *flags]
    return subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "BLOODLING_MODELS": str(folder)})


def finish(process, *notes):
    """The output. One of these notes has to be on standard error, or nothing."""
    out, err = process.communicate(timeout=120)
    lines = err.decode().splitlines()
    assert process.returncode == 0 and any((not lines if note == "" else len(lines) == 1 and note in lines[0]) for note in notes or [""]), (process.returncode, err)
    return out


MISSING, FAILED = "would be faster on the graphics processor", "the graphics processor failed"


def copy(to):
    subprocess.run(["cp", "-Rc", models, to], check=True)
    return to / compiled


def children(pid):
    rows = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True, errors="replace").stdout.splitlines()
    rows = [line.split(None, 2) for line in rows]
    return [(int(p), command) for p, parent, command in rows if int(parent) == pid]


def damage(path, at):
    data = bytearray(path.read_bytes())
    data[at] ^= 1
    path.write_bytes(data)


graphics, processor = finish(start(models)), finish(start(models, "--device", "cpu"))
assert graphics != processor, "both give the same bytes, so this check would see nothing"


def expect(want, got, what):
    assert got == want, f"{what}: not the output of {'the graphics processor' if want is graphics else 'the processor'}"
    print("ok:", what)


with scratch as t:
    t = pathlib.Path(t)
    part = "heron/0_dynamic_mlprogram/model/compiled_model.mlmodelc"
    cases = {
        "no compiled model": lambda c: shutil.rmtree(c),
        "no list of sums": lambda c: (c / "sums").unlink(),
        "one wrong bit in the weights": lambda c: damage(c / part / "weights/weight.bin", 1_000_000),
        "one wrong bit in the program": lambda c: damage(c / part / "model.mil", 5_000),
        "a missing file": lambda c: (c / part / "coremldata.bin").unlink(),
        # The sums are right, but Core ML cannot use the file.
        "a damaged file with the right sum": lambda c: (
            (c / part / "model.mil").write_bytes(b"nonsense"),
            (c / "sums").write_text("".join(f"{subprocess.run(['shasum', '-a', '256', c / n], capture_output=True, text=True).stdout.split()[0]}  {n}\n" for n in (l.split("  ")[1] for l in (c / "sums").read_text().splitlines()))),
        ),
    }
    for n, (what, change) in enumerate(cases.items()):
        change(copy(t / str(n)))
        note = MISSING if n < 2 else FAILED
        expect(processor, finish(start(t / str(n)), note), f"{what}, {note!r}")
        assert finish(start(t / str(n), "-q")) == finish(start(t / str(n), "--device", "cpu")) == processor
        finish(start(t / str(n), "--page-range", "2"))
        shutil.rmtree(t / str(n))
    profile = "(version 1)(allow default)(deny iokit-open)(deny mach-lookup (global-name \"com.apple.MTLCompilerService\"))"
    # The text recognition of macOS does not work there either.
    without = [finish(start(models, "--no-ocr", *flags, before=before), *notes) for flags, before, notes in (((), (), ()), (("--device", "cpu"), (), ()), ((), ("sandbox-exec", "-p", profile), (FAILED,)))]
    assert without[0] != without[1] == without[2], "no graphics processor"
    print("ok: no graphics processor")
    # Kill the process that uses it.
    p = start(models)
    end = time.time() + 20
    while not (found := [pid for pid, command in children(p.pid) if "--bloodling-models" in command and command.split()[-2] == "4"]) and time.time() < end:
        time.sleep(0.005)
    os.kill(found[0], 9)
    expect(processor, finish(p, FAILED), "a graphics process that is killed at the start")
    # A folder that nobody can write to.
    closed = copy(t / "closed")
    subprocess.run(["chmod", "-R", "a-w", t / "closed"], check=True)
    expect(graphics, finish(start(t / "closed")), "a folder without write permission")
    subprocess.run(["chmod", "-R", "u+w", t / "closed"], check=True)
    for p in [start(models) for _ in range(4)]:
        expect(graphics, finish(p), "one of four programs at once")
    # A download that repairs the folder while a program uses it.
    (closed / "sums").unlink()
    downloads = [subprocess.Popen([exe, "models", "download", "--output-dir", t / "closed"], stderr=subprocess.PIPE, text=True) for _ in range(2)]
    while any(d.poll() is None for d in downloads):
        out = finish(start(t / "closed"), "", MISSING, FAILED)
        assert out in (graphics, processor)
    for d in downloads: assert d.returncode == 0, d.stderr.read()
    expect(graphics, finish(start(t / "closed")), "after two downloads at once, with programs that ran meanwhile")
    finish(start(models))
    size = sum(f.stat().st_size for f in copies.rglob("*") if f.is_file()) / 1e6
    assert size > 200, f"{size:.0f} MB: two folders of models should have two copies"
    subprocess.run([exe, "models", "download", "--output-dir", t / "closed"], stderr=subprocess.DEVNULL, check=True)
    size = sum(f.stat().st_size for f in copies.rglob("*") if f.is_file()) / 1e6
    assert 100 < size < 200, f"{size:.0f} MB after a download"
    print("ok: one copy after a download")
