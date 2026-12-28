"""Optional accelerator for the Python reference's repeated table probes.

HybridChunker and LineBasedTokenChunker are unmodified. Long lines can yield
thousands of overlapping substring queries. An isolated ASCII space starts a new
BERT word or a new GPT-2 pre-token. Reuse transformers' token offsets for
the interior between two spaces and tokenize both partial edges normally.
"""
from bisect import bisect_left
import json
import random
import re

from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from pydantic import PrivateAttr


BOUNDARY = re.compile(r"(?<=\S) (?=\S)")


class IndexedTokenizer(HuggingFaceTokenizer):
    _text: str = PrivateAttr(default="")
    _starts: list[int] = PrivateAttr(default_factory=list)
    _hits: int = PrivateAttr(default=0)

    @classmethod
    def from_model(cls, model):
        spec = json.loads(model.tokenizer.backend_tokenizer.to_str())
        pre = spec["pre_tokenizer"]
        bert = (spec["model"]["type"] == "WordPiece" and spec["normalizer"]["type"] == "BertNormalizer"
                and pre["type"] == "BertPreTokenizer")
        gpt = (spec["model"]["type"] == "BPE" and spec["normalizer"] is None and pre["type"] == "ByteLevel"
               and not pre["add_prefix_space"] and pre["use_regex"])
        if not (bert or gpt) or any(" " in t["content"] or t["lstrip"] or t["rstrip"] for t in spec["added_tokens"]):
            raise ValueError("Offset indexing requires BERT or GPT-2 with no spaces in added tokens")
        cached = cls(tokenizer=model.tokenizer, max_tokens=model.get_max_tokens())
        cached.verify()
        return cached

    def count_tokens(self, text):
        if len(text) < 1024:
            return super().count_tokens(text)
        if text == self._text:
            return len(self._starts)
        # Include the surrounding non-space characters in the search,
        # not in the count. GPT-2 can attach the space to the following
        # word, so both cuts must fall *before* a single space.
        a = BOUNDARY.search(text, 32, 256)
        b = BOUNDARY.search(text, len(text)-256, len(text)-32)
        if not a or not b:
            return super().count_tokens(text)
        left, right = a.start(), b.start()
        found = self._text.find(text[left-1:right+2])
        if found >= 0:
            start = found+1
            self._hits += 1
            n = bisect_left(self._starts, start+right-left) - bisect_left(self._starts, start)
            n += super().count_tokens(text[:left]) + super().count_tokens(text[right:])
            if self._hits % 2048 == 0 and n != super().count_tokens(text):
                raise AssertionError("Tokenizer offset count differs from transformers")
            return n
        encoded = self.tokenizer(text, add_special_tokens=False, return_offsets_mapping=True, truncation=False)
        starts = [at for at, _ in encoded["offset_mapping"]]
        n = super().count_tokens(text)
        if n != len(starts) or not all(x <= y for x, y in zip(starts, starts[1:])):
            raise AssertionError("Offset mapping does not match tokenization")
        self._text, self._starts = text, starts
        return n

    def verify(self):
        rng = random.Random(211)
        words = ["αβ", "猫猫", "ab\u0301", "[CLS]", "[MASK]", "\x00a", "\n", "\ufeff", "B", "###",
                 "ب", "🙂", "x"*102, "a\tb", "déjà", "한글", "a.", "l'apostrophe"]
        source = " ".join(rng.choices(words, k=1600))
        self.count_tokens(source)
        for _ in range(120):
            i = rng.randrange(len(source)-2300)
            text = "| - |\n" + source[i:i+rng.randrange(1100, 2300)] + " |\n"
            if self.count_tokens(text) != super().count_tokens(text):
                raise AssertionError("Tokenizer offset cache failed the differential check")
        if self._hits < 100:
            raise AssertionError("Insufficient Tokenizer offset cache coverage")
        self._hits = 0
