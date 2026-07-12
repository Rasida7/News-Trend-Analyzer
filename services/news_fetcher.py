"""
services/news_fetcher.py
Pulls articles from the configured RSS feeds, scores sentiment,
extracts keywords, and stores everything in SQLite.

Uses Google News RSS topic feeds by default (see config.py) because
they need no API key. Swap in any RSS source - the parsing logic
below only assumes standard RSS/Atom fields (title, link, summary,
published, source).
"""

import re
import logging
from datetime import datetime

import feedparser
from dateutil import parser as date_parser

from config import Config
from models import database as db
from services.sentiment import get_analyzer
from services.keyword_extractor import get_extractor

logger = logging.getLogger(__name__)

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text):
    return _TAG_RE.sub("", text or "").strip()


def _parse_published(entry):
    for field in ("published", "updated", "created"):
        value = getattr(entry, field, None)
        if value:
            try:
                return date_parser.parse(value).isoformat()
            except (ValueError, TypeError):
                continue
    return datetime.utcnow().isoformat()


def _extract_image(entry):
    # Try common RSS image locations before giving up.
    if hasattr(entry, "media_content") and entry.media_content:
        url = entry.media_content[0].get("url")
        if url:
            return url
    if hasattr(entry, "media_thumbnail") and entry.media_thumbnail:
        url = entry.media_thumbnail[0].get("url")
        if url:
            return url
    if hasattr(entry, "links"):
        for link in entry.links:
            if link.get("type", "").startswith("image"):
                return link.get("href")
    return None


def _extract_source(entry, fallback):
    source = getattr(entry, "source", None)
    if source and getattr(source, "title", None):
        return source.title
    return fallback


class NewsFetcher:

    def __init__(self):
        self.sentiment = get_analyzer()
        self.keywords = get_extractor()

    def fetch_feed(self, feed_url, category):
        """Fetch a single RSS feed and store any new articles. Returns count added."""
        added = 0
        try:
            parsed = feedparser.parse(feed_url)
        except Exception as exc:
            logger.warning("Failed to fetch feed %s: %s", feed_url, exc)
            return 0

        if getattr(parsed, "bozo", False) and not parsed.entries:
            logger.warning("Feed %s returned no usable entries", feed_url)
            return 0

        for entry in parsed.entries[: Config.MAX_ARTICLES_PER_FEED]:
            url = getattr(entry, "link", None)
            title = _strip_html(getattr(entry, "title", ""))
            if not url or not title:
                continue
            if db.article_exists(url):
                continue

            description = _strip_html(getattr(entry, "summary", ""))
            image_url = _extract_image(entry)
            source = _extract_source(entry, fallback=parsed.feed.get("title", "Unknown"))
            published_at = _parse_published(entry)

            score, label = self.sentiment.analyze_article(title, description)

            article_id = db.insert_article(
                title=title,
                description=description,
                url=url,
                image_url=image_url,
                source=source,
                category=category,
                published_at=published_at,
                sentiment_score=score,
                sentiment_label=label,
            )

            if article_id:
                combined_text = f"{title} {description}"
                keywords = self.keywords.extract(combined_text)
                if keywords:
                    db.insert_keywords(article_id, keywords)
                added += 1

        return added

    def fetch_all(self):
        """Fetch every configured feed. Returns total number of new articles."""
        total_added = 0
        for category, feed_urls in Config.RSS_FEEDS.items():
            for feed_url in feed_urls:
                total_added += self.fetch_feed(feed_url, category)

        db.prune_old_articles(Config.ARTICLE_RETENTION_DAYS)
        logger.info("News fetch complete: %d new articles", total_added)
        return total_added


# Module-level singleton
_fetcher_instance = None


def get_fetcher():
    global _fetcher_instance
    if _fetcher_instance is None:
        _fetcher_instance = NewsFetcher()
    return _fetcher_instance
