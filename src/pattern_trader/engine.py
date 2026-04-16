"""
Pattern Trader Engine — QThread that fetches IBKR bars on a timer,
runs the selected strategy, and emits signals to the UI.
"""
import threading
from datetime import datetime
from typing import Optional, List, Dict

import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal, QObject

from src.pattern_trader.indicators import (
    calc_rsi, calc_ema, calc_macd, calc_bollinger,
    find_support_resistance, detect_cycle, trend_direction,
)
from src.pattern_trader.strategy import get_strategy

# Timeframe presets
TIMEFRAMES = {
    "Intraday": {"bar_size": "5 mins",  "duration": "5 D",  "refresh": 30},
    "Swing":    {"bar_size": "1 hour",  "duration": "1 M",  "refresh": 300},
}


class PatternSignals(QObject):
    signal_generated = pyqtSignal(dict)   # actionable trade signal
    chart_updated    = pyqtSignal(dict)   # full indicator data for chart
    stats_updated    = pyqtSignal(dict)   # compact stats for the panel
    status           = pyqtSignal(str)
    error            = pyqtSignal(str)


class PatternTraderEngine(QThread):

    def __init__(self, ibkr_client):
        super().__init__()
        self.signals    = PatternSignals()
        self._ibkr      = ibkr_client
        self._stop_evt  = threading.Event()

        # Configurable (set via configure() before start_trading())
        self.ticker          = ""
        self.timeframe       = "Intraday"
        self.strategy_name   = "Mean Reversion"
        self.entry_threshold = 0.02
        self.stop_loss       = 0.015
        self.take_profit     = 0.03
        self.qty_per_trade   = 10

    # ── Public API ────────────────────────────────────────────────────────────

    def configure(self, ticker: str, timeframe: str, strategy: str,
                  entry_threshold: float, stop_loss: float,
                  take_profit: float, qty: int):
        self.ticker          = ticker.upper()
        self.timeframe       = timeframe
        self.strategy_name   = strategy
        self.entry_threshold = entry_threshold
        self.stop_loss       = stop_loss
        self.take_profit     = take_profit
        self.qty_per_trade   = qty

    def start_trading(self):
        self._stop_evt.clear()
        if not self.isRunning():
            self.start()

    def stop_trading(self):
        self._stop_evt.set()

    # ── QThread run ───────────────────────────────────────────────────────────

    def run(self):
        tf = TIMEFRAMES.get(self.timeframe, TIMEFRAMES["Intraday"])
        self.signals.status.emit(
            f"Started: {self.ticker} | {self.timeframe} | {self.strategy_name}"
        )

        while not self._stop_evt.is_set():
            try:
                self._tick(tf)
            except Exception as e:
                self.signals.error.emit(f"Engine error: {e}")

            self._stop_evt.wait(tf["refresh"])   # interruptible sleep

        self.signals.status.emit("Pattern Trader stopped.")

    # ── Internal tick ─────────────────────────────────────────────────────────

    def _tick(self, tf: dict):
        if not self._ibkr or not self._ibkr.is_connected:
            self.signals.error.emit("IBKR not connected.")
            return

        bars = self._ibkr.get_historical_bars(
            ticker   = self.ticker,
            bar_size = tf["bar_size"],
            duration = tf["duration"],
        )
        if not bars:
            self.signals.error.emit(f"No data returned for {self.ticker}.")
            return

        closes  = np.array([b["close"] for b in bars])
        highs   = np.array([b["high"]  for b in bars])
        lows    = np.array([b["low"]   for b in bars])

        # Indicators
        rsi_arr             = calc_rsi(closes)
        ema20               = calc_ema(closes, 20)
        ema50               = calc_ema(closes, 50)
        upper_bb, mid_bb, lower_bb = calc_bollinger(closes)
        macd_line, sig_line, hist  = calc_macd(closes)
        supports, resistances      = find_support_resistance(highs, lows, closes)
        cycle = detect_cycle(closes)
        trend = trend_direction(closes)

        current = float(closes[-1])
        cur_rsi = float(rsi_arr[-1])

        # Strategy signal
        strategy = get_strategy(
            self.strategy_name,
            entry_threshold = self.entry_threshold,
            stop_loss       = self.stop_loss,
            take_profit     = self.take_profit,
        )
        result = strategy.generate_signal(bars)

        # Emit stats for the info panel
        self.signals.stats_updated.emit({
            "ticker":      self.ticker,
            "price":       current,
            "rsi":         cur_rsi,
            "trend":       trend,
            "cycle_bars":  cycle,
            "support":     supports[0]    if supports    else None,
            "resistance":  resistances[0] if resistances else None,
            "supports":    supports,
            "resistances": resistances,
        })

        # Emit full data for chart rendering
        self.signals.chart_updated.emit({
            "bars":        bars,
            "ema20":       ema20.tolist(),
            "ema50":       ema50.tolist(),
            "upper_bb":    upper_bb.tolist(),
            "mid_bb":      mid_bb.tolist(),
            "lower_bb":    lower_bb.tolist(),
            "rsi":         rsi_arr.tolist(),
            "macd":        macd_line.tolist(),
            "signal_line": sig_line.tolist(),
            "histogram":   hist.tolist(),
            "supports":    supports,
            "resistances": resistances,
            "last_signal": result,
        })

        # Emit trade signal if actionable
        ts = datetime.now().strftime("%H:%M:%S")
        if result["signal"] != "hold":
            self.signals.signal_generated.emit({
                **result,
                "ticker":    self.ticker,
                "quantity":  self.qty_per_trade,
                "price":     current,
                "strategy":  self.strategy_name,
                "timestamp": datetime.now().isoformat(),
            })
            self.signals.status.emit(
                f"[{ts}] {result['signal'].upper()} — {result['reason']}"
            )
        else:
            self.signals.status.emit(f"[{ts}] {result['reason']}")
