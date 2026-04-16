"""
Visualizer — saves charts to research/output/.
All charts use the same dark theme as the main app.
"""
import os
import textwrap
from typing import Dict, List

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

_OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(_OUT_DIR, exist_ok=True)

_BG    = "#1c1c1c"
_FG    = "#dcdcdc"
_GRID  = "#2a2a2a"
_BLUE  = "#429bff"
_GREEN = "#4caf50"
_RED   = "#f44336"
_GOLD  = "#c8a951"


def _setup():
    plt.rcParams.update({
        "figure.facecolor":  _BG,
        "axes.facecolor":    _BG,
        "axes.edgecolor":    _GRID,
        "axes.labelcolor":   _FG,
        "xtick.color":       _FG,
        "ytick.color":       _FG,
        "text.color":        _FG,
        "grid.color":        _GRID,
        "grid.linestyle":    "--",
        "grid.alpha":        0.5,
        "font.family":       "DejaVu Sans",
    })


def _save(name: str) -> str:
    path = os.path.join(_OUT_DIR, f"{name}.png")
    plt.savefig(path, dpi=150, bbox_inches="tight", facecolor=_BG)
    plt.close()
    return path


# ── Individual charts ─────────────────────────────────────────────────────────

def chart_keywords(keywords: Dict) -> str:
    _setup()
    bull = list(keywords.get("bullish_keywords", {}).items())[:12]
    bear = list(keywords.get("bearish_keywords", {}).items())[:12]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    fig.suptitle("Keyword Patterns in News Before Trades", color=_FG, fontsize=13)

    if bull:
        words, scores = zip(*bull)
        ax1.barh(words, scores, color=_GREEN, alpha=0.85)
        ax1.set_title("Words before PROFITABLE trades", color=_GREEN, fontsize=10)
        ax1.set_xlabel("Relative frequency ratio", color=_FG)
        ax1.invert_yaxis()
        ax1.grid(axis="x")

    if bear:
        words, scores = zip(*bear)
        ax2.barh(words, scores, color=_RED, alpha=0.85)
        ax2.set_title("Words before LOSING trades", color=_RED, fontsize=10)
        ax2.set_xlabel("Relative frequency ratio", color=_FG)
        ax2.invert_yaxis()
        ax2.grid(axis="x")

    plt.tight_layout()
    return _save("keywords")


def chart_source_reliability(sources: Dict) -> str:
    _setup()
    if not sources:
        return ""

    names      = list(sources.keys())
    win_rates  = [sources[s]["win_rate"]    for s in names]
    avg_pnls   = [sources[s]["avg_pnl"]     for s in names]
    counts     = [sources[s]["trade_count"] for s in names]

    x = np.arange(len(names))
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    fig.suptitle("News Source Reliability", color=_FG, fontsize=13)

    bars1 = ax1.bar(x, win_rates, color=[_GREEN if w >= 0.5 else _RED for w in win_rates], alpha=0.85)
    ax1.axhline(0.5, color=_GOLD, linestyle="--", linewidth=1, label="50% baseline")
    ax1.set_ylabel("Win Rate", color=_FG)
    ax1.set_ylim(0, 1)
    ax1.grid(axis="y")
    ax1.legend(facecolor=_BG, edgecolor=_GRID)
    for bar, c in zip(bars1, counts):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02,
                 f"n={c}", ha="center", color=_FG, fontsize=8)

    colors2 = [_GREEN if p >= 0 else _RED for p in avg_pnls]
    ax2.bar(x, avg_pnls, color=colors2, alpha=0.85)
    ax2.axhline(0, color=_GRID, linewidth=1)
    ax2.set_ylabel("Avg P&L (€)", color=_FG)
    ax2.set_xticks(x)
    ax2.set_xticklabels([s.upper() for s in names], rotation=20, ha="right")
    ax2.grid(axis="y")

    plt.tight_layout()
    return _save("source_reliability")


def chart_timing(timing: Dict) -> str:
    _setup()
    buckets = timing.get("buckets", {})
    if not buckets:
        return ""

    labels    = list(buckets.keys())
    avg_pnls  = [buckets[l]["avg_pnl"]    for l in labels]
    win_rates = [buckets[l]["win_rate"]    for l in labels]
    counts    = [buckets[l]["trade_count"] for l in labels]
    best      = timing.get("best_lag_window")

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    fig.suptitle("Trade Timing vs News: Reaction Speed Analysis", color=_FG, fontsize=13)

    colors = [_GOLD if l == best else (_GREEN if p >= 0 else _RED)
              for l, p in zip(labels, avg_pnls)]
    ax1.bar(labels, avg_pnls, color=colors, alpha=0.85)
    ax1.axhline(0, color=_GRID, linewidth=1)
    ax1.set_ylabel("Avg P&L (€)", color=_FG)
    ax1.grid(axis="y")
    if best:
        ax1.set_title(f"Best window: {best}", color=_GOLD, fontsize=10)

    ax2.plot(labels, win_rates, color=_BLUE, marker="o", linewidth=2)
    ax2.axhline(0.5, color=_GOLD, linestyle="--", linewidth=1)
    ax2.set_ylabel("Win Rate", color=_FG)
    ax2.set_ylim(0, 1)
    ax2.set_xlabel("Reaction time after news", color=_FG)
    ax2.grid(axis="y")
    for i, (l, c) in enumerate(zip(labels, counts)):
        ax2.annotate(f"n={c}", (i, win_rates[i]), textcoords="offset points",
                     xytext=(0, 8), ha="center", fontsize=8, color=_FG)

    plt.tight_layout()
    return _save("timing")


