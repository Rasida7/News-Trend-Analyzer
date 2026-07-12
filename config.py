"""
config.py
Central configuration for the News Trend Analyzer.

All tunables live here: database location, which RSS feeds to poll,
how often to refresh, and the category taxonomy used across the
dashboard (keyword extraction, filters, charts, etc.).
"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    # --- Flask ---
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    DEBUG = os.environ.get("FLASK_DEBUG", "1") == "1"
    JSON_SORT_KEYS = False

    # --- Database ---
    DATABASE_DIR = os.path.join(BASE_DIR, "database")
    DATABASE_PATH = os.path.join(DATABASE_DIR, "news.db")

    # --- Scheduler ---
    # How often (minutes) the background job re-polls RSS feeds.
    REFRESH_INTERVAL_MINUTES = int(os.environ.get("REFRESH_INTERVAL_MINUTES", 15))
    AUTO_START_SCHEDULER = os.environ.get("AUTO_START_SCHEDULER", "1") == "1"

    # --- Content limits ---
    MAX_ARTICLES_PER_FEED = 30
    ARTICLE_RETENTION_DAYS = 30          # older articles are pruned
    TRENDING_WINDOW_HOURS = 24           # window used to compute "trending"
    TRENDING_COMPARISON_HOURS = 24       # previous window compared against
    DEFAULT_PAGE_SIZE = 12

    # --- Categories & their RSS sources ---
    # Google News RSS topic feeds are used because they require no API key.
    # Swap / extend this with any RSS source (BBC, Reuters, NYT, etc.)
    RSS_FEEDS = {
        "Technology": [
            "https://news.google.com/rss/search?q=technology&hl=en-US&gl=US&ceid=US:en",
        ],
        "Business": [
            "https://news.google.com/rss/search?q=business&hl=en-US&gl=US&ceid=US:en",
        ],
        "World": [
            "https://news.google.com/rss/search?q=world&hl=en-US&gl=US&ceid=US:en",
        ],
        "Science": [
            "https://news.google.com/rss/search?q=science&hl=en-US&gl=US&ceid=US:en",
        ],
        "Health": [
            "https://news.google.com/rss/search?q=health&hl=en-US&gl=US&ceid=US:en",
        ],
        "Sports": [
            "https://news.google.com/rss/search?q=sports&hl=en-US&gl=US&ceid=US:en",
        ],
    }

    CATEGORIES = list(RSS_FEEDS.keys())

    # --- Keyword extraction ---
    STOPWORDS = {
        "the", "a", "an", "and", "or", "but", "if", "then", "so", "of", "to",
        "in", "on", "at", "for", "with", "as", "is", "was", "were", "are",
        "be", "been", "being", "by", "this", "that", "these", "those", "it",
        "its", "from", "into", "about", "after", "before", "over", "under",
        "again", "further", "than", "too", "very", "can", "will", "just",
        "should", "now", "not", "no", "nor", "s", "t", "d", "ll", "m", "re",
        "ve", "y", "he", "she", "they", "we", "you", "i", "his", "her",
        "their", "our", "your", "them", "who", "whom", "which", "what",
        "when", "where", "why", "how", "all", "any", "both", "each", "few",
        "more", "most", "other", "some", "such", "only", "own", "same",
        "up", "down", "out", "off", "here", "there", "new", "says", "say",
        "said", "amid", "could", "would", "one", "two", "may", "also",
        "has", "have", "had", "did", "do", "does", "against", "per", "via",
    }

    KEYWORD_TOP_N = 25

    # --- Sentiment thresholds (VADER compound score) ---
    SENTIMENT_POSITIVE_THRESHOLD = 0.15
    SENTIMENT_NEGATIVE_THRESHOLD = -0.15

    # --- Alerting ---
    ALERT_SPIKE_MULTIPLIER = 2.0     # keyword count vs previous window to flag a spike
    ALERT_NEGATIVE_SHARE_THRESHOLD = 0.55  # share of negative articles to flag a mood alert
