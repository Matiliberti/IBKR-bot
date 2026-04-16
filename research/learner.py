"""
Learner — distills pattern analysis results into patterns.json.

This file is the "memory" of what the bot has learned.
Future integration: load patterns.json and inject into Claude's prompt
to bias it toward known-good signals and away from known-bad ones.
"""
import json
import os
from datetime import datetime
from typing import Dict, List

_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "patterns.json")


def distill(results: Dict, enriched_trades: List[Dict]) -> Dict:
    """
    Extract actionable rules from analysis results.
    Returns a patterns dict and saves it to patterns.json.
    """
    summary  = results.get("summary", {})
    sources  = results.get("sources", {})
    timing   = results.get("timing", {})
    tickers  = results.get("tickers", {})
    keywords = results.get("keywords", {})
    tod      = results.get("time_of_day", {})

    # Reliable sources (win_rate > 55%)
    reliable_sources = {
        src: data["win_rate"]
        for src, data in sources.items()
        if data["win_rate"] > 0.55 and data["trade_count"] >= 3
    }

    # Unreliable sources (win_rate < 45%)
    unreliable_sources = {
        src: data["win_rate"]
        for src, data in sources.items()
        if data["win_rate"] < 0.45 and data["trade_count"] >= 3
    }

    # Top bullish/bearish keywords (ratio > 2.0)
    strong_bullish = [
        w for w, r in keywords.get("bullish_keywords", {}).items() if r > 2.0
    ]
    strong_bearish = [
        w for w, r in keywords.get("bearish_keywords", {}).items() if r > 2.0
    ]

    # Best reaction window
    best_window = timing.get("best_lag_window")

    # Best tickers (win_rate > 60%, min 3 trades)
    strong_tickers = {
        t: data["win_rate"]
        for t, data in tickers.items()
        if data["win_rate"] > 0.60 and data["trade_count"] >= 3
    }

    # Avoid tickers (win_rate < 40%, min 3 trades)
    weak_tickers = {
        t: data["win_rate"]
        for t, data in tickers.items()
        if data["win_rate"] < 0.40 and data["trade_count"] >= 3
    }

    # Best trading hours (win_rate > 60%)
    good_hours = [
        h for h, data in tod.items()
        if data["win_rate"] > 0.60 and data["trade_count"] >= 3
    ]

    # Build confidence score for the patterns (based on data volume)
    n_trades = summary.get("total_trades", 0)
    confidence = min(1.0, n_trades / 100)  # Full confidence at 100 trades

    patterns = {
        "meta": {
            "updated_at":      datetime.now().isoformat(),
            "trade_count":     n_trades,
            "overall_win_rate": summary.get("overall_win_rate", 0),
            "total_pnl":       summary.get("total_pnl", 0),
            "data_confidence": round(confidence, 2),
            "note": (
                "Low confidence — need more trades for reliable patterns"
                if confidence < 0.3
                else "Moderate confidence" if confidence < 0.7
                else "High confidence patterns"
            ),
        },
        "sources": {
            "reliable":   reliable_sources,
            "unreliable": unreliable_sources,
        },
        "keywords": {
            "bullish": strong_bullish[:15],
            "bearish": strong_bearish[:15],
        },
        "timing": {
            "best_reaction_window_minutes": best_window,
            "all_buckets": timing.get("buckets", {}),
        },
        "tickers": {
            "strong": strong_tickers,
            "avoid":  weak_tickers,
        },
        "hours": {
            "good_hours": good_hours,
        },
        # Ready-to-inject prompt fragment for Claude
        "prompt_injection": _build_prompt_fragment(
            reliable_sources, unreliable_sources,
            strong_bullish, strong_bearish,
            strong_tickers, weak_tickers,
            best_window, good_hours, confidence,
        ),
    }

    with open(_OUT, "w") as f:
        json.dump(patterns, f, indent=2)

    return patterns


def _build_prompt_fragment(
    reliable_src, unreliable_src,
    bull_kw, bear_kw,
    strong_t, weak_t,
    best_window, good_hours, confidence,
) -> str:
    """
    Build a text block that can be prepended to Claude's trading prompt
    once there's enough data. This teaches Claude what the bot has learned.
    """
    if confidence < 0.2:
        return "# Learned patterns: insufficient data yet (need more trades)"

    lines = [f"# Learned patterns (confidence: {confidence:.0%})\n"]

    if reliable_src:
        lines.append(
            "Historically reliable news sources: "
            + ", ".join(f"{s} ({v:.0%} win rate)" for s, v in reliable_src.items())
        )
    if unreliable_src:
        lines.append(
            "Historically unreliable sources (be skeptical): "
            + ", ".join(f"{s} ({v:.0%} win rate)" for s, v in unreliable_src.items())
        )
    if bull_kw:
        lines.append(
            "Keywords historically preceding profitable trades: "
            + ", ".join(bull_kw[:8])
        )
    if bear_kw:
        lines.append(
            "Keywords historically preceding losing trades: "
            + ", ".join(bear_kw[:8])
        )
    if strong_t:
        lines.append(
            "Tickers with strong historical performance: "
            + ", ".join(f"{t} ({v:.0%})" for t, v in strong_t.items())
        )
    if weak_t:
        lines.append(
            "Tickers to avoid (poor historical performance): "
            + ", ".join(weak_t.keys())
        )
    if best_window:
        lines.append(f"Optimal trade reaction window after news: {best_window}")
    if good_hours:
        lines.append(f"Best trading hours (UTC): {', '.join(good_hours)}")

    return "\n".join(lines)


def load_patterns() -> Dict:
    """Load previously saved patterns. Returns empty dict if none exist."""
    if not os.path.exists(_OUT):
        return {}
    with open(_OUT) as f:
        return json.load(f)
