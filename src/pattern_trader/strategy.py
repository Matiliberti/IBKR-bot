"""
Trading strategies for the Pattern Trader.

Each strategy receives a list of OHLCV bar dicts and returns:
  {
    "signal":     "buy" | "sell" | "hold",
    "confidence": 0.0 – 1.0,
    "reason":     str,
    "rsi":        float,
    "support":    float | None,
    "resistance": float | None,
  }

Signal is fired only when at least 2 out of 3 confirmation filters agree.
"""
import numpy as np
from typing import Dict, List

from src.pattern_trader.indicators import (
    calc_rsi, calc_ema, calc_macd, calc_bollinger,
    find_support_resistance, trend_direction,
)

BUY  = "buy"
SELL = "sell"
HOLD = "hold"

_HOLD = lambda reason, rsi, sup, res: {
    "signal": HOLD, "confidence": 0.0,
    "reason": reason, "rsi": rsi,
    "support": sup, "resistance": res,
}


# ── Mean Reversion ────────────────────────────────────────────────────────────

class MeanReversionStrategy:
    """
    Buy near support + RSI oversold + price below lower Bollinger Band (2 of 3).
    Sell near resistance + RSI overbought + price above upper Bollinger Band.
    Best for sideways/ranging stocks.
    """

    def __init__(self, entry_threshold=0.02, stop_loss=0.015, take_profit=0.03):
        self.entry_threshold = entry_threshold
        self.stop_loss       = stop_loss
        self.take_profit     = take_profit

    def generate_signal(self, bars: List[Dict]) -> Dict:
        if len(bars) < 30:
            return _HOLD("Insufficient data (need 30+ bars)", 50, None, None)

        closes = np.array([b["close"] for b in bars])
        highs  = np.array([b["high"]  for b in bars])
        lows   = np.array([b["low"]   for b in bars])

        current = closes[-1]
        rsi_arr = calc_rsi(closes)
        cur_rsi = float(rsi_arr[-1])

        upper_bb, _, lower_bb = calc_bollinger(closes)
        supports, resistances = find_support_resistance(highs, lows, closes)

        sup = min(supports,    key=lambda x: abs(x - current)) if supports    else current * 0.97
        res = min(resistances, key=lambda x: abs(x - current)) if resistances else current * 1.03

        near_sup  = (current - sup) / current < self.entry_threshold
        near_res  = (res - current) / current < self.entry_threshold
        rsi_os    = cur_rsi < 32
        rsi_ob    = cur_rsi > 68
        below_bb  = current < lower_bb[-1]
        above_bb  = current > upper_bb[-1]

        buy_hits  = sum([near_sup, rsi_os, below_bb])
        sell_hits = sum([near_res, rsi_ob, above_bb])

        if buy_hits >= 2:
            return {
                "signal": BUY, "confidence": round(buy_hits / 3, 2),
                "reason": f"Near support {sup:.2f} | RSI={cur_rsi:.0f} | BB={'below' if below_bb else 'mid'}",
                "rsi": cur_rsi, "support": sup, "resistance": res,
            }
        if sell_hits >= 2:
            return {
                "signal": SELL, "confidence": round(sell_hits / 3, 2),
                "reason": f"Near resistance {res:.2f} | RSI={cur_rsi:.0f} | BB={'above' if above_bb else 'mid'}",
                "rsi": cur_rsi, "support": sup, "resistance": res,
            }

        return _HOLD(
            f"Waiting: RSI={cur_rsi:.0f} | dist_sup={((current-sup)/current*100):.1f}% | "
            f"dist_res={((res-current)/current*100):.1f}%",
            cur_rsi, sup, res,
        )


# ── Trend Following ───────────────────────────────────────────────────────────

