"""
Pattern analyzer — extracts insights from correlated trade+news data.

Analyses:
  1. Keyword patterns   — TF-IDF on headlines before profitable vs unprofitable trades
  2. Source reliability — win-rate per news source
  3. Timing patterns    — does reaction speed correlate with outcome?
  4. Ticker patterns    — per-ticker win-rate and avg P&L
  5. Sentiment accuracy — did Claude's bullish/bearish call match outcome?
  6. Time-of-day        — which hours produce better trades
"""
import re
from collections import defaultdict
from datetime import datetime
from typing import List, Dict, Tuple

import numpy as np


# ── Helpers ───────────────────────────────────────────────────────────────────

_STOPWORDS = {
    "the", "a", "an", "in", "on", "at", "to", "for", "of", "and", "or",
    "is", "are", "was", "be", "by", "as", "it", "its", "that", "this",
    "with", "from", "will", "after", "amid", "into", "up", "down",
    "says", "said", "has", "have", "had", "but", "not", "over", "s",
    "new", "report", "reports", "share", "shares", "stock", "stocks",
}


def _tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[a-z]{3,}", text.lower())
    return [t for t in tokens if t not in _STOPWORDS]


def _all_headlines(trades: List[Dict]) -> List[str]:
    return [h for t in trades for h in t.get("window_headlines", [])]


# ── 1. Keyword analysis (TF-IDF inspired) ─────────────────────────────────────

def keyword_analysis(
    profitable: List[Dict],
    unprofitable: List[Dict],
    top_n: int = 20,
) -> Dict:
    """
    Return words that appear disproportionately often before
    profitable vs unprofitable trades.
    """
    def term_freq(headlines: List[str]) -> Dict[str, float]:
        counts: Dict[str, int] = defaultdict(int)
        total = 0
        for h in headlines:
            for tok in _tokenize(h):
                counts[tok] += 1
                total += 1
        if total == 0:
            return {}
        return {k: v / total for k, v in counts.items()}

    prof_tf   = term_freq(_all_headlines(profitable))
    unprof_tf = term_freq(_all_headlines(unprofitable))

    all_words = set(prof_tf) | set(unprof_tf)
    epsilon   = 1e-6

    bullish_words = {}
    bearish_words = {}

    for word in all_words:
        p = prof_tf.get(word, epsilon)
        u = unprof_tf.get(word, epsilon)
        ratio = p / u
        if ratio > 1.5:
            bullish_words[word] = round(ratio, 2)
        elif ratio < 0.67:
            bearish_words[word] = round(1 / ratio, 2)

    return {
        "bullish_keywords": dict(
            sorted(bullish_words.items(), key=lambda x: -x[1])[:top_n]
        ),
        "bearish_keywords": dict(
            sorted(bearish_words.items(), key=lambda x: -x[1])[:top_n]
        ),
    }


# ── 2. Source reliability ─────────────────────────────────────────────────────

def source_reliability(enriched_trades: List[Dict]) -> Dict[str, Dict]:
    """
    For each news source: win-rate, avg P&L, trade count.
    A trade is attributed to a source if that source had articles in the window.
    """
    stats: Dict[str, Dict] = defaultdict(lambda: {
        "wins": 0, "losses": 0, "total_pnl": 0.0, "count": 0
    })

    for trade in enriched_trades:
        pnl  = trade.get("pnl") or 0.0
        won  = pnl > 0
        for src, cnt in trade.get("source_counts", {}).items():
            stats[src]["count"]     += 1
            stats[src]["total_pnl"] += pnl
            if won:
                stats[src]["wins"]   += 1
            else:
                stats[src]["losses"] += 1

    result = {}
    for src, s in stats.items():
        total = s["wins"] + s["losses"]
        result[src] = {
            "win_rate":   round(s["wins"] / total, 3) if total else 0,
            "avg_pnl":    round(s["total_pnl"] / s["count"], 2) if s["count"] else 0,
            "trade_count": s["count"],
        }
    return dict(sorted(result.items(), key=lambda x: -x[1]["win_rate"]))


# ── 3. Timing patterns ────────────────────────────────────────────────────────

def timing_analysis(enriched_trades: List[Dict], bins: int = 6) -> Dict:
    """
    Bucket trades by reaction lag (minutes between latest preceding news
    and trade execution). Return avg P&L per bucket.
    """
    lag_pnl: List[Tuple[float, float]] = []

    for trade in enriched_trades:
        preceding = trade.get("preceding_news", [])
        if not preceding:
            continue
        try:
            trade_dt = datetime.fromisoformat(trade["timestamp"])
            latest   = max(datetime.fromisoformat(n["timestamp"]) for n in preceding)
            lag_min  = (trade_dt - latest).total_seconds() / 60
            pnl      = trade.get("pnl") or 0.0
            lag_pnl.append((lag_min, pnl))
        except Exception:
            pass

    if not lag_pnl:
        return {}

    lags = np.array([x[0] for x in lag_pnl])
    pnls = np.array([x[1] for x in lag_pnl])

    edges = np.percentile(lags, np.linspace(0, 100, bins + 1))
    buckets = {}
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (lags >= lo) & (lags <= hi)
        if mask.sum() == 0:
            continue
        label = f"{lo:.0f}–{hi:.0f} min"
        buckets[label] = {
            "avg_pnl":    round(float(pnls[mask].mean()), 2),
            "trade_count": int(mask.sum()),
            "win_rate":   round(float((pnls[mask] > 0).mean()), 3),
        }

    best_bucket = max(buckets.items(), key=lambda x: x[1]["avg_pnl"])[0] if buckets else None
    return {"buckets": buckets, "best_lag_window": best_bucket}


