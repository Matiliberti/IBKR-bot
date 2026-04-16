"""Trade log table."""
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QLabel, QPushButton, QHeaderView,
    QAbstractItemView,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont


_COLS = ["Time", "Mode", "Action", "Ticker", "Qty", "Price", "Value", "Status", "P&L", "Reasoning"]


class TradesWidget(QWidget):
    def __init__(self, database, parent=None):
        super().__init__(parent)
        self.db = database
        self._build()

    def _build(self):
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)

        # Header row
        hdr = QHBoxLayout()
        lbl = QLabel("Trade History")
        lbl.setFont(QFont("Segoe UI", 11, QFont.Bold))
        refresh_btn = QPushButton("Refresh")
        refresh_btn.setMaximumWidth(80)
        refresh_btn.clicked.connect(self.refresh)
        hdr.addWidget(lbl)
        hdr.addStretch()
        hdr.addWidget(refresh_btn)
        lo.addLayout(hdr)

        self._table = QTableWidget(0, len(_COLS))
        self._table.setHorizontalHeaderLabels(_COLS)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(9, QHeaderView.Stretch)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        lo.addWidget(self._table)

    def refresh(self):
        trades = self.db.get_trades(limit=200)
        self._table.setRowCount(len(trades))
        for row, t in enumerate(trades):
            action = (t.get("action") or "").upper()
            status = t.get("status", "")
            pnl    = t.get("pnl") or 0.0

            vals = [
                (t.get("timestamp") or "")[:19].replace("T", " "),
                t.get("mode", ""),
                action,
                t.get("ticker", ""),
                f"{t.get('quantity', ''):.0f}",
                f"€{t.get('price') or 0:.2f}" if t.get("price") else "—",
                f"€{t.get('total_value') or 0:.2f}" if t.get("total_value") else "—",
                status,
                f"€{pnl:+.2f}",
                t.get("reasoning") or "",
            ]
            for col, val in enumerate(vals):
                item = QTableWidgetItem(str(val))
                item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)

                # Colour coding
                if col == 2:  # Action
                    item.setForeground(
                        QColor("#4caf50") if action == "BUY" else QColor("#f44336")
                    )
                    item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                elif col == 8:  # P&L
                    item.setForeground(
                        QColor("#4caf50") if pnl >= 0 else QColor("#f44336")
                    )
                elif col == 7:  # Status
                    if status == "filled":
                        item.setForeground(QColor("#4caf50"))
                    elif status == "submitted":
                        item.setForeground(QColor("#ff9800"))

                self._table.setItem(row, col, item)

    def add_trade(self, trade_result: dict):
        """Prepend a just-executed trade without reloading everything."""
        self.refresh()
