"""
models/database.py
SQLite data layer for the News Trend Analyzer.

Everything that touches the database goes through this module -
schema creation, connections, and simple CRUD/query helpers used
by the services layer and the Flask routes. Keeping raw SQL in one
place makes the schema easy to evolve without hunting through the
whole codebase.
"""

import logging
import sqlite3
import os
from contextlib import contextmanager
from datetime import datetime, timedelta

from config import Config

logger = logging.getLogger(__name__)


def _dict_factory(cursor, row):
    fields = [col[0] for col in cursor.description]
    return dict(zip(fields, row))


@contextmanager
def get_connection():
    """Yield a SQLite connection with dict-style rows, closed automatically."""
    os.makedirs(Config.DATABASE_DIR, exist_ok=True)
    conn = sqlite3.connect(Config.DATABASE_PATH)
    conn.row_factory = _dict_factory
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _get_table_columns(conn, table_name):
    cursor = conn.execute(f"PRAGMA table_info({table_name})")
    return [row["name"] for row in cursor.fetchall()]


def _migrate_legacy_keywords(conn):
    columns = _get_table_columns(conn, "keywords")
    if "article_id" in columns:
        return

    logger.info("Migrating legacy keywords table to new schema")
    conn.execute("ALTER TABLE keywords RENAME TO keywords_legacy")
    conn.execute(
        """
        CREATE TABLE keywords (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id  INTEGER NOT NULL,
            keyword     TEXT NOT NULL,
            weight      REAL DEFAULT 1,
            FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE CASCADE
        )
        """
    )


def _migrate_legacy_alerts(conn):
    columns = _get_table_columns(conn, "alerts")
    if "alert_type" in columns and "severity" in columns:
        return

    logger.info("Migrating legacy alerts table to new schema")
    conn.execute("ALTER TABLE alerts RENAME TO alerts_legacy")
    conn.execute(
        """
        CREATE TABLE alerts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_type  TEXT NOT NULL,
            title       TEXT NOT NULL,
            message     TEXT NOT NULL,
            severity    TEXT DEFAULT 'info',
            created_at  TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO alerts (alert_type, title, message, severity, created_at)
        SELECT
            'legacy',
            title,
            message,
            CASE
                WHEN level = 'danger' THEN 'danger'
                WHEN level = 'warning' THEN 'warning'
                ELSE 'info'
            END,
            created_at
        FROM alerts_legacy
        """
    )