def chart_tickers(tickers: Dict, top_n: int = 12) -> str:
    _setup()
    items = sorted(tickers.items(), key=lambda x: -abs(x[1]["avg_pnl"]))[:top_n]
    if not items:
        return ""

    names    = [i[0] for i in items]
    avg_pnls = [i[1]["avg_pnl"] for i in items]
    win_rates= [i[1]["win_rate"] for i in items]
    counts   = [i[1]["trade_count"] for i in items]

    fig, ax = plt.subplots(figsize=(12, 5))
    fig.suptitle("Per-Ticker Performance", color=_FG, fontsize=13)

    x      = np.arange(len(names))
    width  = 0.4
    colors = [_GREEN if p >= 0 else _RED for p in avg_pnls]

    bars = ax.bar(x, avg_pnls, width, color=colors, alpha=0.85, label="Avg P&L")
    ax2  = ax.twinx()
    ax2.plot(x, win_rates, color=_BLUE, marker="o", linewidth=2, label="Win Rate")
    ax2.axhline(0.5, color=_GOLD, linestyle="--", linewidth=1)
    ax2.set_ylim(0, 1)
    ax2.set_ylabel("Win Rate", color=_BLUE)
    ax2.tick_params(axis="y", colors=_BLUE)

    ax.set_ylabel("Avg P&L (€)", color=_FG)
    ax.set_xticks(x)
    ax.set_xticklabels(names)
    ax.axhline(0, color=_GRID, linewidth=1)
    ax.grid(axis="y", alpha=0.3)

    for bar, c in zip(bars, counts):
        ax.text(bar.get_x() + bar.get_width()/2,
                bar.get_height() + (0.05 if bar.get_height() >= 0 else -0.15),
                f"n={c}", ha="center", color=_FG, fontsize=8)

    plt.tight_layout()
    return _save("tickers")


def chart_time_of_day(tod: Dict) -> str:
    _setup()
    if not tod:
        return ""

    hours     = list(tod.keys())
    avg_pnls  = [tod[h]["avg_pnl"]    for h in hours]
    win_rates = [tod[h]["win_rate"]    for h in hours]
    counts    = [tod[h]["trade_count"] for h in hours]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 6), sharex=True)
    fig.suptitle("Time-of-Day Trading Performance", color=_FG, fontsize=13)

    colors = [_GREEN if p >= 0 else _RED for p in avg_pnls]
    ax1.bar(hours, avg_pnls, color=colors, alpha=0.85)
    ax1.axhline(0, color=_GRID, linewidth=1)
    ax1.set_ylabel("Avg P&L (€)", color=_FG)
    ax1.grid(axis="y")

    ax2.bar(hours, win_rates, color=_BLUE, alpha=0.7)
    ax2.axhline(0.5, color=_GOLD, linestyle="--", linewidth=1)
    ax2.set_ylabel("Win Rate", color=_FG)
    ax2.set_xlabel("Hour (UTC)", color=_FG)
    ax2.set_ylim(0, 1)
    ax2.grid(axis="y")

    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    return _save("time_of_day")


def chart_pnl_curve(trades: List[Dict]) -> str:
    """Cumulative P&L curve over time."""
    _setup()
    trades_sorted = sorted(trades, key=lambda t: t.get("timestamp", ""))
    pnls = [t.get("pnl") or 0.0 for t in trades_sorted]
    if not pnls:
        return ""

    cum_pnl = np.cumsum(pnls)

    fig, ax = plt.subplots(figsize=(12, 4))
    fig.suptitle("Cumulative P&L Over Time", color=_FG, fontsize=13)

    color = _GREEN if cum_pnl[-1] >= 0 else _RED
    ax.plot(cum_pnl, color=color, linewidth=2)
    ax.fill_between(range(len(cum_pnl)), cum_pnl, 0,
                    alpha=0.15, color=color)
    ax.axhline(0, color=_GRID, linewidth=1)
    ax.set_xlabel("Trade #", color=_FG)
    ax.set_ylabel("Cumulative P&L (€)", color=_FG)
    ax.grid()

    final = cum_pnl[-1]
    ax.annotate(
        f"Final: €{final:+.2f}",
        xy=(len(cum_pnl) - 1, final),
        xytext=(-60, 10), textcoords="offset points",
        color=color, fontsize=10, fontweight="bold",
    )
    plt.tight_layout()
    return _save("pnl_curve")


# ── Master chart runner ───────────────────────────────────────────────────────

def generate_all(results: Dict, enriched_trades: List[Dict]) -> List[str]:
    saved = []
    saved.append(chart_pnl_curve(enriched_trades))
    saved.append(chart_keywords(results.get("keywords", {})))
    saved.append(chart_source_reliability(results.get("sources", {})))
    saved.append(chart_timing(results.get("timing", {})))
    saved.append(chart_tickers(results.get("tickers", {})))
    saved.append(chart_time_of_day(results.get("time_of_day", {})))
    return [p for p in saved if p]
