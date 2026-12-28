#!/bin/sh
# Rebuilds every number in bench/results.json from a clean checkout. Takes about 20 minutes, and longer the first
# time, when it downloads about 1.5 GB. Docling needs 9 GB of memory in one step. Close other programs first.
# To measure some parts only: bench/run.sh batch cold (the report needs all parts from one build)
set -eu
cd "$(dirname "$0")/.."
sh bench/setup.sh
.venv/bin/python bench/run.py "$@"
