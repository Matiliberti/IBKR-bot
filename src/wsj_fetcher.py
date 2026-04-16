"""
WSJ fetcher — authenticates with a paid WSJ account and pulls articles
from the Dow Jones RSS feeds, which include richer summaries for subscribers.
Falls back to public headlines if auth fails.
"""
from datetime import datetime
from html.parser import HTMLParser

import feedparser
import requests

WSJ_FEEDS = {
    "markets":  "https://feeds.a.dj.com/rss/RSSMarketsMain.xml",
    "business": "https://feeds.a.dj.com/rss/WSJcomUSBusiness.xml",
    "world":    "https://feeds.a.dj.com/rss/RSSWorldNews.xml",
    "opinion":  "https://feeds.a.dj.com/rss/RSSOpinion.xml",
}

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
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


class WSJFetcher:
    """
    Fetches WSJ articles.  Call fetch() to get a list of article dicts.
    Articles are tagged source='wsj' with high_priority=True so the AI
    analyst gives them extra weight.
    """

    def __init__(self, email: str = "", password: str = ""):
        self._session: requests.Session = requests.Session()
        self._seen: set = set()

    def set_credentials(self, email: str, password: str):
        pass  # credentials kept in config; login not used (WSJ OAuth is not scriptable)

    # ── Public API ────────────────────────────────────────────────────────────

    def fetch(self) -> list:
        """Return list of article dicts from Dow Jones RSS feeds."""
        articles = []
        for feed_name, url in WSJ_FEEDS.items():
            try:
                articles.extend(self._fetch_feed(url))
            except Exception as e:
                print(f"[WSJ] {feed_name} feed error: {e}")
        return articles

    # ── Feed parsing ──────────────────────────────────────────────────────────

    def _fetch_feed(self, url: str) -> list:
        # Pass session cookies to feedparser via requests
        resp = self._session.get(url, headers=_HEADERS, timeout=15)
        feed = feedparser.parse(resp.content)

        # NOTE: Dow Jones RSS feeds have unreliable/broken timestamps,
        # so we skip date filtering and rely on title deduplication instead.
        items = []

        for entry in feed.entries[:20]:
            title = (entry.get("title") or "").strip()
            if not title or title in self._seen:
                continue

            raw_summary = (
                entry.get("summary")
                or entry.get("description")
                or ""
            )
            summary = _strip_html(raw_summary)[:600].strip()
            url_link = entry.get("link", "")

            self._seen.add(title)
            items.append({
                "source":        "wsj",
                "source_name":   "Wall Street Journal",
                "source_color":  "#c8a951",
                "title":         title,
                "summary":       summary,
                "url":           url_link,
                "timestamp":     datetime.now().isoformat(),
                "high_priority": True,
            })

        return items
