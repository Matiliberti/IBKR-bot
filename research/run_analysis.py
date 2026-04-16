"""
Run the full research pipeline.

Usage:
    python research/run_analysis.py            # auto: real data if >= 5 trades, else synthetic
    python research/run_analysis.py --real     # force real data only
    python research/run_analysis.py --synth    # force synthetic data
    python research/run_analysis.py --synth --trades 200
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from research.data_loader      import (load_trades, load_news,
                                        generate_synthetic_data, has_real_data)
from research.correlator        import correlate
from research.pattern_analyzer  import run_all
from research.visualizer        import generate_all
from research.learner           import distill, load_patterns


def print_section(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)


def print_report(results: dict, patterns: dict):
    s = results["summary"]
    print_section("SUMMARY")
    print(f"  Total trades      : {s['total_trades']}")
    print(f"  Profitable        : {s['profitable']}  ({s['overall_win_rate']:.0%})")
    print(f"  Unprofitable      : {s['unprofitable']}")
    print(f"  Total P&L         : EUR {s['total_pnl']:+.2f}")
    print(f"  Avg P&L per trade : EUR {s['avg_pnl_per_trade']:+.2f}")

    print_section("SOURCE RELIABILITY")
    for src, data in results["sources"].items():
        bar  = "#" * int(data["win_rate"] * 20)
        flag = " *" if data["win_rate"] > 0.55 else (" x" if data["win_rate"] < 0.45 else "")
        print(f"  {src:<15} {bar:<20} {data['win_rate']:.0%}  avg EUR {data['avg_pnl']:+.2f}  n={data['trade_count']}{flag}")

    print_section("TOP BULLISH KEYWORDS (before profitable trades)")
    kw = results["keywords"].get("bullish_keywords", {})
    for word, ratio in list(kw.items())[:10]:
        print(f"  {word:<20} ratio {ratio:.2f}x")

    print_section("TOP BEARISH KEYWORDS (before losing trades)")
    kw = results["keywords"].get("bearish_keywords", {})
    for word, ratio in list(kw.items())[:10]:
        print(f"  {word:<20} ratio {ratio:.2f}x")

    print_section("TIMING ANALYSIS")
    timing = results.get("timing", {})
    best   = timing.get("best_lag_window")
    for label, data in timing.get("buckets", {}).items():
        flag = " <- BEST" if label == best else ""
        print(f"  {label:<15} avg EUR {data['avg_pnl']:+.2f}  win {data['win_rate']:.0%}  n={data['trade_count']}{flag}")

    print_section("TICKER PERFORMANCE (top 10)")
    for ticker, data in list(results["tickers"].items())[:10]:
        bar = "#" * int(data["win_rate"] * 20)
        print(f"  {ticker:<6} {bar:<20} {data['win_rate']:.0%}  avg EUR {data['avg_pnl']:+.2f}  n={data['trade_count']}")

    print_section("SENTIMENT ACCURACY")
    sent = results.get("sentiment", {})
    for action in ("buy", "sell"):
        if action in sent:
            d = sent[action]
            print(f"  {action.upper():<5}  accuracy {d['accuracy']:.0%}  ({d['trade_count']} trades)")
    if sent.get("news_agreement_rate") is not None:
        print(f"  News sentiment agreed with action: {sent['news_agreement_rate']:.0%}")

    print_section("TIME OF DAY")
    for hour, data in list(results["time_of_day"].items()):
        if data["trade_count"] == 0:
            continue
        bar = "#" * int(data["win_rate"] * 15)
        print(f"  {hour}  {bar:<15} {data['win_rate']:.0%}  avg EUR {data['avg_pnl']:+.2f}  n={data['trade_count']}")

    print_section("LEARNED PATTERNS — CONFIDENCE: "
                  f"{patterns['meta']['data_confidence']:.0%}")
    print(f"  {patterns['meta']['note']}")
    print()
    print(patterns.get("prompt_injection", ""))


def main():
    parser = argparse.ArgumentParser(description="IBKR AI Trader — Research Pipeline")
    parser.add_argument("--real",   action="store_true", help="Use real DB data only")
    parser.add_argument("--synth",  action="store_true", help="Use synthetic data")
    parser.add_argument("--trades", type=int, default=80, help="Synthetic trade count")
    parser.add_argument("--window", type=int, default=90,
                        help="News correlation window in minutes (default 90)")
    parser.add_argument("--no-charts", action="store_true", help="Skip chart generation")
    args = parser.parse_args()

    # ── Pick data source ──────────────────────────────────────────────────────
    use_synth = args.synth or (not args.real and not has_real_data())

    if use_synth:
        print(f"[Research] Using SYNTHETIC data ({args.trades} trades) "
              f"— run with --real once you have enough live trades.")
        trades, news = generate_synthetic_data(n_trades=args.trades)
    else:
        print("[Research] Loading REAL data from DB…")
        trades = load_trades()
        news   = load_news()
        print(f"[Research] {len(trades)} trades, {len(news)} news items loaded.")

    if not trades:
        print("[Research] No trades found. Run --synth to test with generated data.")
        return

    # ── Correlate ─────────────────────────────────────────────────────────────
    print(f"[Research] Correlating trades to news (window: {args.window} min)…")
    enriched = correlate(trades, news, window_minutes=args.window)
    covered  = sum(1 for t in enriched if t["news_count"] > 0)
    print(f"[Research] {covered}/{len(enriched)} trades have preceding news.")

    # ── Analyse ───────────────────────────────────────────────────────────────
    print("[Research] Running pattern analysis…")
    results = run_all(enriched)

    # ── Save patterns ─────────────────────────────────────────────────────────
    patterns = distill(results, enriched)
    print(f"[Research] Patterns saved -> research/patterns.json")

    # ── Charts ────────────────────────────────────────────────────────────────
    if not args.no_charts:
        print("[Research] Generating charts…")
        saved = generate_all(results, enriched)
        for p in saved:
            print(f"           {p}")

    # ── Print report ──────────────────────────────────────────────────────────
    print_report(results, patterns)
    print(f"\n[Research] Done. Charts saved to research/output/")


if __name__ == "__main__":
    main()