class TrendFollowingStrategy:
    """
    Buy on EMA20 pullback in confirmed uptrend (EMA20>EMA50 + MACD bullish).
    Sell on EMA20 pullback in confirmed downtrend.
    Best for trending stocks.
    """

    def __init__(self, entry_threshold=0.02, stop_loss=0.015, take_profit=0.03):
        self.entry_threshold = entry_threshold
        self.stop_loss       = stop_loss
        self.take_profit     = take_profit

    def generate_signal(self, bars: List[Dict]) -> Dict:
        if len(bars) < 50:
            return _HOLD("Insufficient data (need 50+ bars)", 50, None, None)

        closes = np.array([b["close"] for b in bars])
        highs  = np.array([b["high"]  for b in bars])
        lows   = np.array([b["low"]   for b in bars])

        current = closes[-1]
        rsi_arr = calc_rsi(closes)
        cur_rsi = float(rsi_arr[-1])
        ema20   = calc_ema(closes, 20)
        ema50   = calc_ema(closes, 50)
        macd_l, sig_l, hist = calc_macd(closes)
        trend   = trend_direction(closes)

        supports, resistances = find_support_resistance(highs, lows, closes)
        sup = min(supports,    key=lambda x: abs(x - current)) if supports    else current * 0.97
        res = min(resistances, key=lambda x: abs(x - current)) if resistances else current * 1.03

        ema_bull   = ema20[-1] > ema50[-1]
        ema_bear   = ema20[-1] < ema50[-1]
        macd_bull  = macd_l[-1] > sig_l[-1]
        macd_bear  = macd_l[-1] < sig_l[-1]
        below_ema  = current < ema20[-1]   # pullback
        above_ema  = current > ema20[-1]   # pullback in downtrend
        rsi_ok_buy = cur_rsi < 55
        rsi_ok_sel = cur_rsi > 45

        buy_hits  = sum([ema_bull, macd_bull, below_ema and rsi_ok_buy])
        sell_hits = sum([ema_bear, macd_bear, above_ema and rsi_ok_sel])

        if buy_hits >= 2 and trend != "downtrend":
            return {
                "signal": BUY, "confidence": round(buy_hits / 3, 2),
                "reason": f"Trend pullback buy | EMA20={ema20[-1]:.2f} | MACD={'bull' if macd_bull else 'bear'} | RSI={cur_rsi:.0f}",
                "rsi": cur_rsi, "support": sup, "resistance": res,
            }
        if sell_hits >= 2 and trend != "uptrend":
            return {
                "signal": SELL, "confidence": round(sell_hits / 3, 2),
                "reason": f"Trend pullback sell | EMA20={ema20[-1]:.2f} | MACD={'bear' if macd_bear else 'bull'} | RSI={cur_rsi:.0f}",
                "rsi": cur_rsi, "support": sup, "resistance": res,
            }

        return _HOLD(
            f"Trend={trend} | EMA{'bull' if ema_bull else 'bear'} | RSI={cur_rsi:.0f}",
            cur_rsi, sup, res,
        )


# ── Breakout ──────────────────────────────────────────────────────────────────

class BreakoutStrategy:
    """
    Buy when price closes above resistance with a volume surge (1.3x avg).
    Sell when price closes below support with a volume surge.
    Best for volatile or catalyst-driven stocks.
    """

    def __init__(self, entry_threshold=0.02, stop_loss=0.015, take_profit=0.03):
        self.entry_threshold = entry_threshold
        self.stop_loss       = stop_loss
        self.take_profit     = take_profit

    def generate_signal(self, bars: List[Dict]) -> Dict:
        if len(bars) < 20:
            return _HOLD("Insufficient data (need 20+ bars)", 50, None, None)

        closes  = np.array([b["close"]          for b in bars])
        highs   = np.array([b["high"]           for b in bars])
        lows    = np.array([b["low"]            for b in bars])
        volumes = np.array([b.get("volume", 1)  for b in bars], dtype=float)

        current    = closes[-1]
        cur_vol    = volumes[-1]
        avg_vol    = volumes[-20:].mean()
        rsi_arr    = calc_rsi(closes)
        cur_rsi    = float(rsi_arr[-1])
        vol_ratio  = cur_vol / avg_vol if avg_vol > 0 else 1.0

        supports, resistances = find_support_resistance(highs, lows, closes)
        sup = min(supports,    key=lambda x: abs(x - current)) if supports    else current * 0.98
        res = min(resistances, key=lambda x: abs(x - current)) if resistances else current * 1.02

        vol_surge     = vol_ratio > 1.3
        broke_res     = current > res * (1 + self.entry_threshold * 0.4)
        broke_sup     = current < sup * (1 - self.entry_threshold * 0.4)
        rsi_confirms_buy  = cur_rsi > 50
        rsi_confirms_sell = cur_rsi < 50

        buy_hits  = sum([broke_res, vol_surge, rsi_confirms_buy])
        sell_hits = sum([broke_sup, vol_surge, rsi_confirms_sell])

        if buy_hits >= 2:
            return {
                "signal": BUY, "confidence": round(buy_hits / 3, 2),
                "reason": f"Breakout above {res:.2f} | vol={vol_ratio:.1f}x avg | RSI={cur_rsi:.0f}",
                "rsi": cur_rsi, "support": sup, "resistance": res,
            }
        if sell_hits >= 2:
            return {
                "signal": SELL, "confidence": round(sell_hits / 3, 2),
                "reason": f"Breakdown below {sup:.2f} | vol={vol_ratio:.1f}x avg | RSI={cur_rsi:.0f}",
                "rsi": cur_rsi, "support": sup, "resistance": res,
            }

        return _HOLD(
            f"No breakout | res={res:.2f} (+{((res-current)/current*100):.1f}%) | "
            f"vol={vol_ratio:.1f}x | RSI={cur_rsi:.0f}",
            cur_rsi, sup, res,
        )


# ── Factory ───────────────────────────────────────────────────────────────────

STRATEGIES = {
    "Mean Reversion":  MeanReversionStrategy,
    "Trend Following": TrendFollowingStrategy,
    "Breakout":        BreakoutStrategy,
}


def get_strategy(name: str, **kwargs):
    cls = STRATEGIES.get(name, MeanReversionStrategy)
    return cls(**kwargs)