def init_db():
    """Create all tables if they do not already exist."""
    with get_connection() as conn:
        try:
            existing_tables = [row["name"] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        except sqlite3.DatabaseError:
            existing_tables = []

        if "keywords" in existing_tables:
            _migrate_legacy_keywords(conn)
        if "alerts" in existing_tables:
            _migrate_legacy_alerts(conn)

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS articles (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                title           TEXT NOT NULL,
                description     TEXT,
                url             TEXT UNIQUE NOT NULL,
                image_url       TEXT,
                source          TEXT,
                category        TEXT,
                published_at    TEXT,
                fetched_at      TEXT NOT NULL,
                sentiment_score REAL DEFAULT 0,
                sentiment_label TEXT DEFAULT 'neutral'
            );

            CREATE TABLE IF NOT EXISTS keywords (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                article_id  INTEGER NOT NULL,
                keyword     TEXT NOT NULL,
                weight      REAL DEFAULT 1,
                FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS trend_snapshots (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword     TEXT NOT NULL,
                count       INTEGER NOT NULL,
                snapshot_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_type  TEXT NOT NULL,
                title       TEXT NOT NULL,
                message     TEXT NOT NULL,
                severity    TEXT DEFAULT 'info',
                created_at  TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published_at);
            CREATE INDEX IF NOT EXISTS idx_articles_category ON articles(category);
            CREATE INDEX IF NOT EXISTS idx_keywords_keyword ON keywords(keyword);
            CREATE INDEX IF NOT EXISTS idx_keywords_article ON keywords(article_id);
            """
        )


# ---------------------------------------------------------------------
# Articles
# ---------------------------------------------------------------------

def article_exists(url):
    with get_connection() as conn:
        row = conn.execute("SELECT 1 FROM articles WHERE url = ?", (url,)).fetchone()
        return row is not None


def insert_article(title, description, url, image_url, source, category,
                    published_at, sentiment_score, sentiment_label):
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO articles
                (title, description, url, image_url, source, category,
                 published_at, fetched_at, sentiment_score, sentiment_label)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (title, description, url, image_url, source, category,
             published_at, datetime.utcnow().isoformat(),
             sentiment_score, sentiment_label),
        )
        return cur.lastrowid


def insert_keywords(article_id, keywords):
    """keywords: list of (keyword, weight) tuples."""
    with get_connection() as conn:
        conn.executemany(
            "INSERT INTO keywords (article_id, keyword, weight) VALUES (?, ?, ?)",
            [(article_id, kw, weight) for kw, weight in keywords],
        )


def get_latest_articles(limit=12, offset=0, category=None, search=None):
    query = "SELECT * FROM articles WHERE 1=1"
    params = []
    if category and category != "All":
        query += " AND category = ?"
        params.append(category)
    if search:
        query += " AND (title LIKE ? OR description LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    query += " ORDER BY published_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    with get_connection() as conn:
        return conn.execute(query, params).fetchall()


def count_articles(category=None, search=None):
    query = "SELECT COUNT(*) as total FROM articles WHERE 1=1"
    params = []
    if category and category != "All":
        query += " AND category = ?"
        params.append(category)
    if search:
        query += " AND (title LIKE ? OR description LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    with get_connection() as conn:
        return conn.execute(query, params).fetchone()["total"]


def get_articles_since(hours):
    since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM articles WHERE published_at >= ? ORDER BY published_at DESC",
            (since,),
        ).fetchall()


def get_category_distribution():
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT category, COUNT(*) as count
            FROM articles
            GROUP BY category
            ORDER BY count DESC
            """
        ).fetchall()


def get_top_sources(limit=6):
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT source, COUNT(*) as count
            FROM articles
            WHERE source IS NOT NULL AND source != ''
            GROUP BY source
            ORDER BY count DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()


def get_sentiment_counts(hours=None):
    query = "SELECT sentiment_label, COUNT(*) as count FROM articles"
    params = []
    if hours:
        since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
        query += " WHERE published_at >= ?"
        params.append(since)
    query += " GROUP BY sentiment_label"
    with get_connection() as conn:
        return conn.execute(query, params).fetchall()


def get_sentiment_timeline(days=7):
    """Average sentiment per day for the last `days` days."""
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT substr(published_at, 1, 10) as day,
                   AVG(sentiment_score) as avg_score,
                   COUNT(*) as count
            FROM articles
            WHERE published_at >= ?
            GROUP BY day
            ORDER BY day ASC
            """,
            (since,),
        ).fetchall()


def prune_old_articles(days):
    cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
    with get_connection() as conn:
        conn.execute("DELETE FROM articles WHERE published_at < ?", (cutoff,))


# ---------------------------------------------------------------------
# Keywords / Trends
# ---------------------------------------------------------------------

def get_keyword_counts_since(hours):
    since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT k.keyword as keyword, COUNT(*) as count, SUM(k.weight) as total_weight
            FROM keywords k
            JOIN articles a ON a.id = k.article_id
            WHERE a.published_at >= ?
            GROUP BY k.keyword
            ORDER BY count DESC
            """,
            (since,),
        ).fetchall()


def get_keyword_counts_between(start_hours_ago, end_hours_ago):
    start = (datetime.utcnow() - timedelta(hours=start_hours_ago)).isoformat()
    end = (datetime.utcnow() - timedelta(hours=end_hours_ago)).isoformat()
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT k.keyword as keyword, COUNT(*) as count
            FROM keywords k
            JOIN articles a ON a.id = k.article_id
            WHERE a.published_at >= ? AND a.published_at < ?
            GROUP BY k.keyword
            ORDER BY count DESC
            """,
            (start, end),
        ).fetchall()


def save_trend_snapshot(keyword, count):
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO trend_snapshots (keyword, count, snapshot_at) VALUES (?, ?, ?)",
            (keyword, count, datetime.utcnow().isoformat()),
        )


def get_keyword_history(keyword, days=7):
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT count, snapshot_at FROM trend_snapshots
            WHERE keyword = ? AND snapshot_at >= ?
            ORDER BY snapshot_at ASC
            """,
            (keyword, since),
        ).fetchall()


# ---------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------

def insert_alert(alert_type, title, message, severity="info"):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO alerts (alert_type, title, message, severity, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (alert_type, title, message, severity, datetime.utcnow().isoformat()),
        )


def get_recent_alerts(limit=10):
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM alerts ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()


def clear_old_alerts(days=3):
    cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
    with get_connection() as conn:
        conn.execute("DELETE FROM alerts WHERE created_at < ?", (cutoff,))
