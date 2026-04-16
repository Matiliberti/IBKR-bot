"""
Trade approval dialog — shown when auto_trade is OFF.
Displays all pending trades and lets the user approve/reject each one.
"""
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QTextEdit, QCheckBox,
    QHeaderView, QAbstractItemView, QFrame,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont


class ApprovalDialog(QDialog):
    def __init__(self, trades: list, analysis: str, parent=None):
        super().__init__(parent)
        self.all_trades = trades
        self.approved   = []
        self._checks    = []
        self._build_ui(analysis)

    def _build_ui(self, analysis: str):
        self.setWindowTitle("Trade Approval Required")
        self.setMinimumWidth(680)
        self.setMinimumHeight(480)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Analysis box
        if analysis:
            lbl = QLabel("Claude's Analysis")
            lbl.setFont(QFont("Segoe UI", 10, QFont.Bold))
            layout.addWidget(lbl)

            box = QTextEdit()
            box.setReadOnly(True)
            box.setPlainText(analysis)
            box.setMaximumHeight(90)
            layout.addWidget(box)

        # Table of proposed trades
        lbl2 = QLabel("Proposed Trades  (tick to approve)")
        lbl2.setFont(QFont("Segoe UI", 10, QFont.Bold))
        layout.addWidget(lbl2)

        self._table = QTableWidget(len(self.all_trades), 6)
        self._table.setHorizontalHeaderLabels(
            ["", "Action", "Ticker", "Qty", "Type", "Reasoning"]
        )
        self._table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self._table.setSelectionMode(QAbstractItemView.NoSelection)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        for row, t in enumerate(self.all_trades):
            cb = QCheckBox()
            cb.setChecked(True)
            cb.setStyleSheet("QCheckBox { margin-left: 8px; }")
            self._checks.append(cb)
            self._table.setCellWidget(row, 0, cb)

            action = t.get("action", "").upper()
            color  = QColor("#4caf50") if action == "BUY" else QColor("#f44336")

            for col, val in enumerate([
                action,
                t.get("ticker", ""),
                str(t.get("quantity", "")),
                t.get("order_type", "market"),
                t.get("reasoning", ""),
            ], 1):
                item = QTableWidgetItem(val)
                if col == 1:
                    item.setForeground(color)
                    item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                self._table.setItem(row, col, item)

        self._table.resizeColumnsToContents()
        layout.addWidget(self._table)

        # Select all / none
        sel_row = QHBoxLayout()
        btn_all  = QPushButton("Select All")
        btn_none = QPushButton("Select None")
        btn_all.clicked.connect(lambda: [c.setChecked(True)  for c in self._checks])
        btn_none.clicked.connect(lambda: [c.setChecked(False) for c in self._checks])
        sel_row.addWidget(btn_all)
        sel_row.addWidget(btn_none)
        sel_row.addStretch()
        layout.addLayout(sel_row)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #3a3a3a;")
        layout.addWidget(sep)

        # Confirm / Cancel
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn  = QPushButton("Cancel — skip all trades")
        confirm_btn = QPushButton("Execute selected trades")
        confirm_btn.setStyleSheet(
            "QPushButton { background:#1a6e2e; border:1px solid #2e9e4e; "
            "color:#fff; padding:8px 20px; border-radius:4px; font-weight:bold; }"
            "QPushButton:hover { background:#237a38; }"
        )
        cancel_btn.clicked.connect(self.reject)
        confirm_btn.clicked.connect(self._on_confirm)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(confirm_btn)
        layout.addLayout(btn_row)

    def _on_confirm(self):
        self.approved = [
            t for t, cb in zip(self.all_trades, self._checks) if cb.isChecked()
        ]
        self.accept()
