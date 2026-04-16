"""
Trading engine — bridges AI signals → IBKR orders (or simulation).
Three modes: simulation | paper | live
"""
from typing import Dict, List, Optional
from PyQt5.QtCore import QObject, pyqtSignal


# ── Simulation portfolio ─────────────────────────────────────────────────────

# Default prices for common tickers (used only in simulation when no live price)
_SIM_PRICES: Dict[str, float] = {
    "AAPL": 175.0, "MSFT": 382.0, "GOOGL": 165.0, "AMZN": 188.0,
    "TSLA": 200.0, "META": 485.0, "NVDA": 860.0,  "NFLX": 630.0,
    "JPM":  198.0, "GS":   445.0, "BAC":   35.0,   "WFC":   57.0,
    "XOM":  106.0, "CVX":  157.0, "V":     280.0,   "MA":    475.0,
    "UNH":  530.0, "JNJ":  152.0, "PG":    165.0,   "KO":     60.0,
}


class SimPortfolio:
    def __init__(self, starting_cash: float = 250.0):
        self.cash          = starting_cash
        self.starting_cash = starting_cash
        self.positions: Dict[str, Dict] = {}
        self._prices: Dict[str, float]  = dict(_SIM_PRICES)

    # prices ──────────────────────────────────────────────────────────────────

    def get_price(self, ticker: str) -> float:
        return self._prices.get(ticker, 100.0)

    def set_price(self, ticker: str, price: float):
        self._prices[ticker] = price

    # orders ──────────────────────────────────────────────────────────────────

    def buy(self, ticker: str, qty: float, price: float) -> Dict:
        cost = qty * price
        if cost > self.cash:
            return {
                "success": False,
                "reason":  f"Insufficient cash — need €{cost:.2f}, have €{self.cash:.2f}",
            }
        self.cash -= cost
        pos = self.positions.get(ticker)
        if pos:
            total_qty  = pos["quantity"] + qty
            total_cost = pos["quantity"] * pos["avg_cost"] + cost
            self.positions[ticker] = {
                "quantity": total_qty,
                "avg_cost": total_cost / total_qty,
            }
        else:
            self.positions[ticker] = {"quantity": qty, "avg_cost": price}
        return {"success": True, "cost": cost, "price": price}

    def sell(self, ticker: str, qty: float, price: float) -> Dict:
        pos = self.positions.get(ticker)
        if not pos or pos["quantity"] < qty:
            have = pos["quantity"] if pos else 0
            return {
                "success": False,
                "reason":  f"Insufficient shares — need {qty}, have {have}",
            }
        proceeds = qty * price
        pnl      = (price - pos["avg_cost"]) * qty
        self.cash                  += proceeds
        self.positions[ticker]["quantity"] -= qty
        if self.positions[ticker]["quantity"] <= 0.001:
            del self.positions[ticker]
        return {"success": True, "proceeds": proceeds, "pnl": pnl, "price": price}

    # valuation ───────────────────────────────────────────────────────────────

    def total_value(self) -> float:
        return self.cash + sum(
            p["quantity"] * self.get_price(t)
            for t, p in self.positions.items()
        )

    def total_pnl(self) -> float:
        return self.total_value() - self.starting_cash

    def snapshot(self) -> Dict:
        return {
            "cash":        self.cash,
            "positions":   [
                {
                    "ticker":       t,
                    "quantity":     p["quantity"],
                    "avg_cost":     p["avg_cost"],
                    "market_price": self.get_price(t),
                    "market_value": p["quantity"] * self.get_price(t),
                    "pnl": (self.get_price(t) - p["avg_cost"]) * p["quantity"],
                }
                for t, p in self.positions.items()
            ],
            "total_value": self.total_value(),
            "total_pnl":   self.total_pnl(),
        }


# ── Trading engine ───────────────────────────────────────────────────────────

