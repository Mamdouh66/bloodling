"""Check the frozen list and download only the requested half."""
import csv
import hashlib
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
DOWNLOAD = HERE.parents[2] / ".local-pdf/data/download"
LIST = HERE / "files.tsv"
FROZEN = "8f0b15e1124ad50019b0c6fbcd5f3c62b9433de512bd4ba839f5c5576b9231b1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def listed(part):
    if sha(LIST.read_bytes()) != FROZEN:
        raise ValueError("files.tsv differs from the frozen list")
    with LIST.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if len({r["sha256"] for r in rows}) != len(rows):
        raise ValueError("duplicate input")
    if rows != sorted(rows, key=lambda r: (r["kind"], r["sha256"])):
        raise ValueError("unexpected order")
    for i, r in enumerate(rows):
        if r["set"] != ("open", "held")[i % 2] or not re.fullmatch("[0-9a-f]{64}", r["sha256"]):
            raise ValueError(f"bad row {i + 2}")
    selected = [r for r in rows if r["set"] == part]
    if len(selected) != 91 or sum(r["url"].endswith(".pdf") for r in selected) != 78:
        raise ValueError("expected 78 PDFs and 13 images")
    return selected


def source(row, fetch=False):
    # Use the URL for the filename so two similarly named sources cannot collide.
    url = row["url"]
    path = DOWNLOAD / (sha(url.encode())[:24] + Path(urlsplit(url).path).suffix.lower())
    return verified(path, url, row["sha256"], fetch)


def verified(path, url, digest, fetch):
    if fetch and not path.exists():
        time.sleep(0.6)
        data = subprocess.check_output(["curl", "-qfsSL", "--proto", "=https", "--retry", "1",
                                        "--max-filesize", "30000000", "--max-time", "90", url])
        if sha(data) != digest:
            raise ValueError(f"unexpected download for {path.name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if sha(path.read_bytes()) != digest:
        raise ValueError(f"input changed: {path.name}")
    return path


def fetch(part):
    paths = [source(r, fetch=True) for r in listed(part)]
    print(part, len(paths), "files verified")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", choices=["open", "held"], default="open")
    fetch(parser.parse_args().set)
