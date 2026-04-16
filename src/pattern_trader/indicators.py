"""
Technical indicators for the Pattern Trader.
All functions accept numpy arrays and return numpy arrays.
"""
import numpy as np
from typing import List, Tuple, Optional


def calc_rsi(closes: np.ndarray, period: int = 14) -> np.ndarray:
    rsi = np.full(len(closes), 50.0)
    if len(closes) < period + 1:
        return rsi

    deltas = np.diff(closes)
    gains  = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)

    avg_gain = np.zeros(len(closes))
    avg_loss = np.zeros(len(closes))

    avg_gain[period] = gains[:period].mean()
    avg_loss[period] = losses[:period].mean()

    for i in range(period + 1, len(closes)):
        avg_gain[i] = (avg_gain[i-1] * (period - 1) + gains[i-1]) / period
        avg_loss[i] = (avg_loss[i-1] * (period - 1) + losses[i-1]) / period

    with np.errstate(divide="ignore", invalid="ignore"):
        rs = np.where(avg_loss == 0, np.inf, avg_gain / avg_loss)
        rsi = np.where(avg_loss == 0, 100.0, 100.0 - 100.0 / (1.0 + rs))

    rsi[:period] = 50.0
    return rsi


def calc_ema(closes: np.ndarray, period: int) -> np.ndarray:
    ema = np.zeros(len(closes))
    if len(closes) == 0:
        return ema
    if len(closes) < period:
        ema[:] = closes.mean()
        return ema

    k = 2.0 / (period + 1)
    ema[period - 1] = closes[:period].mean()
    for i in range(period, len(closes)):
        ema[i] = closes[i] * k + ema[i-1] * (1 - k)
    ema[:period - 1] = ema[period - 1]
    return ema


def calc_macd(closes: np.ndarray, fast: int = 12, slow: int = 26,
              signal: int = 9) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    ema_fast    = calc_ema(closes, fast)
    ema_slow    = calc_ema(closes, slow)
    macd_line   = ema_fast - ema_slow
    signal_line = calc_ema(macd_line, signal)
    histogram   = macd_line - signal_line
    return macd_line, signal_line, histogram


def calc_bollinger(closes: np.ndarray, period: int = 20,
                   std_dev: float = 2.0) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = len(closes)
    upper = np.zeros(n)
    mid   = np.zeros(n)
    lower = np.zeros(n)

    if n < period:
        m = closes.mean()
        s = closes.std() if n > 1 else 0.0
        upper[:] = m + std_dev * s
        mid[:]   = m
        lower[:] = m - std_dev * s
        return upper, mid, lower

    for i in range(period - 1, n):
        w = closes[i - period + 1 : i + 1]
        m = w.mean()
        s = w.std()
        mid[i]   = m
        upper[i] = m + std_dev * s
        lower[i] = m - std_dev * s

    upper[:period - 1] = upper[period - 1]
    mid[:period - 1]   = mid[period - 1]
    lower[:period - 1] = lower[period - 1]
    return upper, mid, lower


def find_support_resistance(
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    n_levels: int = 3,
    window: int = 5,
    tolerance: float = 0.006,
) -> Tuple[List[float], List[float]]:
    """
    Find support and resistance via pivot point analysis.
    Returns (supports, resistances) sorted ascending.
    """
    supports:    List[float] = []
    resistances: List[float] = []

    for i in range(window, len(closes) - window):
        if lows[i]  == lows[i - window : i + window + 1].min():
            supports.append(float(lows[i]))
        if highs[i] == highs[i - window : i + window + 1].max():
            resistances.append(float(highs[i]))

    def cluster(levels: List[float]) -> List[float]:
        if not levels:
            return []
        levels = sorted(levels)
        merged = [levels[0]]
        for lv in levels[1:]:
            if (lv - merged[-1]) / merged[-1] > tolerance:
                merged.append(lv)
            else:
                merged[-1] = (merged[-1] + lv) / 2.0
        return merged

    supports    = cluster(supports)
    resistances = cluster(resistances)

    current = float(closes[-1])
    # Return levels closest to current price
    supports    = sorted(supports,    key=lambda x: abs(x - current))[:n_levels]
    resistances = sorted(resistances, key=lambda x: abs(x - current))[:n_levels]

    return sorted(supports), sorted(resistances)


def detect_cycle(closes: np.ndarray) -> Optional[int]:
    """
    Estimate dominant cycle length (in bars) via peak-to-peak distance.
    Returns None if not enough data.
    """
    if len(closes) < 20:
        return None

    peaks = [
        i for i in range(1, len(closes) - 1)
        if closes[i] > closes[i-1] and closes[i] > closes[i+1]
    ]
    if len(peaks) < 2:
        return None

    distances = [peaks[i+1] - peaks[i] for i in range(len(peaks) - 1)]
    return int(np.median(distances))


def trend_direction(closes: np.ndarray, period: int = 20) -> str:
    """Classify trend as uptrend / downtrend / sideways via EMA slope."""
    if len(closes) < period:
        return "sideways"
    ema   = calc_ema(closes, period)
    slope = (ema[-1] - ema[-min(5, len(ema))]) / (ema[-min(5, len(ema))] or 1)
    if slope > 0.004:
        return "uptrend"
    if slope < -0.004:
        return "downtrend"
    return "sideways"
