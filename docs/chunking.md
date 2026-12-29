# Document chunks

Use hierarchical chunks to keep the source structure, or hybrid chunks to fit
a model's token budget. Both write one JSON record per line to a file ending
in `.chunks.jsonl`. The `text` field includes the headings above the chunk.
`raw_text` omits them. The source references in `doc_items` can repeat when
one item spans several segments.

```sh
build/bloodling --to chunks article.md
build/bloodling --to chunks --chunks-tokenizer ./model/tokenizer.json article.md
build/bloodling --to chunks --chunks-type hybrid --chunks-tokenizer ./model \
  --chunks-max-tokens 128 --output - article.md
```

With no tokenizer, the CLI defaults to hierarchical chunks. Supplying a
tokenizer selects hybrid chunks unless you explicitly pass
`--chunks-type hierarchical`. The program reads local files only. It never
downloads a tokenizer, model weights, or Python packages.

The token budget applies to each record. The separate `--max-output` option
limits the complete JSON Lines export in MiB, including repeated headings
and other metadata. Its default is 1024 MiB.

## Local models

Use a BERT WordPiece `tokenizer.json` with BertNormalizer, BertPreTokenizer
and a `##` continuation prefix. A BERT `vocab.txt` works too. For a
directory the CLI prefers the JSON model. The MiniLM model used by Docling
is `sentence-transformers/all-MiniLM-L6-v2`. Its tokenizer files are
sufficient. They are not distributed here.

Byte-level GPT-2 BPE models are also supported as JSON, among them GPT-2's
own `tokenizer.json`. Use a complete
256-byte alphabet, no normalizer and a ByteLevel pre-tokenizer with the GPT-2
regex and no automatic prefix space. Both string and pair-array merge lists
are accepted. Dropout, byte fallback, custom prefixes and suffixes, and
ignore-merges mode are unsupported. BPE chunk input is limited to 16 MiB of
serialized text. For either model, added tokens must be literal special
tokens with no whitespace or stripping behavior.

Hybrid `num_tokens` counts the complete `text` field without adding model
tokens. A literal special token in the input counts once. Hierarchical
records have a null count. An explicit budget includes the headings. When
a heading would consume the whole budget, the oversized chunk drops its
headings before it splits.

If you omit the budget, the CLI checks `max_seq_length` in the sibling
`sentence_bert_config.json`, then `model_max_length` in
`tokenizer_config.json`. It reserves the positions used by the model's
single-sequence template. MiniLM's default is 254 content tokens for a
256-token sequence. If neither file specifies a usable limit, pass
`--chunks-max-tokens N`.

## Implementation

The in-memory API is `docling.chunk.tokenizer` followed by
`docling.chunk.hybrid`. Use `docling.chunk.hybrid_within` to supply an explicit
output limit in bytes. Share one tokenizer across documents. WordPiece
looks up initial and continuation pieces in two tries. A failed continuation
makes the whole word unknown. The counter normalizes one Unicode scalar at a
time and stops storing a word once it exceeds the model's limit. The
document windows count each item once because BERT always splits at the
newline between items.

The BPE counter uses pair ranks and a fixed buffer for short words. For
long runs, it uses a priority queue and updates only the neighbors of each
merged pair. Newlines can contribute tokens, so the chunker checks whitespace
boundaries as it joins paragraphs.

Long paragraphs use the separator order and adaptive search of semchunk
3.2.5. Tables follow docling-core 2.110.0's default triplet serialization.
When a line overflows, the chunker splits the table by column, then by line
and word. Very small budgets may leave no room for a single Unicode scalar
after it is normalized. In that case the command returns an error.

## Local checks

Use the same Python environment as Docling for the comparison commands.
The scripts run offline with a temporary Hugging Face cache under
`.local-out/`. The comparison reads CLI output through a pipe, one document
at a time. Use `--diff-dir .local-out/diffs` to retain up to 16 MB of
differences.

```sh
blood build -o build/bloodling
blood build docling.tools.token_probe.main -o build/token_probe
blood build docling.tools.chunk_fuzz.main -o build/chunk_fuzz
.venv/bin/python tests/compat/tokenizer.py .local-tokenizer --random 100000
.venv/bin/python tests/compat/chunks.py --index-tokenizer --hybrid .local-tokenizer --limits 32,64,256,512 .upstream/tests/data/*/sources
python3 tests/compat/fuzz_chunks.py .local-tokenizer/tokenizer.json
python3 tests/compat/chunk_scale.py .local-tokenizer
.venv/bin/python tests/compat/bpe_fixture.py .local-out/bpe
.venv/bin/python tests/compat/tokenizer.py .local-out/bpe
```

For long tables the optional `--index-tokenizer` comparison mode counts the
interior of repeated substrings using Transformers' own token offsets.
Only ASCII spaces are used as boundaries. It verifies counts on random
substrings at startup and samples them again during the comparison. Omit
the flag for direct upstream tokenization. Use `--timeout 0` to disable the
time limit on individual upstream operations.
