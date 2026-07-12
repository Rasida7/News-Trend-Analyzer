"""
app.py
Flask entry point for the News Trend Analyzer.

Renders the dashboard shell (templates/index.html) and exposes a
small JSON API that the frontend (static/script.js) polls to fill
in stats, charts, trending topics, news cards, sources, keywords,
and alerts. A background APScheduler job periodically refreshes the
data by polling the configured RSS feeds.
"""

import logging
from datetime import datetime

from flask import Flask, render_template, jsonify, request
from apscheduler.schedulers.background import BackgroundScheduler

from config import Config
from models import database as db
from services.news_fetcher import get_fetcher
from services.trend_analyzer import get_trend_analyzer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config.from_object(Config)

scheduler = BackgroundScheduler()


def run_refresh_cycle():
    """Fetch new articles, snapshot trends, and generate alerts. Used by the scheduler and the manual refresh endpoint."""
    fetcher = get_fetcher()
    analyzer = get_trend_analyzer()
    added = fetcher.fetch_all()
    analyzer.snapshot_trends()
    analyzer.generate_alerts()
    return added


@app.before_request
def _ensure_db():
    # Cheap idempotent check; init_db() only creates tables if missing.
    db.init_db()


# ---------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html", categories=Config.CATEGORIES)


# ---------------------------------------------------------------------
# API: overview stats (the four hero stat cards)
# ---------------------------------------------------------------------

@app.route("/api/stats")
def api_stats():
    analyzer = get_trend_analyzer()

    total_articles = db.count_articles()
    breakdown = analyzer.get_sentiment_breakdown()
    sources = db.get_top_sources(limit=1000)
    trending = analyzer.get_trending_topics(limit=1000)

    total_sentiment_sample = sum(breakdown.values()) or 1
    positive_pct = round((breakdown["positive"] / total_sentiment_sample) * 100, 1)

    timeline = analyzer.get_sentiment_timeline(days=2)
    trend_direction = "up"
    trend_change = 0.0
    if len(timeline) >= 2:
        prev, curr = timeline[-2]["avg_score"], timeline[-1]["avg_score"]
        trend_change = round((curr - prev) * 100, 1)
        trend_direction = "up" if trend_change >= 0 else "down"

    return jsonify({
        "total_articles": total_articles,
        "total_sources": len(sources),
        "trending_topics_count": len(trending),
        "positive_sentiment_pct": positive_pct,
        "sentiment_trend_change": trend_change,
        "sentiment_trend_direction": trend_direction,
        "generated_at": datetime.utcnow().isoformat(),
    })


# ---------------------------------------------------------------------
# API: news feed (paginated, filterable)
# ---------------------------------------------------------------------

@app.route("/api/news")
def api_news():
    page = int(request.args.get("page", 1))
    page_size = int(request.args.get("page_size", Config.DEFAULT_PAGE_SIZE))
    category = request.args.get("category", "All")
    search = request.args.get("search", "").strip()

    offset = (page - 1) * page_size
    articles = db.get_latest_articles(limit=page_size, offset=offset, category=category, search=search)
    total = db.count_articles(category=category, search=search)

    return jsonify({
        "articles": articles,
        "page": page,
        "page_size": page_size,
        "total": total,
        "has_more": offset + page_size < total,
    })


# ---------------------------------------------------------------------
# API: trending topics
# ---------------------------------------------------------------------

@app.route("/api/trending")
def api_trending():
    limit = int(request.args.get("limit", 8))
    analyzer = get_trend_analyzer()
    return jsonify({"trending": analyzer.get_trending_topics(limit=limit)})


# ---------------------------------------------------------------------
# API: keyword cloud
# ---------------------------------------------------------------------

@app.route("/api/keywords")
def api_keywords():
    limit = int(request.args.get("limit", 30))
    hours = int(request.args.get("hours", Config.TRENDING_WINDOW_HOURS * 3))
    rows = db.get_keyword_counts_since(hours)[:limit]
    return jsonify({
        "keywords": [{"keyword": r["keyword"], "count": r["count"]} for r in rows]
    })


# ---------------------------------------------------------------------
# API: charts
# ---------------------------------------------------------------------

@app.route("/api/chart/sentiment-timeline")
def api_chart_sentiment_timeline():
    days = int(request.args.get("days", 7))
    analyzer = get_trend_analyzer()
    return jsonify({"timeline": analyzer.get_sentiment_timeline(days=days)})


@app.route("/api/chart/category-distribution")
def api_chart_category_distribution():
    analyzer = get_trend_analyzer()
    return jsonify({"distribution": analyzer.get_category_distribution()})


# ---------------------------------------------------------------------
# API: top sources
# ---------------------------------------------------------------------

@app.route("/api/sources")
def api_sources():
    limit = int(request.args.get("limit", 6))
    analyzer = get_trend_analyzer()
    return jsonify({"sources": analyzer.get_top_sources(limit=limit)})


# ---------------------------------------------------------------------
# API: alerts
# ---------------------------------------------------------------------

@app.route("/api/alerts")
def api_alerts():
    limit = int(request.args.get("limit", 10))
    analyzer = get_trend_analyzer()
    return jsonify({"alerts": analyzer.get_recent_alerts(limit=limit)})


# ---------------------------------------------------------------------
# API: manual refresh trigger
# ---------------------------------------------------------------------

@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    added = run_refresh_cycle()
    return jsonify({"status": "ok", "articles_added": added})


# ---------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------

def create_app():
    db.init_db()
    if Config.AUTO_START_SCHEDULER and not scheduler.running:
        scheduler.add_job(
            run_refresh_cycle,
            "interval",
            minutes=Config.REFRESH_INTERVAL_MINUTES,
            id="refresh_cycle",
            next_run_time=datetime.now(),
            replace_existing=True,
        )
        scheduler.start()
        logger.info("Scheduler started: refreshing every %s minutes", Config.REFRESH_INTERVAL_MINUTES)
    return app


if __name__ == "__main__":
    create_app()
    try:
        app.run(debug=Config.DEBUG, host="0.0.0.0", port=5000, use_reloader=False)
    finally:
        if scheduler.running:
            scheduler.shutdown()
