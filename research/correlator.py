"""
Correlator — for each trade, find news items published in the
window before the trade. Returns enriched trade records.

Correlation window: configurable, default 0–90 minutes before trade.
"""
from datetime import datetime, timedelta
from typing import List, Dict, Tuple


def correlate(
    trades: List[Dict],
    news_items: List[Dict],
    window_minutes: int = 90,
    min_minutes: int = 0,
) -> List[Dict]:
    """
    For each trade return a dict with the trade + list of 'preceding_news'
    published in [trade_time - window_minutes, trade_time - min_minutes].

    Also attaches:
      - news_count       : number of matching articles
      - top_source       : most frequent source in window
      - source_counts    : {source: count}
      - window_headlines : list of titles
    """
    # Pre-parse news timestamps once
    parsed_news = []
    for n in news_items:
        try:
            parsed_news.append((datetime.fromisoformat(n["timestamp"]), n))
        except Exception:
            pass

    enriched = []
    for trade in trades:
        try:
            trade_dt = datetime.fromisoformat(trade["timestamp"])
        except Exception:
            enriched.append({**trade, "preceding_news": [], "news_count": 0})
            continue

        window_start = trade_dt - timedelta(minutes=window_minutes)
        window_end   = trade_dt - timedelta(minutes=min_minutes)

        preceding = [
            n for (ts, n) in parsed_news
            if window_start <= ts <= window_end
        ]

        source_counts: Dict[str, int] = {}
        for n in preceding:
            src = n.get("source", "unknown")
            source_counts[src] = source_counts.get(src, 0) + 1

        top_source = max(source_counts, key=source_counts.get) if source_counts else None

        enriched.append({
            **trade,
            "preceding_news":   preceding,
            "news_count":       len(preceding),
            "top_source":       top_source,
            "source_counts":    source_counts,
            "window_headlines": [n.get("title", "") for n in preceding],
        })

    return enriched


def split_by_outcome(
    enriched_trades: List[Dict],
    threshold: float = 0.0,
) -> Tuple[List[Dict], List[Dict]]:
    """Split trades into profitable and unprofitable by P&L threshold."""
    profitable   = [t for t in enriched_trades if (t.get("pnl") or 0) >  threshold]
    unprofitable = [t for t in enriched_trades if (t.get("pnl") or 0) <= threshold]
    return profitable, unprofitable


def compute_lag_distribution(enriched_trades: List[Dict], news_items: List[Dict]) -> List[float]:
    """
    For each trade that has preceding news, compute the lag in minutes
    between the most recent preceding news article and the trade.
    Useful for finding the optimal reaction window.
    """
    parsed_news = {}
    for n in news_items:
        try:
            parsed_news[n.get("id")] = datetime.fromisoformat(n["timestamp"])
        except Exception:
            pass

    lags = []
    for trade in enriched_trades:
        preceding = trade.get("preceding_news", [])
        if not preceding:
            continue
        try:
            trade_dt = datetime.fromisoformat(trade["timestamp"])
            # Most recent preceding article
            latest_news_dt = max(
                datetime.fromisoformat(n["timestamp"]) for n in preceding
            )
            lag = (trade_dt - latest_news_dt).total_seconds() / 60
            lags.append(lag)
        except Exception:
            pass
    return lags
