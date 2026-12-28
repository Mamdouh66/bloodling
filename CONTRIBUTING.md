# Contributing

Install [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25). From this folder run

```sh
blood pkg fetch
blood check
blood test
mkdir -p build
blood build docling.cli.main --release -o build/bloodling
```

To compare with Docling, run `bench/setup.sh`. It installs the pinned Python packages in
`.venv`, fetches upstream fixtures and builds the tools. Then run

```sh
.venv/bin/python tests/compat/cli.py .upstream/tests/data/docx/sources
```

See [the comparison instructions](docs/architecture.md#checks-against-upstream) for the other formats.
For a fix, include a small regression test that fails before the change.

For a mismatch, give both versions, the command, the smallest input you can share and both outputs.
Remove private data first. Check [known differences](docs/differences.md).
Report security problems [privately](SECURITY.md).
