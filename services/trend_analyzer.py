"""
services/trend_analyzer.py
Turns raw articles/keywords into the numbers the dashboard shows:
trending topics (with velocity vs. the previous window), sentiment
timelines, category/source breakdowns, and real-time alerts for
sudden spikes or sentiment swings.
"""

import logging
from datetime import datetime

from config import Config
from models import database as db

logger = logging.getLogger(__name__)


class TrendAnalyzer:

    def __init__(self):
        self.window_hours = Config.TRENDING_WINDOW_HOURS
        self.compare_hours = Config.TRENDING_COMPARISON_HOURS

    # -----------------------------------------------------------------
    # Trending topics
    # -----------------------------------------------------------------

    def get_trending_topics(self, limit=10):
        """
        Rank keywords by current-window count, attaching a % change
        vs. the prior window of equal length so the UI can show
        up/down trend arrows and mini sparklines.
        """
        current = db.get_keyword_counts_since(self.window_hours)
        previous = db.get_keyword_counts_between(
            self.window_hours + self.compare_hours, self.window_hours
        )
        previous_map = {row["keyword"]: row["count"] for row in previous}

        results = []
        for row in current[: limit * 3]:  # look at a few extra before trimming
            keyword = row["keyword"]
            count = row["count"]
            prev_count = previous_map.get(keyword, 0)

            if prev_count == 0:
                change_pct = 100.0 if count > 0 else 0.0
                direction = "up"
            else:
                change_pct = round(((count - prev_count) / prev_count) * 100, 1)
                direction = "up" if change_pct >= 0 else "down"

            history = db.get_keyword_history(keyword, days=2)
            sparkline = [h["count"] for h in history] or [prev_count, count]

            results.append({
                "keyword": keyword,
                "count": count,
                "previous_count": prev_count,
                "change_pct": change_pct,
                "direction": direction,
                "sparkline": sparkline,
            })

        results.sort(key=lambda r: r["count"], reverse=True)
        return results[:limit]

    def snapshot_trends(self, top_n=50):
        """Persist a point-in-time snapshot of top keyword counts for history/sparklines."""
        current = db.get_keyword_counts_since(self.window_hours)
        for row in current[:top_n]:
            db.save_trend_snapshot(row["keyword"], row["count"])

    # -----------------------------------------------------------------
    # Sentiment / category / source breakdowns
    # -----------------------------------------------------------------

    def get_sentiment_timeline(self, days=7):
        rows = db.get_sentiment_timeline(days=days)
        return [
            {
                "day": r["day"],
                "avg_score": round(r["avg_score"], 3) if r["avg_score"] is not None else 0,
                "count": r["count"],
            }
            for r in rows
        ]

    def get_sentiment_breakdown(self, hours=None):
        rows = db.get_sentiment_counts(hours=hours)
        breakdown = {"positive": 0, "neutral": 0, "negative": 0}
        for r in rows:
            label = r["sentiment_label"] or "neutral"
            breakdown[label] = r["count"]
        return breakdown

    def get_category_distribution(self):
        rows = db.get_category_distribution()
        return [{"category": r["category"] or "Uncategorized", "count": r["count"]} for r in rows]

    def get_top_sources(self, limit=6):
        rows = db.get_top_sources(limit=limit)
        total = sum(r["count"] for r in rows) or 1
        return [
            {
                "source": r["source"],
                "count": r["count"],
                "percentage": round((r["count"] / total) * 100, 1),
            }
            for r in rows
        ]

    # -----------------------------------------------------------------
    # Alerts
    # -----------------------------------------------------------------

    def generate_alerts(self):
        """
        Look for two kinds of noteworthy events and persist them as
        alerts: (1) a keyword whose frequency spiked well beyond its
        prior window, (2) a broad negative-sentiment swing across
        recent articles. Called after each fetch cycle.
        """
        new_alerts = []

        current = db.get_keyword_counts_since(self.window_hours)
        previous = db.get_keyword_counts_between(
            self.window_hours + self.compare_hours, self.window_hours
        )
        previous_map = {row["keyword"]: row["count"] for row in previous}

        for row in current[:20]:
            keyword = row["keyword"]
            count = row["count"]
            prev_count = previous_map.get(keyword, 0)
            if count < 3:
                continue
            if prev_count == 0 or (count / max(prev_count, 1)) >= Config.ALERT_SPIKE_MULTIPLIER:
                title = f"'{keyword}' is trending"
                message = (
                    f"Mentions of '{keyword}' jumped to {count} in the last "
                    f"{self.window_hours}h, up from {prev_count} the window before."
                )
                new_alerts.append(("spike", title, message, "warning"))

        breakdown = self.get_sentiment_breakdown(hours=self.window_hours)
        total = sum(breakdown.values()) or 1
        negative_share = breakdown["negative"] / total
        if negative_share >= Config.ALERT_NEGATIVE_SHARE_THRESHOLD and total >= 5:
            title = "Negative sentiment spike"
            message = (
                f"{round(negative_share * 100)}% of articles in the last "
                f"{self.window_hours}h skew negative ({breakdown['negative']} of {total})."
            )
            new_alerts.append(("sentiment", title, message, "danger"))

        for alert_type, title, message, severity in new_alerts:
            db.insert_alert(alert_type, title, message, severity)

        db.clear_old_alerts(days=3)
        logger.info("Generated %d new alerts", len(new_alerts))
        return new_alerts

    def get_recent_alerts(self, limit=10):
        return db.get_recent_alerts(limit=limit)


# Module-level singleton
_analyzer_instance = None


def get_trend_analyzer():
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = TrendAnalyzer()
    return _analyzer_instance
