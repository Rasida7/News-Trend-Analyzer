"""
services/keyword_extractor.py
Lightweight, dependency-free keyword extraction.

Rather than pulling in a heavy NLP stack, this uses a simple and
transparent approach that works well on short news text:
  1. Tokenize and normalize.
  2. Drop stopwords, short tokens, and pure numbers.
  3. Score remaining tokens by frequency, with a small boost for
     capitalized tokens (a cheap proxy for proper nouns / named entities)
     found in the ORIGINAL text.
  4. Also collect adjacent-word bigrams so multi-word topics
     ("interest rates", "climate change") surface too.
"""

import re
from collections import Counter

from config import Config

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]{1,}")


class KeywordExtractor:

    def __init__(self, stopwords=None, top_n=None):
        self.stopwords = stopwords or Config.STOPWORDS
        self.top_n = top_n or Config.KEYWORD_TOP_N

    def _tokenize(self, text):
        return _WORD_RE.findall(text or "")

    def _is_capitalized(self, token):
        return token[0].isupper() and not token.isupper()

    def extract(self, text, top_n=None):
        """
        Return a list of (keyword, weight) tuples, highest weight first.
        Keyword casing is normalized to lowercase except recognized
        proper-noun-like tokens, which keep their original casing.
        """
        top_n = top_n or self.top_n
        raw_tokens = self._tokenize(text)

        cleaned = []
        proper_noun_hits = Counter()

        for tok in raw_tokens:
            lower = tok.lower()
            if lower in self.stopwords:
                continue
            if len(lower) < 3:
                continue
            if self._is_capitalized(tok):
                proper_noun_hits[lower] += 1
            cleaned.append(lower)

        if not cleaned:
            return []

        unigram_counts = Counter(cleaned)

        # Bigrams from the cleaned, stopword-stripped stream (adjacent
        # in the ORIGINAL token order, not the filtered one, so we
        # rebuild pairs from raw tokens to preserve real adjacency).
        bigram_counts = Counter()
        prev = None
        for tok in raw_tokens:
            lower = tok.lower()
            if lower in self.stopwords or len(lower) < 3:
                prev = None
                continue
            if prev:
                bigram_counts[f"{prev} {lower}"] += 1
            prev = lower

        scored = {}
        for kw, count in unigram_counts.items():
            weight = float(count)
            if kw in proper_noun_hits:
                weight += 0.75 * proper_noun_hits[kw]
            scored[kw] = weight

        for bigram, count in bigram_counts.items():
            if count >= 2:  # only keep recurring phrases, avoids noise
                scored[bigram] = scored.get(bigram, 0) + float(count) * 1.25

        ranked = sorted(scored.items(), key=lambda kv: kv[1], reverse=True)
        return ranked[:top_n]


# Module-level singleton
_extractor_instance = None


def get_extractor():
    global _extractor_instance
    if _extractor_instance is None:
        _extractor_instance = KeywordExtractor()
    return _extractor_instance
