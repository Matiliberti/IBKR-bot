"""Settings dialog — API key, IBKR connection, trading parameters."""
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QHBoxLayout,
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox,
    QPushButton, QLabel, QGroupBox, QCheckBox,
    QDialogButtonBox, QTabWidget, QWidget,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont


class SettingsDialog(QDialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Settings")
        self.setMinimumWidth(500)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)

        tabs = QTabWidget()

        # ── API tab ───────────────────────────────────────────────────────────
        api_tab = QWidget()
        af = QFormLayout(api_tab)
        af.setRowWrapPolicy(QFormLayout.WrapLongRows)
        af.setVerticalSpacing(12)

        self._api_key = QLineEdit(self.config.get("anthropic_api_key", ""))
        self._api_key.setPlaceholderText("sk-ant-…")
        self._api_key.setEchoMode(QLineEdit.Password)

        show_btn = QPushButton("Show")
        show_btn.setMaximumWidth(60)
        show_btn.setCheckable(True)
        show_btn.toggled.connect(
            lambda on: self._api_key.setEchoMode(
                QLineEdit.Normal if on else QLineEdit.Password
            )
        )
        key_row = QHBoxLayout()
        key_row.addWidget(self._api_key)
        key_row.addWidget(show_btn)

        af.addRow("Anthropic API key:", key_row)
        af.addRow(
            QLabel(
                '<a href="https://console.anthropic.com/settings/keys" '
                'style="color:#429bff;">Get your key at console.anthropic.com</a>'
            )
        )

        # WSJ credentials
        af.addRow(QLabel(""))   # spacer
        wsj_lbl = QLabel("Wall Street Journal")
        wsj_lbl.setStyleSheet("color:#c8a951; font-weight:bold;")
        af.addRow(wsj_lbl)

        self._wsj_email = QLineEdit(self.config.get("wsj_email", ""))
        self._wsj_email.setPlaceholderText("your@email.com")
        af.addRow("WSJ email:", self._wsj_email)

        self._wsj_password = QLineEdit(self.config.get("wsj_password", ""))
        self._wsj_password.setEchoMode(QLineEdit.Password)
        self._wsj_password.setPlaceholderText("WSJ password")
        show_wsj = QPushButton("Show")
        show_wsj.setMaximumWidth(60)
        show_wsj.setCheckable(True)
        show_wsj.toggled.connect(
            lambda on: self._wsj_password.setEchoMode(
                QLineEdit.Normal if on else QLineEdit.Password
            )
        )
        wsj_pw_row = QHBoxLayout()
        wsj_pw_row.addWidget(self._wsj_password)
        wsj_pw_row.addWidget(show_wsj)
        af.addRow("WSJ password:", wsj_pw_row)

        af.addRow(QLabel(
            '<span style="color:#888; font-size:11px;">'
            'WSJ articles are weighted higher than other sources by Claude.</span>'
        ))

        tabs.addTab(api_tab, "API Keys")

        # ── IBKR tab ──────────────────────────────────────────────────────────
        ibkr_tab = QWidget()
        ibf = QFormLayout(ibkr_tab)
        ibf.setVerticalSpacing(12)

        self._ibkr_host = QLineEdit(self.config.get("ibkr_host", "127.0.0.1"))
        self._port_live = QSpinBox()
        self._port_live.setRange(1000, 65535)
        self._port_live.setValue(self.config.get("ibkr_port_live", 4001))

        self._port_paper = QSpinBox()
        self._port_paper.setRange(1000, 65535)
        self._port_paper.setValue(self.config.get("ibkr_port_paper", 4002))

        self._client_id = QSpinBox()
        self._client_id.setRange(1, 999)
        self._client_id.setValue(self.config.get("ibkr_client_id", 1))

        ibf.addRow("IB Gateway host:", self._ibkr_host)
        ibf.addRow("Live port:",        self._port_live)
        ibf.addRow("Paper port:",       self._port_paper)
        ibf.addRow("Client ID:",        self._client_id)

        note = QLabel(
            "IB Gateway default ports:\n"
            "  Live: 4001    Paper: 4002\n"
            "TWS default ports:\n"
            "  Live: 7496    Paper: 7497"
        )
        note.setStyleSheet("color:#888; font-size:11px;")
        ibf.addRow(note)
        tabs.addTab(ibkr_tab, "IB Gateway")

        # ── Trading tab ───────────────────────────────────────────────────────
        trade_tab = QWidget()
        tf = QFormLayout(trade_tab)
        tf.setVerticalSpacing(12)

        self._mode = QComboBox()
        self._mode.addItems(["simulation", "paper", "live"])
        self._mode.setCurrentText(self.config.get("trading_mode", "simulation"))

        self._max_trade = QDoubleSpinBox()
        self._max_trade.setRange(1, 10000)
        self._max_trade.setSuffix(" €")
        self._max_trade.setValue(self.config.get("max_trade_size_eur", 50))

        self._sim_balance = QDoubleSpinBox()
        self._sim_balance.setRange(1, 1_000_000)
        self._sim_balance.setSuffix(" €")
        self._sim_balance.setValue(self.config.get("simulation_balance", 250))

        self._news_interval = QSpinBox()
        self._news_interval.setRange(60, 3600)
        self._news_interval.setSuffix(" s")
        self._news_interval.setValue(self.config.get("news_refresh_interval", 300))

        tf.addRow("Default mode:",          self._mode)
        tf.addRow("Max single trade:",      self._max_trade)
        tf.addRow("Simulation balance:",    self._sim_balance)
        tf.addRow("News refresh interval:", self._news_interval)

        reset_btn = QPushButton("Reset Simulation Portfolio")
        reset_btn.setToolTip("Wipes virtual positions and resets cash to the balance above")
        reset_btn.clicked.connect(self._reset_sim)
        tf.addRow(reset_btn)

        tabs.addTab(trade_tab, "Trading")

        layout.addWidget(tabs)

        # ── Dialog buttons ────────────────────────────────────────────────────
        buttons = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._reset_requested = False

    # ── Slots ────────────────────────────────────────────────────────────────

    def _reset_sim(self):
        self._reset_requested = True
        self._sim_balance_for_reset = self._sim_balance.value()

    def _save(self):
        self.config.set("wsj_email",            self._wsj_email.text().strip())
        self.config.set("wsj_password",         self._wsj_password.text())
        self.config.set("anthropic_api_key",    self._api_key.text().strip())
        self.config.set("ibkr_host",            self._ibkr_host.text().strip())
        self.config.set("ibkr_port_live",       self._port_live.value())
        self.config.set("ibkr_port_paper",      self._port_paper.value())
        self.config.set("ibkr_client_id",       self._client_id.value())
        self.config.set("trading_mode",         self._mode.currentText())
        self.config.set("max_trade_size_eur",   self._max_trade.value())
        self.config.set("simulation_balance",   self._sim_balance.value())
        self.config.set("news_refresh_interval", self._news_interval.value())
        self.accept()
