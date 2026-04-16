"""
Main application window.
Layout:
  Top bar  — mode badge, connection indicator, auto-trade toggle
  Tabs     — Dashboard | Trades | News | Settings
  Status bar
"""
from datetime import datetime

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTabWidget, QSplitter,
    QGroupBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QStatusBar,
    QFrame, QToolButton, QSizePolicy, QMessageBox,
)
from PyQt5.QtCore import Qt, QTimer, pyqtSlot
from PyQt5.QtGui import QColor, QFont, QIcon

from src.ibkr_client import IBKRClient
from src.news_fetcher import NewsFetcher
from src.ai_analyst import AIAnalyst
from src.trading_engine import TradingEngine
from src.ui.charts_widget import ChartsWidget
from src.ui.trades_widget import TradesWidget
from src.ui.news_widget import NewsWidget
from src.ui.approval_dialog import ApprovalDialog
from src.ui.settings_dialog import SettingsDialog
from src.ui.pattern_trader_widget import PatternTraderWidget


# ── Small toggle-switch widget ────────────────────────────────────────────────

class ToggleSwitch(QWidget):
    """A simple ON/OFF toggle that mimics a hardware switch."""

    def __init__(self, label="", initial=False, parent=None):
        super().__init__(parent)
        lo = QHBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.setSpacing(6)

        self._btn = QPushButton()
        self._btn.setCheckable(True)
        self._btn.setChecked(initial)
        self._btn.setFixedSize(52, 24)
        self._btn.toggled.connect(self._update_style)
        self._btn.toggled.connect(self._update_style)  # intentional double-connect removed below

        if label:
            lo.addWidget(QLabel(label))
        lo.addWidget(self._btn)

        self._update_style(initial)

    def _update_style(self, checked: bool):
        if checked:
            self._btn.setText("ON")
            self._btn.setStyleSheet(
                "QPushButton { background:#1a6e2e; border:1px solid #2e9e4e; "
                "color:#fff; font-weight:bold; font-size:10px; border-radius:12px; }"
                "QPushButton:hover { background:#237a38; }"
            )
        else:
            self._btn.setText("OFF")
            self._btn.setStyleSheet(
                "QPushButton { background:#3a1a1a; border:1px solid #7a2a2a; "
                "color:#888; font-weight:bold; font-size:10px; border-radius:12px; }"
                "QPushButton:hover { background:#4a2a2a; }"
            )

    @property
    def checked(self) -> bool:
        return self._btn.isChecked()

    def set_checked(self, v: bool):
        self._btn.setChecked(v)

    def connect(self, slot):
        self._btn.toggled.connect(slot)


