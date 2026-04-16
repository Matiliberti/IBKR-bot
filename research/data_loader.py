"""
Load trades and news from the main app's SQLite database.
Also provides a synthetic-data generator so the module is testable
before enough real trades accumulate.
"""
import json
import os
import random
import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Tuple

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(_BASE, "data", "trades.db")


# ── Real data ─────────────────────────────────────────────────────────────────

def load_trades(min_status: str = "filled") -> List[Dict]:
    """Return filled trades from the DB as list of dicts."""
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM trades WHERE status=? ORDER BY timestamp ASC",
        (min_status,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def load_news(hours_back: int = 0) -> List[Dict]:
    """Return news items. If hours_back=0 returns everything."""
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    if hours_back:
        cutoff = (datetime.now() - timedelta(hours=hours_back)).isoformat()
        rows = conn.execute(
            "SELECT * FROM news_items WHERE timestamp >= ? ORDER BY timestamp ASC",
            (cutoff,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM news_items ORDER BY timestamp ASC"
        ).fetchall()
    conn.close()
    items = []
    for r in rows:
        d = dict(r)
        if d.get("tickers"):
            try:
                d["tickers"] = json.loads(d["tickers"])
            except Exception:
                d["tickers"] = []
        items.append(d)
    return items


def load_analysis_log() -> List[Dict]:
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM analysis_log ORDER BY timestamp ASC"
    ).fetchall()
    conn.close()
    results = []
    for r in rows:
        d = dict(r)
        if d.get("trades_json"):
            try:
                d["trades"] = json.loads(d["trades_json"])
            except Exception:
                d["trades"] = []
        results.append(d)
    return results


# ── Synthetic data (for testing before real trades exist) ─────────────────────

_TICKERS = ["AAPL", "MSFT", "NVDA", "TSLA", "META", "GOOGL", "AMZN", "JPM", "GS", "XOM"]
_SOURCES = ["wsj", "reuters", "cnbc", "marketwatch", "yahoo_finance"]

_BULLISH_HEADLINES = [
    "{ticker} beats Q{q} earnings expectations by wide margin",
    "{ticker} raises full-year guidance amid strong demand",
    "Fed signals rate cuts — bank stocks including {ticker} surge",
    "{ticker} announces $10B share buyback program",
    "Analysts upgrade {ticker} to strong buy on AI momentum",
    "{ticker} reports record revenue, shares jump after hours",
    "Strong jobs report boosts market confidence, {ticker} up 3%",
    "{ticker} wins massive government contract worth $5B",
]

_BEARISH_HEADLINES = [
    "{ticker} misses Q{q} revenue estimates, cuts outlook",
    "Regulatory probe launched into {ticker} business practices",
    "{ticker} announces layoffs of 10% of workforce",
    "Fed signals higher rates for longer — {ticker} among losers",
    "Supply chain disruptions hit {ticker}, analysts cut price target",
    "{ticker} CEO unexpectedly resigns, shares plunge",
    "Inflation data disappoints, markets sell off — {ticker} drops",
    "Competition concerns weigh on {ticker} as rivals gain share",
]

_NEUTRAL_HEADLINES = [
    "{ticker} reports in-line earnings, stock flat",
    "Markets await Fed decision — {ticker} trades sideways",
    "{ticker} expands into new markets — analysts mixed",
    "Tech sector consolidation continues, {ticker} unchanged",
]


def generate_synthetic_data(
    n_trades: int = 80,
    start_days_ago: int = 30,
    seed: int = 42,
) -> Tuple[List[Dict], List[Dict]]:
    """
    Generate realistic synthetic trades + news for testing.
    Returns (trades, news_items).
    """
    random.seed(seed)
    now = datetime.now()
    start = now - timedelta(days=start_days_ago)

    news_items: List[Dict] = []
    trades: List[Dict] = []
    trade_id = 1

    # Generate news events spread over the period
    n_events = n_trades * 3
    for i in range(n_events):
        ticker  = random.choice(_TICKERS)
        source  = random.choice(_SOURCES)
        bias    = random.choice(["bullish", "bearish", "neutral"])
        q       = random.randint(1, 4)

        if bias == "bullish":
            tmpl = random.choice(_BULLISH_HEADLINES)
        elif bias == "bearish":
            tmpl = random.choice(_BEARISH_HEADLINES)
        else:
            tmpl = random.choice(_NEUTRAL_HEADLINES)

        title = tmpl.format(ticker=ticker, q=q)
        ts = start + timedelta(seconds=random.randint(0, start_days_ago * 86400))

        news_items.append({
            "id":        i + 1,
            "timestamp": ts.isoformat(),
            "source":    source,
            "title":     title,
            "summary":   f"Details about {title.lower()}.",
            "tickers":   [ticker],
            "sentiment": bias,
            "processed": 1,
        })

    news_items.sort(key=lambda x: x["timestamp"])

    # Generate trades — each triggered by a news event
    triggering_news = random.sample(news_items, min(n_trades, len(news_items)))
    triggering_news.sort(key=lambda x: x["timestamp"])

    for news in triggering_news:
        # Trade happens 5–45 min after news
        news_dt  = datetime.fromisoformat(news["timestamp"])
        trade_dt = news_dt + timedelta(minutes=random.randint(5, 45))
        ticker   = (news.get("tickers") or [random.choice(_TICKERS)])[0]
        sentiment = news.get("sentiment", "neutral")

        # Determine action based on news sentiment + some noise
        if sentiment == "bullish":
            action = "buy" if random.random() < 0.80 else "sell"
        elif sentiment == "bearish":
            action = "sell" if random.random() < 0.75 else "buy"
        else:
            action = random.choice(["buy", "sell"])

        price    = round(random.uniform(50, 500), 2)
        quantity = random.randint(1, 10)

        # Outcome: correct sentiment → likely profit
        correct = (
            (sentiment == "bullish" and action == "buy") or
            (sentiment == "bearish" and action == "sell")
        )
        if correct:
            pnl_per_share = random.gauss(2.5, 4.0)
        else:
            pnl_per_share = random.gauss(-1.8, 3.5)

        pnl = round(pnl_per_share * quantity, 2)

        trades.append({
            "id":          trade_id,
            "timestamp":   trade_dt.isoformat(),
            "mode":        "simulation",
            "action":      action,
            "ticker":      ticker,
            "quantity":    quantity,
            "price":       price,
            "total_value": round(price * quantity, 2),
            "order_type":  "market",
            "status":      "filled",
            "pnl":         pnl,
            "reasoning":   f"Based on {news['source']} news: {news['title'][:60]}",
            "_news_ref":   news["id"],   # synthetic link
        })
        trade_id += 1

    return trades, news_items


def has_real_data(min_trades: int = 5) -> bool:
    trades = load_trades()
    return len(trades) >= min_trades
