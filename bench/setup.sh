#!/bin/sh
# Gets what bench/run.sh needs: Docling in .venv, upstream's test files in .upstream, the release
# binaries in build/, the large files in .local-bench, and the list of files that both sides convert
# to the same output. Steps that are done already are skipped, except the builds and the list.
# Needs blood 0.0.25, git, and Python 3.12 (or uv). About 1 GB of disk.
set -eu
cd "$(dirname "$0")/.."
UPSTREAM_COMMIT=168a5cba42d953604ff1c2fd7c6fe6e848e0efcb

if [ ! -x .venv/bin/python ]; then
    if command -v uv >/dev/null; then
        uv venv --python 3.12 .venv
        uv pip install --python .venv/bin/python -r bench/requirements.txt
    else
        "${PYTHON:-python3.12}" -m venv .venv
        .venv/bin/python -m pip install -r bench/requirements.txt
    fi
fi

if [ ! -d .upstream/tests/data ]; then
    git clone --quiet --filter=blob:none --no-checkout https://github.com/docling-project/docling.git .upstream
    git -C .upstream sparse-checkout set tests/data
    git -C .upstream checkout --quiet "$UPSTREAM_COMMIT"
fi

mkdir -p build .local-bench
blood pkg fetch
.venv/bin/python bench/build.py

[ -f .local-bench/long.md ] || .venv/bin/python bench/generate.py .local-bench

# Real documents from other projects, and what Docling makes of them (a few minutes, once).
if [ ! -d .local-bench/folder ]; then
    for set in "" --rest; do
        .venv/bin/python tests/compat/real/run.py fetch $set
        .venv/bin/python tests/compat/real/run.py docling $set
    done
    .venv/bin/python tests/compat/real/run.py folder
fi

# Only files that both sides convert to the same outputs are timed. The large files go one by one, each in a process of
# its own, because Docling needs some gigabytes for the JSON of a large table.
data=.upstream/tests/data
.venv/bin/python tests/compat/cli.py --save .local-bench/matching.json \
    $data/docx/sources $data/pptx/sources $data/xlsx/sources $data/html/sources $data/md/sources $data/csv/sources \
    $data/asciidoc/sources $data/webvtt/sources $data/epub/sources $data/jats/sources $data/uspto/sources \
    $data/odf/sources $data/latex/sources > .local-bench/compare.log
tail -n 1 .local-bench/compare.log
for f in long.docx long.pptx big.xlsx large.html long.md big.csv; do
    .venv/bin/python tests/compat/cli.py --save ".local-bench/matching-$f.json" ".local-bench/$f" > .local-bench/compare.log
    echo "$f: $(tail -n 1 .local-bench/compare.log)"
done
