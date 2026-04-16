"""
AI Analyst — sends news + portfolio context to Claude and returns
structured trade signals.
"""
import json
from typing import List, Dict

from PyQt5.QtCore import QThread, pyqtSignal

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

_SYSTEM = (
    "You are an expert algorithmic trader and financial analyst. "
    "Respond ONLY with a single valid JSON object — no markdown, no extra text."
)

_PROMPT = """Analyze the following financial news and portfolio, then decide whether any trades are warranted.

=== CURRENT PORTFOLIO ===
{portfolio}

=== RECENT NEWS ===
{news}

=== CONSTRAINTS ===
- Maximum single trade value: €{max_trade}
- Available cash: €{cash:.2f}
- Mode: {mode}
- WSJ articles are from a paid subscription and are the most reliable source — weight them significantly higher than other sources
- Only trade on clear, high-conviction catalysts
- Prefer liquid US large-caps (SMART exchange, USD)
- Be conservative — it is fine to return zero trades

Respond with this exact JSON schema:
{{
  "analysis": "<2-3 sentence market summary>",
  "sentiment": "bullish|bearish|neutral",
  "confidence": <0.0-1.0>,
  "trades": [
    {{
      "action":        "buy|sell",
      "ticker":        "<SYMBOL>",
      "exchange":      "SMART",
      "currency":      "USD",
      "quantity":      <integer>,
      "order_type":    "market",
      "reasoning":     "<one sentence>",
      "news_catalyst": "<which headline triggered this>"
    }}
  ]
}}"""


class AIAnalyst(QThread):
    analysis_complete = pyqtSignal(dict)
    error  = pyqtSignal(str)
    status = pyqtSignal(str)

    def __init__(self, api_key: str = ""):
        super().__init__()
        self.api_key = api_key
        self._client = None
        self._news: List[Dict] = []
        self._portfolio: Dict = {}
        self._config: Dict = {}

    def set_api_key(self, key: str):
        self.api_key = key
        self._client = None

    def analyze(self, news_items: List[Dict], portfolio: Dict, config: Dict):
        """Queue an analysis run (starts or re-uses the thread)."""
        self._news      = news_items
        self._portfolio = portfolio
        self._config    = config
        if not self.isRunning():
            self.start()

    # ── QThread ──────────────────────────────────────────────────────────────

    def run(self):
        if not self._news:
            self.status.emit("No news to analyse")
            return
        try:
            self.status.emit("Claude is analysing the news…")
            result = self._call_claude()
            self.analysis_complete.emit(result)
            self.status.emit("Analysis complete")
        except Exception as e:
            self.error.emit(str(e))

    # ── Internal ─────────────────────────────────────────────────────────────

    def _get_client(self):
        if not ANTHROPIC_AVAILABLE:
            raise RuntimeError(
                "anthropic SDK not installed — run: pip install anthropic"
            )
        if not self.api_key:
            raise RuntimeError(
                "Anthropic API key not set. Open Settings and enter your key."
            )
        if self._client is None:
            self._client = anthropic.Anthropic(api_key=self.api_key)
        return self._client

    def _call_claude(self) -> dict:
        client = self._get_client()

        # Format news — WSJ first and clearly marked, then others (cap at 20 total)
        wsj_items   = [i for i in self._news if i.get("source") == "wsj"]
        other_items = [i for i in self._news if i.get("source") != "wsj"]

        news_lines = ""
        counter = 1

        if wsj_items:
            news_lines += "=== WALL STREET JOURNAL (treat as highest priority) ===\n"
            for item in wsj_items[:8]:
                news_lines += f"{counter}. [WSJ] {item['title']}\n"
                if item.get("summary"):
                    news_lines += f"   {item['summary'][:300]}\n"
                news_lines += "\n"
                counter += 1

        remaining = max(0, 15 - len(wsj_items[:8]))
        if other_items and remaining > 0:
            news_lines += "=== OTHER SOURCES ===\n"
            for item in other_items[:remaining]:
                src = item.get("source_name", item.get("source", ""))
                news_lines += f"{counter}. [{src}] {item['title']}\n"
                if item.get("summary"):
                    news_lines += f"   {item['summary'][:200]}\n"
                news_lines += "\n"
                counter += 1

        # Format portfolio
        cash      = self._portfolio.get("cash", 0.0)
        positions = self._portfolio.get("positions", [])
        port_text = f"Cash: €{cash:.2f}\n"
        if positions:
            port_text += "Open positions:\n"
            for p in positions:
                port_text += (
                    f"  {p['ticker']}: {p['quantity']} shares "
                    f"@ avg €{p.get('avg_cost', 0):.2f}\n"
                )
        else:
            port_text += "No open positions.\n"

        prompt = _PROMPT.format(
            portfolio  = port_text,
            news       = news_lines or "No recent news.",
            max_trade  = self._config.get("max_trade_size_eur", 50),
            cash       = cash,
            mode       = self._config.get("trading_mode", "simulation"),
        )

        response = client.messages.create(
            model      = "claude-sonnet-4-6",   # change to opus for higher quality
            max_tokens = 1024,
            system     = _SYSTEM,
            messages   = [{"role": "user", "content": prompt}],
        )

        raw = response.content[0].text.strip()

        # Strip markdown code fences if present
        if "```" in raw:
            parts = raw.split("```")
            for part in parts:
                part = part.strip()
                if part.startswith("json"):
                    part = part[4:].strip()
                if part.startswith("{"):
                    raw = part
                    break

        result = json.loads(raw)
        result.setdefault("trades",     [])
        result.setdefault("analysis",   "")
        result.setdefault("sentiment",  "neutral")
        result.setdefault("confidence", 0.5)
        return result
