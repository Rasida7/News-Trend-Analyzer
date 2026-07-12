# Pulse — News Trend Analyzer

A Flask dashboard that pulls headlines from RSS feeds, scores their
sentiment, extracts keywords, and surfaces trending topics and
real-time alerts — all backed by a local SQLite database.

## Features

- **No API key required** — fetches from Google News RSS topic feeds
  (Technology, Business, World, Science, Health, Sports) via `feedparser`.
- **Sentiment analysis** with VADER, tuned for short headline-style text.
- **Keyword extraction** — lightweight frequency + phrase detection,
  no heavy NLP dependency.
- **Trend analysis** — trending keywords with % change vs. the prior
  window, sentiment timeline, category mix, top sources.
- **Real-time alerts** — flags keyword spikes and negative-sentiment swings.
- **Background scheduler** (APScheduler) refreshes data automatically.
- **Dashboard UI** — glassmorphic SaaS-style frontend, no chart library;
  charts are drawn as plain SVG in `static/script.js`.

## Project structure

```
NewsTrendAnalyzer/
├── app.py                    # Flask app + API routes + scheduler
├── config.py                 # Feeds, thresholds, categories, DB path
├── requirements.txt
├── database/
│   └── news.db               # created automatically on first run
├── services/
│   ├── news_fetcher.py       # RSS polling → sentiment → keywords → DB
│   ├── sentiment.py          # VADER wrapper
│   ├── keyword_extractor.py  # frequency + phrase-based extraction
│   └── trend_analyzer.py     # trending topics, timelines, alerts
├── models/
│   └── database.py           # SQLite schema + all queries
├── templates/
│   └── index.html            # dashboard markup
└── static/
    ├── style.css              # dashboard theme
    ├── script.js              # fetches API data, renders charts/cards
    └── images/
```

## Setup

```bash
cd NewsTrendAnalyzer
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open **http://localhost:5000**.

On first run, the background scheduler immediately fetches all
configured RSS feeds, then repeats every `REFRESH_INTERVAL_MINUTES`
(default 15). You can also trigger a manual refresh from the
dashboard's refresh button, which calls `POST /api/refresh`.

## Configuration

Everything tunable lives in `config.py`:

- `RSS_FEEDS` — add/remove categories or swap in any RSS source.
- `REFRESH_INTERVAL_MINUTES` — background polling cadence.
- `TRENDING_WINDOW_HOURS` / `TRENDING_COMPARISON_HOURS` — the windows
  used to compute trend velocity.
- `ALERT_SPIKE_MULTIPLIER` / `ALERT_NEGATIVE_SHARE_THRESHOLD` — alert
  sensitivity.

## API endpoints

| Endpoint | Description |
|---|---|
| `GET /api/stats` | Hero stat card numbers |
| `GET /api/news` | Paginated, filterable article list |
| `GET /api/trending` | Trending keywords with velocity |
| `GET /api/keywords` | Keyword cloud data |
| `GET /api/chart/sentiment-timeline` | Daily average sentiment |
| `GET /api/chart/category-distribution` | Category mix for the donut chart |
| `GET /api/sources` | Top sources by article count |
| `GET /api/alerts` | Recent spike / sentiment alerts |
| `POST /api/refresh` | Manually trigger a fetch cycle |

## Notes

- The world map panel is illustrative (static SVG placeholder) since
  no per-article geolocation is collected — wire in a geocoding step
  in `news_fetcher.py` if you want it live.
- SQLite is used for simplicity; swap `models/database.py` for
  PostgreSQL/MySQL if you need concurrent writers at scale.
