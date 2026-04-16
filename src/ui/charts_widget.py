"""
Charts widget — embeds Matplotlib figures into PyQt5.
Shows: portfolio value over time, P&L over time, position breakdown.
"""
import json
from datetime import datetime

import numpy as np
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QTabWidget
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.dates as mdates

_BG   = "#1c1c1c"
_FG   = "#dcdcdc"
_GRID = "#2a2a2a"
_BLUE = "#429bff"
_GREEN= "#4caf50"
_RED  = "#f44336"


def _style_ax(ax):
    ax.set_facecolor(_BG)
    ax.tick_params(colors=_FG, labelsize=8)
    ax.xaxis.label.set_color(_FG)
    ax.yaxis.label.set_color(_FG)
    for spine in ax.spines.values():
        spine.set_edgecolor(_GRID)
    ax.grid(True, color=_GRID, linewidth=0.5, linestyle="--", alpha=0.7)


class _Canvas(FigureCanvas):
    def __init__(self, fig):
        super().__init__(fig)
        fig.patch.set_facecolor(_BG)
        self.setStyleSheet("background-color: #1c1c1c;")


class PortfolioChart(QWidget):
    """Line chart: total portfolio value over time."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fig = Figure(figsize=(5, 2.5), tight_layout=True)
        self._ax  = self._fig.add_subplot(111)
        self._canvas = _Canvas(self._fig)
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.addWidget(self._canvas)
        self._draw_empty()

    def _draw_empty(self):
        ax = self._ax
        ax.clear()
        _style_ax(ax)
        ax.set_title("Portfolio Value", color=_FG, fontsize=10)
        ax.set_xlabel("Time",  color=_FG, fontsize=8)
        ax.set_ylabel("€",     color=_FG, fontsize=8)
        ax.text(0.5, 0.5, "No data yet", transform=ax.transAxes,
                ha="center", va="center", color="#666", fontsize=9)
        self._canvas.draw()

    def update_data(self, snapshots: list):
        """snapshots: list of dicts with 'timestamp' and 'total_value'"""
        ax = self._ax
        ax.clear()
        _style_ax(ax)
        ax.set_title("Portfolio Value", color=_FG, fontsize=10)
        ax.set_ylabel("€", color=_FG, fontsize=8)

        if not snapshots:
            self._draw_empty()
            return

        try:
            times  = [datetime.fromisoformat(s["timestamp"]) for s in snapshots]
            values = [s["total_value"] for s in snapshots]

            color = _GREEN if (len(values) < 2 or values[-1] >= values[0]) else _RED
            ax.plot(times, values, color=color, linewidth=1.5)
            ax.fill_between(times, values, min(values) * 0.995,
                            alpha=0.15, color=color)

            ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
            ax.xaxis.set_major_locator(mdates.AutoDateLocator())
            self._fig.autofmt_xdate(rotation=30, ha="right")

            # Annotate last value
            ax.annotate(
                f"€{values[-1]:,.2f}",
                xy=(times[-1], values[-1]),
                xytext=(0, 8), textcoords="offset points",
                color=color, fontsize=8, ha="right",
            )
        except Exception:
            self._draw_empty()
            return

        self._canvas.draw()


class PnLChart(QWidget):
    """Bar/line chart: realised + unrealised P&L over time."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fig = Figure(figsize=(5, 2.5), tight_layout=True)
        self._ax  = self._fig.add_subplot(111)
        self._canvas = _Canvas(self._fig)
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.addWidget(self._canvas)
        self._draw_empty()

    def _draw_empty(self):
        ax = self._ax
        ax.clear()
        _style_ax(ax)
        ax.set_title("P&L Over Time", color=_FG, fontsize=10)
        ax.axhline(0, color=_GRID, linewidth=0.8)
        ax.text(0.5, 0.5, "No data yet", transform=ax.transAxes,
                ha="center", va="center", color="#666", fontsize=9)
        self._canvas.draw()

    def update_data(self, snapshots: list):
        ax = self._ax
        ax.clear()
        _style_ax(ax)
        ax.set_title("P&L Over Time", color=_FG, fontsize=10)
        ax.set_ylabel("€", color=_FG, fontsize=8)
        ax.axhline(0, color="#555", linewidth=0.8)

        if not snapshots:
            self._draw_empty()
            return

        try:
            times = [datetime.fromisoformat(s["timestamp"]) for s in snapshots]
            pnls  = [s.get("total_pnl", 0) for s in snapshots]

            colors = [_GREEN if p >= 0 else _RED for p in pnls]
            ax.bar(times, pnls, color=colors, width=0.0003, alpha=0.8)
            ax.plot(times, pnls, color=_BLUE, linewidth=1, alpha=0.7)

            ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
            ax.xaxis.set_major_locator(mdates.AutoDateLocator())
            self._fig.autofmt_xdate(rotation=30, ha="right")
        except Exception:
            self._draw_empty()
            return

        self._canvas.draw()


class PositionsChart(QWidget):
    """Horizontal bar chart showing current position values."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fig = Figure(figsize=(5, 2.5), tight_layout=True)
        self._ax  = self._fig.add_subplot(111)
        self._canvas = _Canvas(self._fig)
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.addWidget(self._canvas)
        self._draw_empty()

    def _draw_empty(self):
        ax = self._ax
        ax.clear()
        _style_ax(ax)
        ax.set_title("Open Positions", color=_FG, fontsize=10)
        ax.text(0.5, 0.5, "No positions", transform=ax.transAxes,
                ha="center", va="center", color="#666", fontsize=9)
        self._canvas.draw()

    def update_data(self, positions: list, cash: float = 0):
        ax = self._ax
        ax.clear()
        _style_ax(ax)
        ax.set_title("Portfolio Allocation", color=_FG, fontsize=10)

        items = [(p["ticker"], p.get("market_value", 0)) for p in positions]
        if cash > 0:
            items.append(("Cash", cash))

        if not items:
            self._draw_empty()
            return

        labels = [i[0] for i in items]
        values = [i[1] for i in items]
        palette = [
            _BLUE, _GREEN, "#ff9800", "#9c27b0", "#00bcd4",
            "#ff5722", "#8bc34a", "#ffc107", "#e91e63",
        ]
        clrs = [palette[i % len(palette)] for i in range(len(items))]

        bars = ax.barh(labels, values, color=clrs, height=0.5)
        ax.set_xlabel("€", color=_FG, fontsize=8)
        ax.tick_params(axis="y", labelsize=8)

        for bar, val in zip(bars, values):
            ax.text(
                bar.get_width() + max(values) * 0.01,
                bar.get_y() + bar.get_height() / 2,
                f"€{val:,.0f}",
                va="center", color=_FG, fontsize=7,
            )

        self._canvas.draw()


class ChartsWidget(QWidget):
    """Tabbed container for all charts."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lo   = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        tabs = QTabWidget()

        self.portfolio_chart  = PortfolioChart()
        self.pnl_chart        = PnLChart()
        self.positions_chart  = PositionsChart()

        tabs.addTab(self.portfolio_chart, "Portfolio Value")
        tabs.addTab(self.pnl_chart,       "P&L")
        tabs.addTab(self.positions_chart, "Allocation")

        lo.addWidget(tabs)

    def refresh(self, snapshots: list, positions: list, cash: float):
        self.portfolio_chart.update_data(snapshots)
        self.pnl_chart.update_data(snapshots)
        self.positions_chart.update_data(positions, cash)
