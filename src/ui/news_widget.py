"""News feed + Claude analysis panel."""
from datetime import datetime

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QTextEdit,
    QLabel, QPushButton, QFrame,
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont


class NewsWidget(QWidget):
    analyse_requested = pyqtSignal()  # emitted when user clicks Analyse Now

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list = []
        self._build()

    def _build(self):
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)

        # Header
        hdr = QHBoxLayout()
        lbl = QLabel("News Feed")
        lbl.setFont(QFont("Segoe UI", 11, QFont.Bold))
        self._status_lbl = QLabel("Waiting for first fetch…")
        self._status_lbl.setStyleSheet("color:#888; font-size:11px;")
        self._analyse_btn = QPushButton("Analyse Now")
        self._analyse_btn.setToolTip("Ask Claude to analyse current news immediately")
        self._analyse_btn.clicked.connect(self.analyse_requested.emit)
        hdr.addWidget(lbl)
        hdr.addStretch()
        hdr.addWidget(self._status_lbl)
        hdr.addWidget(self._analyse_btn)
        lo.addLayout(hdr)

        # Splitter: list | detail
        splitter = QSplitter(Qt.Horizontal)

        self._list = QListWidget()
        self._list.setAlternatingRowColors(True)
        self._list.currentRowChanged.connect(self._show_detail)
        splitter.addWidget(self._list)

        detail_frame = QFrame()
        df = QVBoxLayout(detail_frame)
        df.setContentsMargins(6, 0, 0, 0)

        self._title_lbl = QLabel()
        self._title_lbl.setWordWrap(True)
        self._title_lbl.setFont(QFont("Segoe UI", 10, QFont.Bold))
        self._title_lbl.setStyleSheet("color:#dcdcdc;")

        # Publication date — big, prominent
        self._pub_lbl = QLabel()
        self._pub_lbl.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self._pub_lbl.setStyleSheet("color:#429bff; letter-spacing:1px;")

        # Source + fetched time — small, muted
        self._meta_lbl = QLabel()
        self._meta_lbl.setStyleSheet("color:#555; font-size:10px;")

        self._summary_box = QTextEdit()
        self._summary_box.setReadOnly(True)
        self._summary_box.setStyleSheet(
            "background:#1a1a1a; border:none; color:#bbb; font-size:11px;"
        )

        df.addWidget(self._title_lbl)
        df.addWidget(self._pub_lbl)
        df.addWidget(self._meta_lbl)
        df.addWidget(self._summary_box)
        splitter.addWidget(detail_frame)

        splitter.setSizes([260, 440])
        lo.addWidget(splitter)

        # Analysis result area
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color:#2a2a2a;")
        lo.addWidget(sep)

        analysis_hdr = QLabel("Claude Analysis")
        analysis_hdr.setFont(QFont("Segoe UI", 10, QFont.Bold))
        lo.addWidget(analysis_hdr)

        self._analysis_box = QTextEdit()
        self._analysis_box.setReadOnly(True)
        self._analysis_box.setMaximumHeight(120)
        self._analysis_box.setPlaceholderText(
            "Analysis will appear here after Claude processes the news…"
        )
        lo.addWidget(self._analysis_box)

    # ── Public API ────────────────────────────────────────────────────────────

    def add_news(self, items: list):
        """Prepend new news items to the list."""
        for item in items:
            self._items.insert(0, item)

        # Keep list manageable
        self._items = self._items[:200]
        self._refresh_list()
        ts = datetime.now().strftime("%H:%M:%S")
        self.set_status(f"Updated {ts} — {len(self._items)} articles")

    def set_status(self, text: str):
        self._status_lbl.setText(text)

    def show_analysis(self, result: dict):
        sentiment   = result.get("sentiment", "neutral").upper()
        confidence  = result.get("confidence", 0.0)
        analysis    = result.get("analysis", "")
        trades      = result.get("trades", [])

        sent_color = {
            "BULLISH": "#4caf50",
            "BEARISH": "#f44336",
            "NEUTRAL": "#ff9800",
        }.get(sentiment, "#888")

        lines = [
            f'<span style="color:{sent_color};font-weight:bold;">'
            f'{sentiment}</span>  '
            f'<span style="color:#888;">confidence {confidence:.0%}</span><br>',
            analysis,
        ]
        if trades:
            lines.append("<br><b>Proposed trades:</b>")
            for t in trades:
                act   = t.get("action", "").upper()
                color = "#4caf50" if act == "BUY" else "#f44336"
                lines.append(
                    f'&nbsp;&nbsp;<span style="color:{color};">{act}</span> '
                    f'{t.get("ticker","")} x{t.get("quantity","")} — '
                    f'{t.get("reasoning","")}'
                )
        else:
            lines.append("<br><i style='color:#666;'>No trades proposed.</i>")

        self._analysis_box.setHtml("<br>".join(lines))

    # ── Internal ─────────────────────────────────────────────────────────────

    def _refresh_list(self):
        self._list.clear()
        for item in self._items:
            title     = item.get("title", "")
            src_name  = item.get("source_name", item.get("source", ""))
            src_color = item.get("source_color", "#888")
            pub       = item.get("published", "")
            tooltip   = f"[{src_name}]  {pub}" if pub else f"[{src_name}]"

            li = QListWidgetItem(f"● {title}")
            li.setToolTip(tooltip)
            li.setForeground(QColor(src_color))
            self._list.addItem(li)

    def _show_detail(self, row: int):
        if row < 0 or row >= len(self._items):
            return
        item = self._items[row]
        self._title_lbl.setText(item.get("title", ""))

        # Publication date — large blue
        pub = item.get("published") or ""
        self._pub_lbl.setText(pub if pub else "Publication date unavailable")

        # Source + fetched time — small grey
        src       = item.get("source_name", item.get("source", ""))
        fetched   = item.get("fetched_at", item.get("timestamp", ""))[:19].replace("T", " ")
        self._meta_lbl.setText(f"{src}   ·   fetched {fetched}")

        self._summary_box.setPlainText(
            item.get("summary") or "No summary available."
        )