# ── Main window ───────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self, config, database):
        super().__init__()
        self.config = config
        self.db     = database

        # Back-end objects
        self.ibkr    = IBKRClient()
        self.fetcher = NewsFetcher(
            sources  = config.get("news_sources"),
            interval = config.get("news_refresh_interval", 300),
        )
        self.analyst = AIAnalyst(api_key=config.get("anthropic_api_key", ""))
        self.engine  = TradingEngine(config, database, ibkr_client=self.ibkr)

        self._pending_news: list = []

        self._build_ui()
        self._wire_signals()
        self._start_workers()

        # Periodic portfolio refresh
        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._refresh_portfolio)
        self._refresh_timer.start(10_000)   # every 10 s

        self._refresh_portfolio()           # immediate first draw

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        self.setWindowTitle("IBKR AI Trader")
        self.setWindowIcon(QIcon("icon.ico"))
        self.resize(1280, 820)
        self.setMinimumSize(900, 600)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 4)
        root.setSpacing(6)

        # ── Top bar ───────────────────────────────────────────────────────────
        topbar = QHBoxLayout()

        # App title
        title = QLabel("IBKR AI Trader")
        title.setFont(QFont("Segoe UI", 13, QFont.Bold))
        title.setStyleSheet("color:#429bff;")
        topbar.addWidget(title)

        # Mode badge
        self._mode_badge = QLabel()
        self._mode_badge.setFixedHeight(24)
        self._mode_badge.setAlignment(Qt.AlignCenter)
        self._mode_badge.setContentsMargins(10, 0, 10, 0)
        self._set_mode_badge(self.config.get("trading_mode", "simulation"))
        topbar.addWidget(self._mode_badge)

        topbar.addStretch()

        # Connection indicator
        self._conn_lbl = QLabel("○  Disconnected")
        self._conn_lbl.setStyleSheet("color:#f44336; font-size:11px;")
        topbar.addWidget(self._conn_lbl)

        # Connect / Disconnect button
        self._conn_btn = QPushButton("Connect IBKR")
        self._conn_btn.setMaximumWidth(120)
        self._conn_btn.clicked.connect(self._toggle_ibkr)
        topbar.addWidget(self._conn_btn)

        # Auto-trade toggle
        auto_lbl = QLabel("Auto-Trade:")
        auto_lbl.setStyleSheet("color:#888; font-size:11px;")
        topbar.addWidget(auto_lbl)
        self._auto_toggle = ToggleSwitch(initial=self.config.get("auto_trade", False))
        self._auto_toggle.connect(self._on_auto_toggle)
        topbar.addWidget(self._auto_toggle)

        # Settings button
        settings_btn = QPushButton("⚙ Settings")
        settings_btn.setMaximumWidth(90)
        settings_btn.clicked.connect(self._open_settings)
        topbar.addWidget(settings_btn)

        root.addLayout(topbar)

        # ── Account summary bar ───────────────────────────────────────────────
        acct_frame = QFrame()
        acct_frame.setStyleSheet(
            "QFrame { background:#222; border-radius:4px; }"
        )
        acct_layout = QHBoxLayout(acct_frame)
        acct_layout.setContentsMargins(12, 6, 12, 6)

        def _stat(label):
            w = QWidget()
            vl = QVBoxLayout(w)
            vl.setContentsMargins(0, 0, 0, 0)
            vl.setSpacing(1)
            lbl_top = QLabel(label)
            lbl_top.setStyleSheet("color:#888; font-size:10px;")
            lbl_val = QLabel("—")
            lbl_val.setFont(QFont("Consolas", 11, QFont.Bold))
            vl.addWidget(lbl_top)
            vl.addWidget(lbl_val)
            acct_layout.addWidget(w)
            return lbl_val

        self._cash_lbl   = _stat("Cash")
        _sep1 = QFrame(); _sep1.setFrameShape(QFrame.VLine)
        _sep1.setStyleSheet("color:#333;"); acct_layout.addWidget(_sep1)
        self._value_lbl  = _stat("Total Value")
        _sep2 = QFrame(); _sep2.setFrameShape(QFrame.VLine)
        _sep2.setStyleSheet("color:#333;"); acct_layout.addWidget(_sep2)
        self._pnl_lbl    = _stat("Unrealised P&L")
        _sep3 = QFrame(); _sep3.setFrameShape(QFrame.VLine)
        _sep3.setStyleSheet("color:#333;"); acct_layout.addWidget(_sep3)
        self._pos_count  = _stat("Positions")
        acct_layout.addStretch()

        root.addWidget(acct_frame)

        # ── Tabs ──────────────────────────────────────────────────────────────
        self._tabs = QTabWidget()
        root.addWidget(self._tabs)

        self._tabs.addTab(self._build_dashboard_tab(), "Dashboard")
        self._trades_widget = TradesWidget(self.db)
        self._tabs.addTab(self._trades_widget, "Trades")
        self._news_widget = NewsWidget()
        self._news_widget.analyse_requested.connect(self._run_analysis)
        self._tabs.addTab(self._news_widget, "News & Analysis")

        self._pattern_widget = PatternTraderWidget(
            ibkr_client    = self.ibkr,
            trading_engine = self.engine,
            config         = self.config,
        )
        self._tabs.addTab(self._pattern_widget, "Pattern Trader")

        # ── Status bar ────────────────────────────────────────────────────────
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._status.showMessage("Ready")

    def _build_dashboard_tab(self) -> QWidget:
        tab = QWidget()
        lo  = QVBoxLayout(tab)
        lo.setContentsMargins(0, 6, 0, 0)

        splitter = QSplitter(Qt.Horizontal)

        # Left: open positions table
        left = QGroupBox("Open Positions")
        lv   = QVBoxLayout(left)

        self._pos_table = QTableWidget(0, 6)
        self._pos_table.setHorizontalHeaderLabels(
            ["Ticker", "Qty", "Avg Cost", "Market Price", "Value", "P&L"]
        )
        self._pos_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._pos_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._pos_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._pos_table.setAlternatingRowColors(True)
        self._pos_table.verticalHeader().setVisible(False)

        # Manual trade buttons
        trade_row = QHBoxLayout()
        self._buy_btn  = QPushButton("▲ Buy")
        self._sell_btn = QPushButton("▼ Sell")
        self._buy_btn.setStyleSheet(
            "QPushButton{background:#1a6e2e;border:1px solid #2e9e4e;color:#fff;"
            "border-radius:3px;padding:5px 12px;}"
            "QPushButton:hover{background:#237a38;}"
        )
        self._sell_btn.setStyleSheet(
            "QPushButton{background:#6e1a1a;border:1px solid #9e2e2e;color:#fff;"
            "border-radius:3px;padding:5px 12px;}"
            "QPushButton:hover{background:#7a2323;}"
        )
        self._buy_btn.clicked.connect(lambda: self._manual_trade("buy"))
        self._sell_btn.clicked.connect(lambda: self._manual_trade("sell"))
        trade_row.addWidget(self._buy_btn)
        trade_row.addWidget(self._sell_btn)
        trade_row.addStretch()

        lv.addWidget(self._pos_table)
        lv.addLayout(trade_row)
        splitter.addWidget(left)

        # Right: charts
        right = QGroupBox("Charts")
        rv    = QVBoxLayout(right)
        self._charts = ChartsWidget()
        rv.addWidget(self._charts)
        splitter.addWidget(right)

        splitter.setSizes([400, 700])
        lo.addWidget(splitter)
        return tab

    # ── Signals wiring ────────────────────────────────────────────────────────

    def _wire_signals(self):
        # IBKR
        self.ibkr.signals.connected.connect(self._on_ibkr_connected)
        self.ibkr.signals.account_update.connect(self._on_account_update)
        self.ibkr.signals.position_update.connect(self._on_position_update)
        self.ibkr.signals.order_filled.connect(self._on_order_filled)
        self.ibkr.signals.error.connect(lambda msg: self._log(f"[IBKR] {msg}", error=True))

        # News
        self.fetcher.news_fetched.connect(self._on_news)
        self.fetcher.status.connect(lambda m: self._log(f"[News] {m}"))
        self.fetcher.error.connect(lambda m: self._log(f"[News] {m}", error=True))

        # AI
        self.analyst.analysis_complete.connect(self._on_analysis)
        self.analyst.status.connect(lambda m: self._log(f"[AI] {m}"))
        self.analyst.error.connect(lambda m: self._log(f"[AI] {m}", error=True))

        # Engine
        self.engine.trade_executed.connect(self._on_trade_executed)
        self.engine.trade_failed.connect(lambda m: self._log(f"[Trade] {m}", error=True))
        self.engine.portfolio_updated.connect(self._on_portfolio_updated)

    # ── Worker startup ────────────────────────────────────────────────────────

    def _start_workers(self):
        # Wire WSJ credentials if already configured
        wsj_email = self.config.get("wsj_email", "")
        wsj_pw    = self.config.get("wsj_password", "")
        if wsj_email and wsj_pw:
            self.fetcher.set_wsj_credentials(wsj_email, wsj_pw)
        self.fetcher.start()

    # ── IBKR connection ───────────────────────────────────────────────────────

    def _toggle_ibkr(self):
        mode = self.config.get("trading_mode", "simulation")
        if mode == "simulation":
            self._log("Switch to 'paper' or 'live' mode in Settings to use IB Gateway.")
            return

        if self.ibkr.is_connected:
            self.ibkr.stop()
            self._conn_btn.setText("Connect IBKR")
        else:
            port = (
                self.config.get("ibkr_port_paper", 4002)
                if mode == "paper"
                else self.config.get("ibkr_port_live", 4001)
            )
            self.ibkr.connect_to(
                self.config.get("ibkr_host", "127.0.0.1"),
                port,
                self.config.get("ibkr_client_id", 1),
            )
            self._conn_btn.setText("Disconnect")

    # ── UI slots ─────────────────────────────────────────────────────────────

    @pyqtSlot(bool, str)
    def _on_ibkr_connected(self, success: bool, msg: str):
        if success:
            self._conn_lbl.setText("●  Connected")
            self._conn_lbl.setStyleSheet("color:#4caf50; font-size:11px;")
            self._conn_btn.setText("Disconnect")
        else:
            self._conn_lbl.setText("○  Disconnected")
            self._conn_lbl.setStyleSheet("color:#f44336; font-size:11px;")
            self._conn_btn.setText("Connect IBKR")
            # Show a visible popup so the error isn't missed
            mode = self.config.get("trading_mode", "simulation")
            port = (
                self.config.get("ibkr_port_paper", 4002)
                if mode == "paper"
                else self.config.get("ibkr_port_live", 4001)
            )
            QMessageBox.warning(
                self, "IBKR Connection Failed",
                f"{msg}\n\n"
                f"Attempted: {self.config.get('ibkr_host','127.0.0.1')}:{port}  "
                f"(mode: {mode})\n\n"
                "Check:\n"
                "  • IB Gateway is running\n"
                "  • API connections are enabled (Configure → Settings → API)\n"
                "  • Port matches your Gateway login type:\n"
                "       Live Trading  → port 4001\n"
                "       Paper Trading → port 4002\n"
                "  • Trading mode in Settings matches your Gateway login"
            )
        self._log(msg, error=not success)

    @pyqtSlot(dict)
    def _on_account_update(self, data: dict):
        self.engine.update_live_account(data)
        self._refresh_portfolio()

    @pyqtSlot(list)
    def _on_position_update(self, positions: list):
        self.engine.update_live_positions(positions)
        self._refresh_portfolio()

    @pyqtSlot(dict)
    def _on_order_filled(self, fill: dict):
        self._log(
            f"[Fill] {fill['action']} {fill['quantity']} {fill['ticker']} "
            f"@ {fill['avg_fill_price']:.2f}"
        )
        self.db.update_trade(
            ibkr_order_id := fill.get("order_id"),
            status="filled",
            price=fill.get("avg_fill_price"),
        ) if fill.get("order_id") else None
        self._trades_widget.refresh()

    @pyqtSlot(list)
    def _on_news(self, items: list):
        # Save to DB
        for item in items:
            self.db.insert_news(
                source  = item.get("source", ""),
                title   = item.get("title", ""),
                summary = item.get("summary"),
                url     = item.get("url"),
            )
        self._pending_news = items + self._pending_news
        self._pending_news = self._pending_news[:100]
        self._news_widget.add_news(items)

        # Auto-analyse if auto-trade is on
        if self._auto_toggle.checked and items:
            self._run_analysis()

    @pyqtSlot()
    def _run_analysis(self):
        if not self._pending_news:
            self._log("No news to analyse yet.")
            return
        api_key = self.config.get("anthropic_api_key", "")
        if not api_key:
            self._log("[AI] No API key — open Settings.", error=True)
            return
        self.analyst.set_api_key(api_key)
        portfolio = self.engine.get_portfolio()
        self.analyst.analyze(
            news_items = self._pending_news[:15],
            portfolio  = portfolio,
            config     = {
                "max_trade_size_eur": self.config.get("max_trade_size_eur", 50),
                "trading_mode":       self.config.get("trading_mode", "simulation"),
            },
        )

    @pyqtSlot(dict)
    def _on_analysis(self, result: dict):
        self._news_widget.show_analysis(result)
        trades = result.get("trades", [])
        analysis_text = result.get("analysis", "")

        self.db.log_analysis(
            news_count = len(self._pending_news),
            analysis   = analysis_text,
            trades     = trades,
        )

        if not trades:
            self._log("[AI] No trades proposed.")
            return

        if self._auto_toggle.checked:
            self._execute_trades(trades)
        else:
            dlg = ApprovalDialog(trades, analysis_text, self)
            if dlg.exec_() and dlg.approved:
                self._execute_trades(dlg.approved)
            else:
                self._log("[AI] Trades rejected by user.")

    def _execute_trades(self, trades: list):
        results = self.engine.execute_trades(trades)
        ok = sum(1 for r in results if r.get("success"))
        self._log(f"[Trade] Executed {ok}/{len(results)} trades.")
        self._trades_widget.refresh()

    @pyqtSlot(dict)
    def _on_trade_executed(self, result: dict):
        t      = result.get("trade", {})
        action = result.get("action", "").upper()
        ticker = result.get("ticker", "")
        qty    = result.get("quantity", 0)
        price  = result.get("price", 0)
        self._log(
            f"[Trade] {action} {qty} {ticker} @ €{price:.2f}"
            if price else f"[Trade] {action} {qty} {ticker} submitted"
        )

    @pyqtSlot(dict)
    def _on_portfolio_updated(self, pf: dict):
        self._update_acct_bar(pf)
        self._update_positions_table(pf.get("positions", []))
        snapshots = self.db.get_snapshots(
            limit=500,
            mode=self.config.get("trading_mode", "simulation"),
        )
        self._charts.refresh(snapshots, pf.get("positions", []), pf.get("cash", 0))

    def _on_auto_toggle(self, checked: bool):
        self.config.set("auto_trade", checked)
        state = "ENABLED" if checked else "DISABLED"
        self._log(f"Auto-trade {state}")

    # ── Portfolio UI helpers ──────────────────────────────────────────────────

    def _refresh_portfolio(self):
        pf = self.engine.get_portfolio()
        self._update_acct_bar(pf)
        self._update_positions_table(pf.get("positions", []))
        snapshots = self.db.get_snapshots(
            limit=500,
            mode=self.config.get("trading_mode", "simulation"),
        )
        self._charts.refresh(snapshots, pf.get("positions", []), pf.get("cash", 0))

    def _update_acct_bar(self, pf: dict):
        cash  = pf.get("cash", 0.0)
        total = pf.get("total_value", cash)
        pnl   = pf.get("total_pnl", 0.0)
        npos  = len(pf.get("positions", []))

        self._cash_lbl.setText(f"€{cash:,.2f}")
        self._value_lbl.setText(f"€{total:,.2f}")

        pnl_color = "#4caf50" if pnl >= 0 else "#f44336"
        self._pnl_lbl.setText(f"€{pnl:+,.2f}")
        self._pnl_lbl.setStyleSheet(f"color:{pnl_color}; font-family:Consolas; font-size:11px; font-weight:bold;")
        self._pos_count.setText(str(npos))

    def _update_positions_table(self, positions: list):
        self._pos_table.setRowCount(len(positions))
        for row, p in enumerate(positions):
            ticker  = p.get("ticker", "")
            qty     = p.get("quantity", 0)
            avg     = p.get("avg_cost",    p.get("avg_cost", 0))
            mp      = p.get("market_price", avg)
            val     = p.get("market_value", qty * mp)
            pnl     = p.get("pnl", (mp - avg) * qty)

            vals = [
                ticker,
                f"{qty:.0f}",
                f"€{avg:.2f}",
                f"€{mp:.2f}",
                f"€{val:.2f}",
                f"€{pnl:+.2f}",
            ]
            pnl_color = QColor("#4caf50") if pnl >= 0 else QColor("#f44336")
            for col, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                if col == 0:
                    item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                if col == 5:
                    item.setForeground(pnl_color)
                self._pos_table.setItem(row, col, item)

    # ── Manual trade ─────────────────────────────────────────────────────────

    def _manual_trade(self, action: str):
        from PyQt5.QtWidgets import QDialog, QFormLayout, QLineEdit, QSpinBox, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Manual {action.upper()}")
        dlg.setMinimumWidth(300)
        fl = QFormLayout(dlg)

        ticker_edit = QLineEdit()
        ticker_edit.setPlaceholderText("e.g. AAPL")
        qty_spin = QSpinBox()
        qty_spin.setRange(1, 10000)
        qty_spin.setValue(1)

        fl.addRow("Ticker:", ticker_edit)
        fl.addRow("Quantity:", qty_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        fl.addRow(buttons)

        if dlg.exec_() == QDialog.Accepted:
            ticker = ticker_edit.text().strip().upper()
            qty    = qty_spin.value()
            if ticker:
                trade = {
                    "action":   action,
                    "ticker":   ticker,
                    "quantity": qty,
                    "exchange": "SMART",
                    "currency": "USD",
                    "order_type": "market",
                    "reasoning": "Manual trade",
                }
                results = self.engine.execute_trades([trade])
                self._trades_widget.refresh()

    # ── Settings ──────────────────────────────────────────────────────────────

    def _open_settings(self):
        dlg = SettingsDialog(self.config, self)
        if dlg.exec_():
            # Reload after save
            mode = self.config.get("trading_mode", "simulation")
            self._set_mode_badge(mode)
            self.analyst.set_api_key(self.config.get("anthropic_api_key", ""))
            # Re-apply WSJ credentials if changed
            wsj_email = self.config.get("wsj_email", "")
            wsj_pw    = self.config.get("wsj_password", "")
            if wsj_email and wsj_pw:
                self.fetcher.set_wsj_credentials(wsj_email, wsj_pw)

            if dlg._reset_requested:
                self.engine.reset_simulation(
                    getattr(dlg, "_sim_balance_for_reset", None)
                )
                self._refresh_portfolio()
                self._log("Simulation portfolio reset.")

    def _set_mode_badge(self, mode: str):
        styles = {
            "simulation": ("SIMULATION", "#ff9800", "#3a2a00"),
            "paper":      ("PAPER",      "#2196f3", "#001a3a"),
            "live":       ("LIVE",       "#f44336", "#3a0000"),
        }
        label, fg, bg = styles.get(mode, ("?", "#888", "#222"))
        self._mode_badge.setText(f"  {label}  ")
        self._mode_badge.setStyleSheet(
            f"color:{fg}; background:{bg}; border:1px solid {fg}; "
            f"border-radius:10px; font-weight:bold; font-size:11px;"
        )

    # ── Logging ───────────────────────────────────────────────────────────────

    def _log(self, msg: str, error: bool = False):
        ts = datetime.now().strftime("%H:%M:%S")
        full = f"[{ts}] {msg}"
        if error:
            self._status.setStyleSheet("QStatusBar { color:#f44336; }")
        else:
            self._status.setStyleSheet("QStatusBar { color:#888; }")
        self._status.showMessage(full)
        print(full)   # also print to console for debugging

    def closeEvent(self, event):
        self._pattern_widget.cleanup()
        self.fetcher.stop()
        self.analyst.terminate()
        self.ibkr.stop()
        event.accept()
