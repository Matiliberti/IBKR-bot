"""
News fetcher — polls RSS feeds from major financial sources.
Runs in a QThread, emits new articles via Qt signals.
"""
import time
from datetime import datetime, timedelta
from html.parser import HTMLParser

from PyQt5.QtCore import QThread, pyqtSignal

try:
    import feedparser
    FEEDPARSER_AVAILABLE = True
except ImportError:
    FEEDPARSER_AVAILABLE = False

SOURCES = {
    "reuters": {
        "name": "Reuters",
        "url":  "https://feeds.reuters.com/reuters/businessNews",
        "color": "#ff6b35",
    },
    "cnbc": {
        "name": "CNBC",
        "url":  "https://www.cnbc.com/id/100003114/device/rss/rss.html",
        "color": "#0084d1",
    },
    "marketwatch": {
        "name": "MarketWatch",
        "url":  "https://feeds.marketwatch.com/marketwatch/topstories/",
        "color": "#00a651",
    },
    "yahoo_finance": {
        "name": "Yahoo Finance",
        "url":  "https://finance.yahoo.com/news/rssindex",
        "color": "#7b0099",
    },
    "ft": {
        "name": "Financial Times",
        "url":  "https://www.ft.com/rss/home",
        "color": "#ff7d19",
    },
    "investing": {
        "name": "Investing.com",
        "url":  "https://www.investing.com/rss/news.rss",
        "color": "#e74c3c",
    },
}

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


def _strip_html(text: str) -> str:
    class _S(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts = []
        def handle_data(self, d):
            self.parts.append(d)
    s = _S()
    s.feed(text)
    return " ".join(s.parts)


class NewsFetcher(QThread):
    news_fetched = pyqtSignal(list)   # list[dict]
    status       = pyqtSignal(str)
    error        = pyqtSignal(str)

    def __init__(self, sources=None, interval: int = 300):
        super().__init__()
        self.sources  = sources or list(SOURCES.keys())
        self.interval = interval
        self._running = False
        self._seen: set = set()
        self._wsj_fetcher = None   # set via set_wsj_credentials()

    def set_wsj_credentials(self, email: str, password: str):
        from src.wsj_fetcher import WSJFetcher
        if self._wsj_fetcher is None:
            self._wsj_fetcher = WSJFetcher(email, password)
        else:
            self._wsj_fetcher.set_credentials(email, password)

    def run(self):
        self._running = True
        self.status.emit("News fetcher started")
        while self._running:
            self._fetch_cycle()
            # Sleep in 1-second ticks so we can stop promptly
            for _ in range(self.interval):
                if not self._running:
                    break
                time.sleep(1)

    def fetch_now(self):
        """Trigger an immediate out-of-cycle fetch (call from GUI thread)."""
        if not self.isRunning():
            self._running = True
            self.start()
        # If already running the timer will fire soon anyway; this is best-effort

    def stop(self):
        self._running = False

    # ── Internal ─────────────────────────────────────────────────────────────

    def _fetch_cycle(self):
        if not FEEDPARSER_AVAILABLE:
            self.error.emit("feedparser not installed — run: pip install feedparser")
            return

        new_items: list = []

        # WSJ first (high priority)
        if self._wsj_fetcher is not None:
            try:
                wsj_items = self._wsj_fetcher.fetch()
                # Filter already-seen titles
                fresh = [i for i in wsj_items if i["title"] not in self._seen]
                for i in fresh:
                    self._seen.add(i["title"])
                new_items.extend(fresh)
            except Exception as e:
                self.error.emit(f"[WSJ] fetch error: {e}")

        # Other sources
        for key in self.sources:
            src = SOURCES.get(key)
            if not src:
                continue
            try:
                items = self._fetch_one(key, src)
                new_items.extend(items)
            except Exception as e:
                self.error.emit(f"[{src['name']}] fetch error: {e}")

        if new_items:
            self.news_fetched.emit(new_items)
            wsj_count   = sum(1 for i in new_items if i.get("source") == "wsj")
            other_count = len(new_items) - wsj_count
            self.status.emit(
                f"Fetched {len(new_items)} articles "
                f"({wsj_count} WSJ, {other_count} other)"
            )
        else:
            self.status.emit("No new articles")

    def _fetch_one(self, key: str, src: dict) -> list:
        feed = feedparser.parse(src["url"], request_headers=_HEADERS)
        cutoff = datetime.now() - timedelta(hours=8)
        items = []

        for entry in feed.entries[:25]:
            title = (entry.get("title") or "").strip()
            if not title or title in self._seen:
                continue

            # Date filter + capture publication time
            parsed = entry.get("published_parsed") or entry.get("updated_parsed")
            pub_iso = None
            if parsed:
                pub_dt = datetime(*parsed[:6])
                if pub_dt < cutoff:
                    continue
                pub_iso = pub_dt.strftime("%d %b %Y  %H:%M")

            raw_summary = (
                entry.get("summary")
                or entry.get("description")
                or ""
            )
            summary = _strip_html(raw_summary)[:400].strip()
            url = entry.get("link", "")

            self._seen.add(title)
            items.append(
                {
                    "source":        key,
                    "source_name":   src["name"],
                    "source_color":  src["color"],
                    "title":         title,
                    "summary":       summary,
                    "url":           url,
                    "published":     pub_iso,                    # real pub date
                    "fetched_at":    datetime.now().isoformat(), # app load time
                    "timestamp":     datetime.now().isoformat(), # kept for compat
                }
            )

        return items
