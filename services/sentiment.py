"""
services/sentiment.py
Sentiment scoring for article text.

Uses VADER (Valence Aware Dictionary and sEntiment Reasoner), a
lexicon-based analyzer tuned for short, informal text like headlines
and social posts - a good fit for news titles/descriptions. VADER
ships its lexicon inside the package, so no network download is
needed at runtime.
"""

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from config import Config


class SentimentAnalyzer:
    """Thin wrapper around VADER that returns a (score, label) pair."""

    def __init__(self):
        self._analyzer = SentimentIntensityAnalyzer()

    def analyze(self, text):
        """
        Return (compound_score, label) for the given text.
        compound_score is in [-1, 1]. label is 'positive' | 'neutral' | 'negative'.
        """
        if not text:
            return 0.0, "neutral"

        scores = self._analyzer.polarity_scores(text)
        compound = scores["compound"]

        if compound >= Config.SENTIMENT_POSITIVE_THRESHOLD:
            label = "positive"
        elif compound <= Config.SENTIMENT_NEGATIVE_THRESHOLD:
            label = "negative"
        else:
            label = "neutral"

        return round(compound, 4), label

    def analyze_article(self, title, description):
        """Combine title + description for a more representative score."""
        combined = " ".join(filter(None, [title, description]))
        return self.analyze(combined)


# Module-level singleton so the (small) analyzer isn't rebuilt per call.
_analyzer_instance = None


def get_analyzer():
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = SentimentAnalyzer()
    return _analyzer_instance