# ── 4. Ticker patterns ────────────────────────────────────────────────────────

def ticker_analysis(enriched_trades: List[Dict]) -> Dict[str, Dict]:
    """Per-ticker win-rate, avg P&L, trade count."""
    stats: Dict[str, Dict] = defaultdict(lambda: {
        "wins": 0, "total_pnl": 0.0, "count": 0,
        "buy_pnl": [], "sell_pnl": [],
    })

    for trade in enriched_trades:
        ticker = trade.get("ticker", "UNKNOWN")
        pnl    = trade.get("pnl") or 0.0
        action = trade.get("action", "")
        s = stats[ticker]
        s["count"]     += 1
        s["total_pnl"] += pnl
        if pnl > 0:
            s["wins"] += 1
        if action == "buy":
            s["buy_pnl"].append(pnl)
        else:
            s["sell_pnl"].append(pnl)

    result = {}
    for ticker, s in stats.items():
        result[ticker] = {
            "win_rate":    round(s["wins"] / s["count"], 3) if s["count"] else 0,
            "avg_pnl":     round(s["total_pnl"] / s["count"], 2) if s["count"] else 0,
            "trade_count": s["count"],
            "avg_buy_pnl": round(np.mean(s["buy_pnl"]), 2)  if s["buy_pnl"]  else None,
            "avg_sell_pnl":round(np.mean(s["sell_pnl"]), 2) if s["sell_pnl"] else None,
        }
    return dict(sorted(result.items(), key=lambda x: -x[1]["avg_pnl"]))


# ── 5. Sentiment accuracy ─────────────────────────────────────────────────────

def sentiment_accuracy(enriched_trades: List[Dict]) -> Dict:
    """
    Compare Claude's implied sentiment (buy=bullish, sell=bearish) vs outcome.
    Also reads sentiment field from preceding news if available.
    """
    results = {"buy": {"correct": 0, "total": 0}, "sell": {"correct": 0, "total": 0}}

    for trade in enriched_trades:
        action = trade.get("action", "")
        pnl    = trade.get("pnl") or 0.0
        if action not in ("buy", "sell"):
            continue
        results[action]["total"] += 1
        # Buy is correct if P&L > 0, sell is correct if P&L > 0 (already adjusted)
        if pnl > 0:
            results[action]["correct"] += 1

    summary = {}
    for action, s in results.items():
        summary[action] = {
            "accuracy":    round(s["correct"] / s["total"], 3) if s["total"] else 0,
            "trade_count": s["total"],
        }

    # News sentiment agreement
    agreed = disagreed = 0
    for trade in enriched_trades:
        action = trade.get("action", "")
        for news in trade.get("preceding_news", []):
            sentiment = news.get("sentiment", "")
            if sentiment == "bullish" and action == "buy":
                agreed += 1
            elif sentiment == "bearish" and action == "sell":
                agreed += 1
            elif sentiment in ("bullish", "bearish"):
                disagreed += 1

    total_signals = agreed + disagreed
    summary["news_agreement_rate"] = (
        round(agreed / total_signals, 3) if total_signals else None
    )
    return summary


# ── 6. Time-of-day ───────────────────────────────────────────────────────────

def time_of_day_analysis(enriched_trades: List[Dict]) -> Dict[str, Dict]:
    """Avg P&L and win-rate broken down by hour of day."""
    hourly: Dict[int, Dict] = defaultdict(lambda: {"pnls": [], "wins": 0, "count": 0})

    for trade in enriched_trades:
        try:
            hour = datetime.fromisoformat(trade["timestamp"]).hour
            pnl  = trade.get("pnl") or 0.0
            hourly[hour]["pnls"].append(pnl)
            hourly[hour]["count"] += 1
            if pnl > 0:
                hourly[hour]["wins"] += 1
        except Exception:
            pass

    result = {}
    for hour in sorted(hourly):
        s = hourly[hour]
        result[f"{hour:02d}:00"] = {
            "avg_pnl":    round(float(np.mean(s["pnls"])), 2),
            "win_rate":   round(s["wins"] / s["count"], 3) if s["count"] else 0,
            "trade_count": s["count"],
        }
    return result


# ── Master runner ─────────────────────────────────────────────────────────────

def run_all(enriched_trades: List[Dict]) -> Dict:
    """Run every analysis and return a unified results dict."""
    from research.correlator import split_by_outcome
    profitable, unprofitable = split_by_outcome(enriched_trades)

    return {
        "summary": {
            "total_trades":   len(enriched_trades),
            "profitable":     len(profitable),
            "unprofitable":   len(unprofitable),
            "overall_win_rate": round(len(profitable) / len(enriched_trades), 3)
                                if enriched_trades else 0,
            "total_pnl":      round(sum(t.get("pnl") or 0 for t in enriched_trades), 2),
            "avg_pnl_per_trade": round(
                sum(t.get("pnl") or 0 for t in enriched_trades) / len(enriched_trades), 2
            ) if enriched_trades else 0,
        },
        "keywords":    keyword_analysis(profitable, unprofitable),
        "sources":     source_reliability(enriched_trades),
        "timing":      timing_analysis(enriched_trades),
        "tickers":     ticker_analysis(enriched_trades),
        "sentiment":   sentiment_accuracy(enriched_trades),
        "time_of_day": time_of_day_analysis(enriched_trades),
    }
