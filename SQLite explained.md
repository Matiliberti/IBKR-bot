1. Research Side Project — Summary

  Here is the artifact:

  ---
  IBKR Bot — Research & Learning Module

  Purpose

  A standalone analysis pipeline that learns from the bot's
  trading history by correlating executed trades with news
  headlines. It identifies which news sources, keywords, timing
  patterns, and tickers historically produce the best outcomes —
  and distills those findings into a patterns.json file that can
  later be injected into Claude's trading prompt.

  ---
  Architecture

  research/
  ├── data_loader.py       # Load trades+news from DB, or
  generate synthetic data
  ├── correlator.py        # Match trades to preceding news
  within a time window
  ├── pattern_analyzer.py  # 6 analysis modules (TF-IDF, source
  reliability, etc.)
  ├── visualizer.py        # 6 dark-theme matplotlib charts →
  research/output/
  ├── learner.py           # Distill results → patterns.json +
  prompt fragment
  ├── run_analysis.py      # CLI entry point
  └── output/              # Generated PNG charts
      ├── pnl_curve.png
      ├── keywords.png
      ├── source_reliability.png
      ├── timing.png
      ├── tickers.png
      └── time_of_day.png

  ---
  Data Flow

  DB trades + news
         │
         ▼
    correlator.py
    (match each trade to news published within N minutes before
  it)
         │
         ▼
    pattern_analyzer.py
    ┌─────────────────────────────────────────────┐
    │ 1. Keyword analysis   (TF-IDF ratio)        │
    │ 2. Source reliability (win-rate per source) │
    │ 3. Timing analysis    (lag-to-trade buckets)│
    │ 4. Ticker analysis    (per-ticker P&L/WR)   │
    │ 5. Sentiment accuracy (Claude's calls)      │
    │ 6. Time-of-day        (hourly performance)  │
    └─────────────────────────────────────────────┘
         │
         ├──▶ visualizer.py  →  6 PNG charts
         │
         └──▶ learner.py     →  patterns.json
                                   ├── reliable/unreliable
  sources
                                   ├── strong bullish/bearish
  keywords
                                   ├── best reaction timing
  window
                                   ├── strong/weak tickers
                                   ├── best trading hours
                                   └── prompt_injection  ← ready
  for Claude

  ---
  What It Learns

  ┌────────────────┬─────────────────────────────────────────────
  ──┬───────────────┐
  │    Analysis    │                 What it finds
    │   Threshold   │
  ├────────────────┼─────────────────────────────────────────────
  ──┼───────────────┤
  │ Source         │ Which news sources (WSJ, Reuters, CNBC…)
    │ win rate >    │
  │ reliability    │ preceded winning trades
    │ 55%           │
  ├────────────────┼─────────────────────────────────────────────
  ──┼───────────────┤
  │ Bullish        │ Words appearing disproportionately before
    │ ratio > 2.0x  │
  │ keywords       │ profitable trades
    │               │
  ├────────────────┼─────────────────────────────────────────────
  ──┼───────────────┤
  │ Bearish        │ Words appearing disproportionately before
    │ ratio > 2.0x  │
  │ keywords       │ losing trades
    │               │
  ├────────────────┼─────────────────────────────────────────────
  ──┼───────────────┤
  │ Timing         │ Optimal lag between news and trade execution
    │ max avg P&L   │
  │                │ (e.g. "1–10 min best")
    │ bucket        │
  ├────────────────┼─────────────────────────────────────────────
  ──┼───────────────┤
  │ Ticker         │ Which stocks trade well vs. should be
  avoided │ WR > 60% / <  │
  │ performance    │
    │ 40%           │
  ├────────────────┼─────────────────────────────────────────────
  ──┼───────────────┤
  │ Best hours     │ UTC hours with highest win rate
    │ WR > 60%, n ≥ │
  │                │
    │  3            │
  └────────────────┴─────────────────────────────────────────────
  ──┴───────────────┘

  ---
  Output: patterns.json

  {
    "meta": {
      "updated_at": "2025-...",
      "trade_count": 120,
      "overall_win_rate": 0.583,
      "data_confidence": 1.0,
      "note": "High confidence patterns"
    },
    "sources": {
      "reliable":   { "wsj": 0.61, "cnbc": 0.62 },
      "unreliable": { "yahoo_finance": 0.44 }
    },
    "keywords": {
      "bullish": ["earnings", "beat", "upgrade", "growth", ...],
      "bearish": ["downgrade", "miss", "recall", "lawsuit", ...]
    },
    "timing": {
      "best_reaction_window_minutes": "1–10 min"
    },
    "tickers": {
      "strong": { "META": 0.92, "AAPL": 0.86 },
      "avoid":  { "INTC": 0.33 }
    },
    "hours": { "good_hours": ["09:00", "10:00", "14:00"] },
    "prompt_injection": "# Learned patterns (confidence:
  100%)\nHistorically reliable..."
  }

  ---
  CLI Usage

  # Auto-detect (real data if >= 5 trades, else synthetic)
  python research/run_analysis.py

  # Force 120 synthetic trades for testing
  python research/run_analysis.py --synth --trades 120

  # Use real DB data only
  python research/run_analysis.py --real

  # Adjust news correlation window
  python research/run_analysis.py --real --window 60

  # Skip chart generation
  python research/run_analysis.py --synth --no-charts

  ---
  Integration Path (when ready)

  When there are enough real trades (suggested: 50+), the
  prompt_injection field from patterns.json can be prepended to
  Claude's trading prompt in src/ai_analyst.py:

  from research.learner import load_patterns

  patterns = load_patterns()
  injection = patterns.get("prompt_injection", "")
  # Prepend injection to the system prompt

  This will bias Claude toward historically proven signals and
  away from patterns that have consistently led to losses —
  without changing any trading logic.

  ---
  Confidence System

  The module tracks data confidence as min(1.0, n_trades / 100):

  ┌────────┬────────────┬────────────────────────────────────┐
  │ Trades │ Confidence │                Note                │
  ├────────┼────────────┼────────────────────────────────────┤
  │ < 20   │ < 20%      │ Insufficient — patterns suppressed │
  ├────────┼────────────┼────────────────────────────────────┤
  │ 20–29  │ 20–29%     │ Low confidence                     │
  ├────────┼────────────┼────────────────────────────────────┤
  │ 30–69  │ 30–69%     │ Moderate confidence                │
  ├────────┼────────────┼────────────────────────────────────┤
  │ 70–99  │ 70–99%     │ Moderate–high                      │
  ├────────┼────────────┼────────────────────────────────────┤
  │ 100+   │ 100%       │ Full confidence                    │
  └────────┴────────────┴────────────────────────────────────┘