/**
 * script.js
 * Frontend logic for the Pulse News Trend Analyzer dashboard.
 * Fetches JSON from the Flask API and renders it into the markup
 * defined in templates/index.html. No external chart library is
 * used - the line and donut charts are drawn as plain SVG so they
 * stay in sync with the CSS custom properties already defined in
 * style.css.
 */

(() => {
  "use strict";

  const state = {
    category: "All",
    search: "",
    page: 1,
    pageSize: 9,
    chartDays: 7,
    donutColors: ["#6C63FF", "#00D4FF", "#22C55E", "#F59E0B", "#EF4444", "#A78BFA"],
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const debounce = (fn, delay) => {
    let timer = null;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), delay);
    };
  };

  async function fetchJSON(url, options) {
    try {
      const res = await fetch(url, options);
      if (!res.ok) throw new Error(`Request failed: ${res.status}`);
      return await res.json();
    } catch (err) {
      console.error("Fetch error:", url, err);
      return null;
    }
  }

  function timeAgo(isoString) {
    if (!isoString) return "";
    const then = new Date(isoString.replace(" ", "T") + (isoString.endsWith("Z") ? "" : "Z"));
    const diffMs = Date.now() - then.getTime();
    const mins = Math.floor(diffMs / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    const days = Math.floor(hrs / 24);
    return `${days}d ago`;
  }

  function escapeHTML(str) {
    if (!str) return "";
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // -------------------------------------------------------------
  // Stats
  // -------------------------------------------------------------

  async function loadStats() {
    const data = await fetchJSON("/api/stats");
    if (!data) return;

    $("#totalArticlesValue").textContent = data.total_articles.toLocaleString();
    $("#positiveSentimentValue").textContent = `${data.positive_sentiment_pct}%`;
    $("#trendingTopicsValue").textContent = data.trending_topics_count.toLocaleString();
    $("#totalSourcesValue").textContent = data.total_sources.toLocaleString();

    const sentimentTrendEl = $("#sentimentTrend");
    const changeAbs = Math.abs(data.sentiment_trend_change);
    sentimentTrendEl.textContent = `${data.sentiment_trend_direction === "up" ? "▲" : "▼"} ${changeAbs}`;
    sentimentTrendEl.className = `stat-card-trend ${data.sentiment_trend_direction === "up" ? "up" : "down"}`;

    $("#trendingBadge").textContent = data.trending_topics_count;
  }

  // -------------------------------------------------------------
  // Sentiment line chart (plain SVG)
  // -------------------------------------------------------------

  async function loadSentimentChart(days = state.chartDays) {
    const data = await fetchJSON(`/api/chart/sentiment-timeline?days=${days}`);
    const container = $("#sentimentChartPlaceholder");
    if (!data || !container) return;

    const timeline = data.timeline || [];
    if (timeline.length === 0) {
      container.innerHTML = `<p style="color:var(--color-muted); font-size:0.85rem; padding: 2rem;">Not enough data yet — check back after the next refresh.</p>`;
      return;
    }

    const width = 800;
    const height = 300;
    const padding = 30;
    const scores = timeline.map((t) => t.avg_score);
    const minScore = Math.min(-0.2, ...scores);
    const maxScore = Math.max(0.2, ...scores);
    const range = maxScore - minScore || 1;

    const points = timeline.map((t, i) => {
      const x = padding + (i / Math.max(timeline.length - 1, 1)) * (width - padding * 2);
      const y = height - padding - ((t.avg_score - minScore) / range) * (height - padding * 2);
      return [x, y];
    });

    const linePath = points.map((p, i) => `${i === 0 ? "M" : "L"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
    const areaPath = `${linePath} L${points[points.length - 1][0].toFixed(1)},${height - padding} L${points[0][0].toFixed(1)},${height - padding} Z`;

    container.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" style="width:100%; height:100%;">
        <defs>
          <linearGradient id="chartAreaGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#00D4FF" stop-opacity="0.5"/>
            <stop offset="100%" stop-color="#00D4FF" stop-opacity="0"/>
          </linearGradient>
        </defs>
        <path class="chart-area" d="${areaPath}"></path>
        <path class="chart-stroke" d="${linePath}"></path>
        ${points.map((p) => `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3.5" fill="#00D4FF"></circle>`).join("")}
      </svg>
    `;
  }

  // -------------------------------------------------------------
  // Donut chart (category distribution)
  // -------------------------------------------------------------

  async function loadDonutChart() {
    const data = await fetchJSON("/api/chart/category-distribution");
    const wrapper = $("#donutChartWrapper");
    const legend = $("#donutLegend");
    if (!data || !wrapper || !legend) return;

    const dist = data.distribution || [];
    const total = dist.reduce((sum, d) => sum + d.count, 0);
    $("#donutCenterValue").textContent = total.toLocaleString();

    if (total === 0) {
      legend.innerHTML = `<p style="color:var(--color-muted); font-size:0.82rem;">No articles yet.</p>`;
      return;
    }

    const radius = 90;
    const circumference = 2 * Math.PI * radius;
    let offsetAccum = 0;

    const segments = dist.map((d, i) => {
      const fraction = d.count / total;
      const dash = fraction * circumference;
      const segment = `
        <circle
          class="donut-segment"
          cx="110" cy="110" r="${radius}"
          stroke="${state.donutColors[i % state.donutColors.length]}"
          stroke-dasharray="${dash.toFixed(1)} ${(circumference - dash).toFixed(1)}"
          stroke-dashoffset="${(-offsetAccum).toFixed(1)}"
        ></circle>`;
      offsetAccum += dash;
      return segment;
    }).join("");

    const existingCenter = wrapper.querySelector(".donut-center-text");
    wrapper.innerHTML = `
      <svg width="220" height="220" viewBox="0 0 220 220">
        <circle class="donut-track" cx="110" cy="110" r="${radius}"></circle>
        ${segments}
      </svg>
    `;
    wrapper.appendChild(existingCenter);

    legend.innerHTML = dist.map((d, i) => `
      <div class="donut-legend-item">
        <div class="donut-legend-left">
          <span class="donut-legend-dot" style="background:${state.donutColors[i % state.donutColors.length]}"></span>
          ${escapeHTML(d.category)}
        </div>
        <span class="donut-legend-value">${d.count}</span>
      </div>
    `).join("");
  }

  // -------------------------------------------------------------
  // Trending topics
  // -------------------------------------------------------------

  function renderSparkline(values, direction) {
    if (!values || values.length < 2) values = [0, values?.[0] || 0];
    const w = 60, h = 28;
    const max = Math.max(...values, 1);
    const min = Math.min(...values, 0);
    const range = max - min || 1;
    const points = values.map((v, i) => {
      const x = (i / (values.length - 1)) * w;
      const y = h - ((v - min) / range) * h;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    return `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}"><polyline points="${points}" /></svg>`;
  }

  async function loadTrending() {
    const data = await fetchJSON("/api/trending?limit=8");
    const list = $("#trendingList");
    if (!data || !list) return;

    const trending = data.trending || [];
    if (trending.length === 0) {
      list.innerHTML = `<p style="color:var(--color-muted); font-size:0.85rem;">No trending topics yet — trends appear after a few fetch cycles.</p>`;
      return;
    }

    list.innerHTML = trending.map((t) => {
      const maxCount = trending[0].count || 1;
      const barWidth = Math.max(8, Math.round((t.count / maxCount) * 100));
      return `
        <div class="trending-item">
          <div class="trending-rank">${t.count}</div>
          <div class="trending-content">
            <div class="trending-title">${escapeHTML(t.keyword)}</div>
            <div class="trending-meta">${t.direction === "up" ? "▲" : "▼"} ${Math.abs(t.change_pct)}% vs. prior window</div>
            <div class="trending-progress-bar"><div class="trending-progress-fill" style="width:${barWidth}%"></div></div>
          </div>
          <div class="trending-mini-graph ${t.direction}">${renderSparkline(t.sparkline, t.direction)}</div>
        </div>
      `;
    }).join("");
  }

  // -------------------------------------------------------------
  // News grid
  // -------------------------------------------------------------

  function newsCardTemplate(article) {
    const image = article.image_url || "https://images.unsplash.com/photo-1495020689067-958852a7765e?w=600&auto=format&fit=crop&q=60";
    const sentimentClass = article.sentiment_label === "positive" ? "success" : article.sentiment_label === "negative" ? "danger" : "warning";
    return `
      <div class="news-card">
        <div class="news-card-image-wrap">
          <img class="news-card-image" src="${escapeHTML(image)}" alt="" loading="lazy" onerror="this.src='https://images.unsplash.com/photo-1495020689067-958852a7765e?w=600&auto=format&fit=crop&q=60'">
          <span class="category-badge">${escapeHTML(article.category || "General")}</span>
        </div>
        <div class="news-card-body">
          <h3 class="news-card-title">${escapeHTML(article.title)}</h3>
          <p class="news-card-description">${escapeHTML(article.description || "No description available.")}</p>
          <div class="news-card-footer">
            <span class="news-card-date">${escapeHTML(article.source || "Unknown")} · ${timeAgo(article.published_at)}</span>
            <a class="news-card-btn" href="${escapeHTML(article.url)}" target="_blank" rel="noopener noreferrer">Read <span class="status-badge ${sentimentClass}">${escapeHTML(article.sentiment_label)}</span></a>
          </div>
        </div>
      </div>
    `;
  }

  async function loadNews(reset = true) {
    if (reset) state.page = 1;
    const params = new URLSearchParams({
      page: state.page,
      page_size: state.pageSize,
      category: state.category,
      search: state.search,
    });
    const data = await fetchJSON(`/api/news?${params.toString()}`);
    const grid = $("#newsGrid");
    if (!data || !grid) return;

    const cardsHTML = data.articles.map(newsCardTemplate).join("");
    grid.innerHTML = reset ? cardsHTML : grid.innerHTML + cardsHTML;

    $("#newsResultsLabel").textContent = `${data.total.toLocaleString()} article${data.total === 1 ? "" : "s"} · ${state.category === "All" ? "all categories" : state.category}`;
    $("#loadMoreBtn").style.display = data.has_more ? "inline-flex" : "none";

    if (data.articles.length === 0 && reset) {
      grid.innerHTML = `<p style="color:var(--color-muted); font-size:0.9rem; grid-column: 1 / -1;">No headlines match your filters yet. Try a different search or category, or wait for the next refresh cycle.</p>`;
    }
  }

  // -------------------------------------------------------------
  // Sources
  // -------------------------------------------------------------

  async function loadSources() {
    const data = await fetchJSON("/api/sources?limit=6");
    const list = $("#sourcesList");
    if (!data || !list) return;

    const sources = data.sources || [];
    if (sources.length === 0) {
      list.innerHTML = `<p style="color:var(--color-muted); font-size:0.85rem;">No sources tracked yet.</p>`;
      return;
    }

    list.innerHTML = sources.map((s) => `
      <div class="source-item">
        <div class="source-icon">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M4 4h16v16H4z" stroke="currentColor" stroke-width="1.6"/><path d="M8 9h8M8 13h8M8 17h4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>
        </div>
        <div class="source-info">
          <div class="source-name">${escapeHTML(s.source)}</div>
          <div class="source-bar-track"><div class="source-bar-fill" style="width:${s.percentage}%"></div></div>
        </div>
        <div class="source-percentage">${s.percentage}%</div>
      </div>
    `).join("");
  }

  // -------------------------------------------------------------
  // Keywords
  // -------------------------------------------------------------

  async function loadKeywords() {
    const data = await fetchJSON("/api/keywords?limit=28");
    const wrap = $("#keywordsWrap");
    if (!data || !wrap) return;

    const keywords = data.keywords || [];
    if (keywords.length === 0) {
      wrap.innerHTML = `<p style="color:var(--color-muted); font-size:0.85rem;">Keywords will appear once articles are fetched.</p>`;
      return;
    }

    const maxCount = keywords[0]?.count || 1;
    wrap.innerHTML = keywords.map((k) => {
      const trending = k.count >= maxCount * 0.7;
      return `
        <span class="keyword-pill ${trending ? "trending" : ""}" data-keyword="${escapeHTML(k.keyword)}">
          ${escapeHTML(k.keyword)} <span class="keyword-count">${k.count}</span>
        </span>
      `;
    }).join("");
  }

  // -------------------------------------------------------------
  // Alerts
  // -------------------------------------------------------------

  async function loadAlerts() {
    const data = await fetchJSON("/api/alerts?limit=10");
    const list = $("#alertsList");
    if (!data || !list) return;

    const alerts = data.alerts || [];
    $("#alertsBadge").textContent = alerts.length;
    $("#alertsPulse").style.display = alerts.length > 0 ? "block" : "none";

    if (alerts.length === 0) {
      list.innerHTML = `<p style="color:var(--color-muted); font-size:0.85rem;">No alerts right now — you'll see spikes and sentiment swings here as they happen.</p>`;
      return;
    }

    const iconFor = (severity) => {
      if (severity === "danger") return `<svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M12 9v4M12 17h.01" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="1.8"/></svg>`;
      if (severity === "warning") return `<svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M3 17l6-6 4 4 8-9" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
      return `<svg width="18" height="18" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="1.8"/><path d="M12 8v4l3 2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>`;
    };

    list.innerHTML = alerts.map((a) => `
      <div class="alert-card ${a.severity}">
        <div class="alert-icon">${iconFor(a.severity)}</div>
        <div class="alert-content">
          <div class="alert-title">${escapeHTML(a.title)}</div>
          <div class="alert-message">${escapeHTML(a.message)}</div>
          <div class="alert-time">${timeAgo(a.created_at)}</div>
        </div>
      </div>
    `).join("");
  }

  // -------------------------------------------------------------
  // Refresh everything
  // -------------------------------------------------------------

  async function loadAll() {
    await Promise.all([
      loadStats(),
      loadSentimentChart(),
      loadDonutChart(),
      loadTrending(),
      loadNews(true),
      loadSources(),
      loadKeywords(),
      loadAlerts(),
    ]);
  }

  // -------------------------------------------------------------
  // Event wiring
  // -------------------------------------------------------------

  function wireSidebar() {
    const sidebar = $("#sidebar");
    const appRoot = $("#appRoot");

    $("#sidebarToggle")?.addEventListener("click", () => {
      sidebar.classList.toggle("collapsed");
      appRoot.classList.toggle("sidebar-collapsed");
    });

    $("#mobileMenuBtn")?.addEventListener("click", () => {
      sidebar.classList.toggle("mobile-open");
    });

    $$(".category-filter").forEach((item) => {
      item.addEventListener("click", () => {
        $$(".category-filter").forEach((i) => i.classList.remove("active"));
        item.classList.add("active");
        state.category = item.dataset.category;
        loadNews(true);
        sidebar.classList.remove("mobile-open");
      });
    });

    $("#darkModeSwitch")?.addEventListener("click", (e) => {
      e.currentTarget.classList.toggle("on");
    });
  }

  function wireNavbar() {
    $("#searchInput")?.addEventListener("input", debounce((e) => {
      state.search = e.target.value.trim();
      loadNews(true);
    }, 350));

    $("#refreshBtn")?.addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      btn.style.pointerEvents = "none";
      btn.querySelector("svg").style.animation = "rotate 0.8s linear infinite";
      await fetchJSON("/api/refresh", { method: "POST" });
      await loadAll();
      btn.style.pointerEvents = "auto";
      btn.querySelector("svg").style.animation = "";
    });

    $("#exportBtn")?.addEventListener("click", () => {
      window.open("/api/news?page_size=100", "_blank");
    });

    $("#profileDropdown")?.addEventListener("click", (e) => {
      e.currentTarget.classList.toggle("open");
    });

    document.addEventListener("click", (e) => {
      const dropdown = $("#profileDropdown");
      if (dropdown && !dropdown.contains(e.target)) dropdown.classList.remove("open");
    });
  }

  function wireChartTabs() {
    $$(".chart-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        $$(".chart-tab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        state.chartDays = parseInt(tab.dataset.days, 10);
        loadSentimentChart(state.chartDays);
      });
    });
  }

  function wireLoadMore() {
    $("#loadMoreBtn")?.addEventListener("click", () => {
      state.page += 1;
      loadNews(false);
    });
  }

  function init() {
    wireSidebar();
    wireNavbar();
    wireChartTabs();
    wireLoadMore();
    loadAll();
    // Keep the dashboard fresh without a manual click.
    setInterval(loadAll, 5 * 60 * 1000);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
