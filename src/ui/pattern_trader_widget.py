"""
Pattern Trader Tab (v2.0)
Single-stock pattern recognition with live IBKR chart + automated signals.
"""
from datetime import datetime
from typing import Optional

import numpy as np
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox,
    QGroupBox, QTextEdit, QCheckBox, QFrame,
)
from PyQt5.QtCore import Qt, pyqtSlot
from PyQt5.QtGui import QFont

import matplotlib
matplotlib.use("Qt5Agg")
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from src.pattern_trader.engine import PatternTraderEngine

_BG     = "#1c1c1c"
_FG     = "#dcdcdc"
_GRID   = "#2a2a2a"
_BLUE   = "#429bff"
_GREEN  = "#4caf50"
_RED    = "#f44336"
_GOLD   = "#c8a951"
_ORANGE = "#ff9800"
_PURPLE = "#bb86fc"


class PatternTraderWidget(QWidget):

    def __init__(self, ibkr_client, trading_engine, config, parent=None):
        super().__init__(parent)
        self._ibkr         = ibkr_client
        self._trade_engine = trading_engine
        self._config       = config
        self._pt_engine: Optional[PatternTraderEngine] = None
        self._active       = False

        self._build_ui()

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        root.addLayout(self._build_controls())
        root.addWidget(self._build_chart())
        root.addLayout(self._build_bottom())

    def _build_controls(self) -> QHBoxLayout:
        row = QHBoxLayout()

        # Ticker
        lbl = QLabel("Ticker:")
        lbl.setStyleSheet("color:#888; font-size:11px;")
        row.addWidget(lbl)
        self._ticker_edit = QLineEdit()
        self._ticker_edit.setPlaceholderText("e.g. AAPL")
        self._ticker_edit.setMaximumWidth(80)
        self._ticker_edit.setFont(QFont("Consolas", 11, QFont.Bold))
        self._ticker_edit.setStyleSheet("color:#fff; border:1px solid #333; padding:3px;")
        row.addWidget(self._ticker_edit)

        # Timeframe
        sep1 = QFrame(); sep1.setFrameShape(QFrame.VLine)
        sep1.setStyleSheet("color:#333;"); row.addWidget(sep1)
        lbl2 = QLabel("Timeframe:")
        lbl2.setStyleSheet("color:#888; font-size:11px;")
        row.addWidget(lbl2)
        self._tf_combo = QComboBox()
        self._tf_combo.addItems(["Intraday (5min)", "Swing (1h)"])
        self._tf_combo.setMaximumWidth(150)
        row.addWidget(self._tf_combo)

        # Pattern
        sep2 = QFrame(); sep2.setFrameShape(QFrame.VLine)
        sep2.setStyleSheet("color:#333;"); row.addWidget(sep2)
        lbl3 = QLabel("Pattern:")
        lbl3.setStyleSheet("color:#888; font-size:11px;")
        row.addWidget(lbl3)
        self._strategy_combo = QComboBox()
        self._strategy_combo.addItems(["Mean Reversion", "Trend Following", "Breakout"])
        self._strategy_combo.setMaximumWidth(160)
        row.addWidget(self._strategy_combo)

        row.addStretch()

        # Auto-execute
        self._auto_exec = QCheckBox("Auto-Execute")
        self._auto_exec.setStyleSheet("color:#888; font-size:11px;")
        self._auto_exec.setToolTip("Automatically place orders when a signal fires")
        row.addWidget(self._auto_exec)

        # Start / Stop
        self._start_btn = QPushButton("  Start")
        self._start_btn.setFixedSize(90, 30)
        self._start_btn.setFont(QFont("Segoe UI", 10, QFont.Bold))
        self._set_start_style()
        self._start_btn.clicked.connect(self._toggle_trading)
        row.addWidget(self._start_btn)

        return row

    def _build_chart(self) -> QWidget:
        self._fig = Figure(facecolor=_BG)
        # Price chart takes 2/3, RSI takes 1/3
        self._ax_price = self._fig.add_subplot(3, 1, (1, 2))
        self._ax_rsi   = self._fig.add_subplot(3, 1, 3, sharex=self._ax_price)
        self._fig.subplots_adjust(
            hspace=0.06, left=0.07, right=0.98, top=0.94, bottom=0.07
        )
        self._canvas = FigureCanvas(self._fig)
        self._canvas.setMinimumHeight(360)
        self._draw_empty_chart()
        return self._canvas

    def _build_bottom(self) -> QHBoxLayout:
        row = QHBoxLayout()

        # ── Detected stats ────────────────────────────────────────────────────
        stats_box = QGroupBox("Detected Pattern")
        stats_box.setMaximumHeight(155)
        sv = QVBoxLayout(stats_box)
        sv.setSpacing(2)

        def _stat(label):
            h = QHBoxLayout()
            l = QLabel(label)
            l.setStyleSheet("color:#666; font-size:10px;")
            l.setFixedWidth(85)
            v = QLabel("—")
            v.setFont(QFont("Consolas", 10))
            h.addWidget(l); h.addWidget(v); h.addStretch()
            sv.addLayout(h)
            return v

        self._v_price  = _stat("Price:")
        self._v_sup    = _stat("Support:")
        self._v_res    = _stat("Resistance:")
        self._v_rsi    = _stat("RSI:")
        self._v_cycle  = _stat("Cycle:")
        self._v_trend  = _stat("Trend:")
        row.addWidget(stats_box, 2)

        # ── Parameters ────────────────────────────────────────────────────────
        params_box = QGroupBox("Parameters")
        params_box.setMaximumHeight(155)
        pv = QVBoxLayout(params_box)
        pv.setSpacing(2)

        def _param(label, default, suffix="%", min_=0.1, max_=50.0, decimals=1):
            h = QHBoxLayout()
            l = QLabel(label)
            l.setStyleSheet("color:#666; font-size:10px;")
            l.setFixedWidth(130)
            s = QDoubleSpinBox()
            s.setDecimals(decimals)
            s.setRange(min_, max_)
            s.setValue(default)
            s.setSuffix(f" {suffix}")
            s.setMaximumWidth(110)
            h.addWidget(l); h.addWidget(s); h.addStretch()
            pv.addLayout(h)
            return s

        self._entry_spin = _param("Entry threshold:", 2.0)
        self._sl_spin    = _param("Stop loss:",       1.5)
        self._tp_spin    = _param("Take profit:",     3.0)

        qty_row = QHBoxLayout()
        qty_lbl = QLabel("Qty per trade:")
        qty_lbl.setStyleSheet("color:#666; font-size:10px;")
        qty_lbl.setFixedWidth(130)
        self._qty_spin = QSpinBox()
        self._qty_spin.setRange(1, 10000)
        self._qty_spin.setValue(10)
        self._qty_spin.setMaximumWidth(110)
        qty_row.addWidget(qty_lbl); qty_row.addWidget(self._qty_spin); qty_row.addStretch()
        pv.addLayout(qty_row)

        row.addWidget(params_box, 2)

        # ── Signal log ────────────────────────────────────────────────────────
        log_box = QGroupBox("Signal Log")
        log_box.setMaximumHeight(155)
        lv = QVBoxLayout(log_box)
        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setFont(QFont("Consolas", 9))
        self._log.setStyleSheet(
            f"QTextEdit {{ background:{_BG}; color:{_FG}; border:none; }}"
        )
        lv.addWidget(self._log)
        row.addWidget(log_box, 3)

        return row

    # ── Chart rendering ───────────────────────────────────────────────────────

    def _style_axes(self):
        for ax in (self._ax_price, self._ax_rsi):
            ax.set_facecolor(_BG)
            ax.tick_params(colors=_FG, labelsize=8)
            for spine in ax.spines.values():
                spine.set_edgecolor(_GRID)
            ax.grid(color=_GRID, linestyle="--", alpha=0.35)

    def _draw_empty_chart(self):
        self._ax_price.clear()
        self._ax_rsi.clear()
        self._style_axes()
        self._ax_price.set_title(
            "Select a ticker and press Start", color="#666", fontsize=10
        )
        self._ax_rsi.set_ylabel("RSI", color=_FG, fontsize=8)
        self._ax_rsi.axhline(70, color=_RED,   linestyle="--", alpha=0.4, linewidth=0.8)
        self._ax_rsi.axhline(30, color=_GREEN, linestyle="--", alpha=0.4, linewidth=0.8)
        self._ax_rsi.set_ylim(0, 100)
        self._canvas.draw_idle()

    @pyqtSlot(dict)
    def _on_chart_updated(self, data: dict):
        bars        = data["bars"]
        ema20       = np.array(data["ema20"])
        ema50       = np.array(data["ema50"])
        upper_bb    = np.array(data["upper_bb"])
        lower_bb    = np.array(data["lower_bb"])
        rsi_vals    = np.array(data["rsi"])
        supports    = data.get("supports",    [])
        resistances = data.get("resistances", [])
        last_signal = data.get("last_signal", {})

        closes = np.array([b["close"] for b in bars])
        x      = np.arange(len(bars))

        self._ax_price.clear()
        self._ax_rsi.clear()
        self._style_axes()

        # ── Price + overlays ──────────────────────────────────────────────────
        self._ax_price.plot(x, closes,   color=_FG,     linewidth=1.3, label="Price",  zorder=3)
        self._ax_price.plot(x, ema20,    color=_ORANGE, linewidth=0.9, linestyle="--",
                            label="EMA20", alpha=0.85, zorder=2)
        self._ax_price.plot(x, ema50,    color=_PURPLE, linewidth=0.9, linestyle="--",
                            label="EMA50", alpha=0.85, zorder=2)

        # Bollinger Bands
        self._ax_price.fill_between(x, upper_bb, lower_bb,
                                    alpha=0.07, color=_BLUE, zorder=1)
        self._ax_price.plot(x, upper_bb, color=_BLUE, linewidth=0.7, alpha=0.45, zorder=1)
        self._ax_price.plot(x, lower_bb, color=_BLUE, linewidth=0.7, alpha=0.45, zorder=1)

        # Support / Resistance lines
        for s in supports:
            self._ax_price.axhline(s, color=_GREEN, linestyle=":",
                                   linewidth=0.9, alpha=0.65)
        for r in resistances:
            self._ax_price.axhline(r, color=_RED,   linestyle=":",
                                   linewidth=0.9, alpha=0.65)

        # Signal marker on latest bar
        sig = last_signal.get("signal")
        if sig == "buy":
            self._ax_price.scatter([x[-1]], [closes[-1]], marker="^",
                                   color=_GREEN, s=140, zorder=5, label="BUY")
        elif sig == "sell":
            self._ax_price.scatter([x[-1]], [closes[-1]], marker="v",
                                   color=_RED,   s=140, zorder=5, label="SELL")

        ticker  = self._ticker_edit.text().upper()
        tf_name = self._tf_combo.currentText()
        strat   = self._strategy_combo.currentText()
        self._ax_price.set_title(
            f"{ticker}  —  {tf_name}  —  {strat}", color=_FG, fontsize=10
        )
        self._ax_price.set_ylabel("Price", color=_FG, fontsize=8)
        self._ax_price.legend(
            fontsize=7, facecolor=_BG, edgecolor=_GRID,
            labelcolor=_FG, loc="upper left"
        )

        # ── RSI ───────────────────────────────────────────────────────────────
        self._ax_rsi.plot(x, rsi_vals, color=_GOLD, linewidth=1.0)
        self._ax_rsi.fill_between(x, rsi_vals, 70,
                                  where=(rsi_vals >= 70), alpha=0.25, color=_RED)
        self._ax_rsi.fill_between(x, rsi_vals, 30,
                                  where=(rsi_vals <= 30), alpha=0.25, color=_GREEN)
        self._ax_rsi.axhline(70, color=_RED,   linestyle="--", alpha=0.45, linewidth=0.8)
        self._ax_rsi.axhline(50, color=_GRID,  linestyle="--", alpha=0.30, linewidth=0.6)
        self._ax_rsi.axhline(30, color=_GREEN, linestyle="--", alpha=0.45, linewidth=0.8)
        self._ax_rsi.set_ylim(0, 100)
        self._ax_rsi.set_ylabel("RSI", color=_FG, fontsize=8)

        self._canvas.draw_idle()

    # ── Stats panel ───────────────────────────────────────────────────────────

    @pyqtSlot(dict)
    def _on_stats_updated(self, s: dict):
        price = s.get("price")
        rsi   = s.get("rsi", 50)
        trend = s.get("trend", "sideways")
        sup   = s.get("support")
        res   = s.get("resistance")
        cycle = s.get("cycle_bars")

        self._v_price.setText(f"${price:.2f}" if price else "—")

        self._v_rsi.setText(f"{rsi:.1f}")
        rsi_color = _RED if rsi > 70 else (_GREEN if rsi < 30 else _FG)
        self._v_rsi.setStyleSheet(
            f"color:{rsi_color}; font-family:Consolas; font-size:10px;"
        )

        trend_color = _GREEN if trend == "uptrend" else (
            _RED if trend == "downtrend" else _GOLD
        )
        self._v_trend.setText(trend.capitalize())
        self._v_trend.setStyleSheet(
            f"color:{trend_color}; font-family:Consolas; font-size:10px;"
        )

        self._v_sup.setText(f"${sup:.2f}" if sup else "—")
        self._v_sup.setStyleSheet(f"color:{_GREEN}; font-family:Consolas; font-size:10px;")
        self._v_res.setText(f"${res:.2f}" if res else "—")
        self._v_res.setStyleSheet(f"color:{_RED}; font-family:Consolas; font-size:10px;")

        if cycle:
            unit = "bars"
            self._v_cycle.setText(f"~{cycle} {unit}")
        else:
            self._v_cycle.setText("—")

    # ── Signal handler ────────────────────────────────────────────────────────

    @pyqtSlot(dict)
    def _on_signal(self, signal: dict):
        action = signal["signal"].upper()
        ticker = signal["ticker"]
        price  = signal.get("price", 0)
        reason = signal.get("reason", "")
        conf   = signal.get("confidence", 0)
        ts     = datetime.now().strftime("%H:%M:%S")

        color = _GREEN if action == "BUY" else _RED
        self._append_log(
            f'<span style="color:{color};font-weight:bold">'
            f'[{ts}] {action} {ticker} @ ${price:.2f}  '
            f'(conf: {conf:.0%})</span>'
        )
        self._append_log(
            f'<span style="color:#666">&nbsp;&nbsp;&nbsp;{reason}</span>'
        )

        if self._auto_exec.isChecked():
            self._execute(signal)

    def _execute(self, signal: dict):
        trade = {
            "action":     signal["signal"],
            "ticker":     signal["ticker"],
            "quantity":   signal["quantity"],
            "exchange":   "SMART",
            "currency":   "USD",
            "order_type": "market",
            "reasoning":  f"Pattern ({signal.get('strategy','')}): {signal.get('reason','')}",
        }
        results = self._trade_engine.execute_trades([trade])
        ok  = results[0].get("success") if results else False
        ts  = datetime.now().strftime("%H:%M:%S")
        if ok:
            self._append_log(
                f'<span style="color:{_GREEN}">[{ts}] Order placed.</span>'
            )
        else:
            err = results[0].get("error", "unknown") if results else "unknown"
            self._append_log(
                f'<span style="color:{_RED}">[{ts}] Order failed: {err}</span>'
            )

    # ── Start / Stop ──────────────────────────────────────────────────────────

    def _toggle_trading(self):
        if self._active:
            self._stop()
        else:
            self._start()

    def _start(self):
        ticker = self._ticker_edit.text().strip().upper()
        if not ticker:
            self._append_log(
                f'<span style="color:{_RED}">Enter a ticker symbol first.</span>'
            )
            return

        if not self._ibkr.is_connected:
            self._append_log(
                f'<span style="color:{_RED}">IBKR not connected — '
                f'connect first from the top bar.</span>'
            )
            return

        tf_map = {"Intraday (5min)": "Intraday", "Swing (1h)": "Swing"}
        tf     = tf_map.get(self._tf_combo.currentText(), "Intraday")

        self._pt_engine = PatternTraderEngine(self._ibkr)
        self._pt_engine.configure(
            ticker          = ticker,
            timeframe       = tf,
            strategy        = self._strategy_combo.currentText(),
            entry_threshold = self._entry_spin.value() / 100.0,
            stop_loss       = self._sl_spin.value()    / 100.0,
            take_profit     = self._tp_spin.value()    / 100.0,
            qty             = self._qty_spin.value(),
        )

        self._pt_engine.signals.chart_updated.connect(self._on_chart_updated)
        self._pt_engine.signals.stats_updated.connect(self._on_stats_updated)
        self._pt_engine.signals.signal_generated.connect(self._on_signal)
        self._pt_engine.signals.status.connect(
            lambda m: self._append_log(f'<span style="color:#555">{m}</span>')
        )
        self._pt_engine.signals.error.connect(
            lambda m: self._append_log(f'<span style="color:{_RED}">{m}</span>')
        )

        self._pt_engine.start_trading()
        self._active = True
        self._start_btn.setText("  Stop")
        self._set_stop_style()

        ts = datetime.now().strftime("%H:%M:%S")
        self._append_log(
            f'<span style="color:{_BLUE}">[{ts}] Started — {ticker} | {tf} | '
            f'{self._strategy_combo.currentText()}</span>'
        )

    def _stop(self):
        if self._pt_engine:
            for sig in (
                self._pt_engine.signals.chart_updated,
                self._pt_engine.signals.stats_updated,
                self._pt_engine.signals.signal_generated,
                self._pt_engine.signals.status,
                self._pt_engine.signals.error,
            ):
                try:
                    sig.disconnect()
                except Exception:
                    pass
            self._pt_engine.stop_trading()
            self._pt_engine = None

        self._active = False
        self._start_btn.setText("  Start")
        self._set_start_style()

        ts = datetime.now().strftime("%H:%M:%S")
        self._append_log(f'<span style="color:#555">[{ts}] Stopped.</span>')

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _set_start_style(self):
        self._start_btn.setStyleSheet(
            "QPushButton{background:#1a6e2e;border:1px solid #2e9e4e;"
            "color:#fff;border-radius:4px;}"
            "QPushButton:hover{background:#237a38;}"
        )

    def _set_stop_style(self):
        self._start_btn.setStyleSheet(
            "QPushButton{background:#6e1a1a;border:1px solid #9e2e2e;"
            "color:#fff;border-radius:4px;}"
            "QPushButton:hover{background:#7a2323;}"
        )

    def _append_log(self, html: str):
        self._log.append(html)
        if self._log.document().blockCount() > 300:
            cursor = self._log.textCursor()
            cursor.movePosition(cursor.Start)
            cursor.select(cursor.BlockUnderCursor)
            cursor.removeSelectedText()

    def cleanup(self):
        """Call when the app closes."""
        self._stop()