class TradingEngine(QObject):
    trade_executed   = pyqtSignal(dict)
    trade_failed     = pyqtSignal(str)
    portfolio_updated = pyqtSignal(dict)

    def __init__(self, config, database, ibkr_client=None):
        super().__init__()
        self.config  = config
        self.db      = database
        self.ibkr    = ibkr_client
        self.sim     = SimPortfolio(config.get("simulation_balance", 250.0))

        self._live_account:   Dict = {}
        self._live_positions: List = []

    # ── Mode helpers ─────────────────────────────────────────────────────────

    @property
    def mode(self) -> str:
        return self.config.get("trading_mode", "simulation")

    def update_live_account(self, data: dict):
        self._live_account = data

    def update_live_positions(self, positions: list):
        self._live_positions = positions

    # ── Portfolio snapshot ────────────────────────────────────────────────────

    def get_portfolio(self) -> Dict:
        if self.mode == "simulation":
            return self.sim.snapshot()

        # paper / live  — data comes from IBKR signals
        cash_key  = next(
            (k for k in ("CashBalance_BASE", "TotalCashValue_BASE")
             if k in self._live_account),
            None,
        )
        cash  = self._live_account.get(cash_key, 0.0) if cash_key else 0.0
        total = self._live_account.get("NetLiquidation_BASE", cash)
        pnl   = self._live_account.get("UnrealizedPnL_BASE", 0.0)
        return {
            "cash":        cash,
            "positions":   self._live_positions,
            "total_value": total,
            "total_pnl":   pnl,
        }

    # ── Trade execution ───────────────────────────────────────────────────────

    def execute_trades(self, trades: List[Dict]) -> List[Dict]:
        results = []
        for t in trades:
            res = self._execute_one(t)
            results.append(res)
            if res.get("success"):
                self.trade_executed.emit(res)
            else:
                self.trade_failed.emit(res.get("reason", "Unknown error"))

        # Persist snapshot
        pf = self.get_portfolio()
        self.db.save_snapshot(
            mode        = self.mode,
            cash        = pf["cash"],
            positions   = pf["positions"],
            total_value = pf["total_value"],
            total_pnl   = pf.get("total_pnl", 0),
        )
        self.portfolio_updated.emit(pf)
        return results

    def _execute_one(self, trade: Dict) -> Dict:
        action     = trade.get("action", "").lower()
        ticker     = trade.get("ticker", "")
        quantity   = float(trade.get("quantity", 0))
        exchange   = trade.get("exchange", "SMART")
        currency   = trade.get("currency", "USD")
        order_type = trade.get("order_type", "market")
        reasoning  = trade.get("reasoning", "")

        if not ticker or quantity <= 0:
            return {"success": False, "reason": "Invalid parameters", "trade": trade}

        if self.mode == "simulation":
            price = self.sim.get_price(ticker)
            if action == "buy":
                res = self.sim.buy(ticker, quantity, price)
            elif action == "sell":
                res = self.sim.sell(ticker, quantity, price)
            else:
                return {"success": False, "reason": f"Unknown action: {action}", "trade": trade}

            if res["success"]:
                self.db.insert_trade(
                    mode        = self.mode,
                    action      = action,
                    ticker      = ticker,
                    quantity    = quantity,
                    price       = price,
                    total_value = quantity * price,
                    order_type  = order_type,
                    status      = "filled",
                    reasoning   = reasoning,
                )
            return {
                **res,
                "trade":    trade,
                "mode":     self.mode,
                "ticker":   ticker,
                "action":   action,
                "quantity": quantity,
                "price":    price,
            }

        else:
            # paper / live
            if not self.ibkr or not self.ibkr.is_connected:
                return {
                    "success": False,
                    "reason":  "Not connected to IB Gateway",
                    "trade":   trade,
                }
            order_id = self.ibkr.place_order(
                action     = action,
                ticker     = ticker,
                quantity   = quantity,
                exchange   = exchange,
                currency   = currency,
                order_type = order_type,
            )
            if order_id:
                self.db.insert_trade(
                    mode          = self.mode,
                    action        = action,
                    ticker        = ticker,
                    quantity      = quantity,
                    order_type    = order_type,
                    status        = "submitted",
                    reasoning     = reasoning,
                    ibkr_order_id = order_id,
                )
                return {
                    "success":  True,
                    "order_id": order_id,
                    "trade":    trade,
                    "mode":     self.mode,
                    "ticker":   ticker,
                    "action":   action,
                    "quantity": quantity,
                }
            return {"success": False, "reason": "Order placement failed", "trade": trade}

    # ── Simulation helpers ────────────────────────────────────────────────────

    def reset_simulation(self, balance: Optional[float] = None):
        if balance is None:
            balance = self.config.get("simulation_balance", 250.0)
        self.sim = SimPortfolio(balance)
        self.portfolio_updated.emit(self.sim.snapshot())
