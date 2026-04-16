import json
import os

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(_BASE, "config.json")

DEFAULTS = {
    "anthropic_api_key": "",
    "ibkr_host": "127.0.0.1",
    "ibkr_port_live": 4001,
    "ibkr_port_paper": 4002,
    "ibkr_client_id": 1,
    "trading_mode": "simulation",   # simulation | paper | live
    "auto_trade": False,
    "max_trade_size_eur": 50,
    "simulation_balance": 250.0,
    "news_refresh_interval": 300,
    "news_sources": ["reuters", "cnbc", "marketwatch", "yahoo_finance"],
}


class Config:
    def __init__(self):
        self._data = dict(DEFAULTS)
        self._load()

    def _load(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    self._data.update(json.load(f))
            except Exception:
                pass

    def save(self):
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(self._data, f, indent=2)
        except Exception as e:
            print(f"Config save error: {e}")

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        self.save()

    def __getitem__(self, key):
        return self._data[key]

    def __setitem__(self, key, value):
        self.set(key, value)
