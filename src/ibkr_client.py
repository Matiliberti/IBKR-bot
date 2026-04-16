"""
IBKR client — wraps ib_insync and runs its asyncio loop in a QThread.
Emits Qt signals so the GUI never blocks.
"""
import asyncio
import threading
from typing import Optional

from PyQt5.QtCore import QThread, pyqtSignal, QObject

try:
    from ib_insync import IB, Stock, MarketOrder, LimitOrder
    IB_AVAILABLE = True
except ImportError:
    IB_AVAILABLE = False

_BAR_SIZE_MAP = {
    "1 min":   "1 min",
    "5 mins":  "5 mins",
    "15 mins": "15 mins",
    "1 hour":  "1 hour",
    "1 day":   "1 day",
}


class IBKRSignals(QObject):
    connected       = pyqtSignal(bool, str)   # (success, message)
    account_update  = pyqtSignal(dict)
    position_update = pyqtSignal(list)
    order_filled    = pyqtSignal(dict)
    error           = pyqtSignal(str)


class IBKRClient(QThread):
    """
    Runs ib_insync in its own asyncio event loop inside a QThread.
    Call connect_to() to (re-)configure target and start.
    """

    def __init__(self):
        super().__init__()
        self.signals = IBKRSignals()
        self.host      = "127.0.0.1"
        self.port      = 4001
        self.client_id = 1

        self._ib: Optional[object] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._stop_evt = threading.Event()
        self._connected = False

    # ── Public API ───────────────────────────────────────────────────────────

    @property
    def is_connected(self):
        return self._connected and self._ib is not None

    def connect_to(self, host: str, port: int, client_id: int = 1):
        """Configure and (re-)start the connection thread."""
        self.stop()
        self.host      = host
        self.port      = port
        self.client_id = client_id
        self._stop_evt.clear()
        self.start()

    def stop(self):
        self._stop_evt.set()
        self.wait(4000)   # let the async loop exit cleanly via _stop_evt

    def place_order(self, action: str, ticker: str, quantity: float,
                    exchange: str = "SMART", currency: str = "USD",
                    order_type: str = "market",
                    limit_price: float = None) -> Optional[int]:
        """Thread-safe order placement. Returns IBKR order ID or None."""
        if not self.is_connected or not IB_AVAILABLE:
            return None
        future = asyncio.run_coroutine_threadsafe(
            self._place_order_async(action, ticker, quantity,
                                    exchange, currency, order_type, limit_price),
            self._loop,
        )
        try:
            return future.result(timeout=15)
        except Exception as e:
            self.signals.error.emit(f"Order error: {e}")
            return None

    def get_historical_bars(self, ticker: str, bar_size: str = "5 mins",
                            duration: str = "5 D", exchange: str = "SMART",
                            currency: str = "USD") -> list:
        """
        Fetch historical OHLCV bars from IBKR.
        Returns a list of dicts: {date, open, high, low, close, volume}.
        """
        if not self.is_connected or not IB_AVAILABLE:
            return []
        future = asyncio.run_coroutine_threadsafe(
            self._get_historical_bars_async(
                ticker, bar_size, duration, exchange, currency
            ),
            self._loop,
        )
        try:
            return future.result(timeout=30)
        except Exception as e:
            self.signals.error.emit(f"Historical data error: {e}")
            return []

    def get_market_price(self, ticker: str, exchange: str = "SMART",
                         currency: str = "USD") -> Optional[float]:
        """Fetch last/close price. Returns None on failure."""
        if not self.is_connected or not IB_AVAILABLE:
            return None
        future = asyncio.run_coroutine_threadsafe(
            self._get_price_async(ticker, exchange, currency),
            self._loop,
        )
        try:
            return future.result(timeout=15)
        except Exception:
            return None

    # ── QThread entry point ──────────────────────────────────────────────────

    def run(self):
        if not IB_AVAILABLE:
            self.signals.error.emit(
                "ib_insync not installed — run: pip install ib_insync"
            )
            return

        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)

        try:
            self._loop.run_until_complete(self._async_main())
        except Exception as e:
            self.signals.error.emit(f"IBKR thread error: {e}")
        finally:
            self._connected = False
            self.signals.connected.emit(False, "Disconnected")
            try:
                self._loop.close()
            except Exception:
                pass

    # ── Async internals ──────────────────────────────────────────────────────

    async def _async_main(self):
        self._ib = IB()
        try:
            await self._ib.connectAsync(
                self.host, self.port, clientId=self.client_id, timeout=10
            )
            self._connected = True
            self.signals.connected.emit(
                True, f"Connected  ({self.host}:{self.port})"
            )
            self._ib.orderStatusEvent += self._on_order_status
            self._ib.errorEvent       += self._on_ib_error

            while not self._stop_evt.is_set():
                await self._push_account()
                await asyncio.sleep(5)

        except ConnectionRefusedError:
            self.signals.connected.emit(
                False,
                f"Cannot connect to IB Gateway at {self.host}:{self.port}.\n"
                "Make sure IB Gateway is running and API connections are enabled.",
            )
        except asyncio.TimeoutError:
            self.signals.connected.emit(False, "Connection timed out.")
        except Exception as e:
            self.signals.connected.emit(False, f"Connection failed: {e}")
        finally:
            try:
                if self._ib and self._ib.isConnected():
                    self._ib.disconnect()
            except Exception:
                pass

    async def _push_account(self):
        if not self._ib or not self._ib.isConnected():
            return
        try:
            acct: dict = {}
            for av in self._ib.accountValues():
                if av.tag in (
                    "CashBalance", "NetLiquidation",
                    "UnrealizedPnL", "RealizedPnL",
                    "TotalCashValue", "AvailableFunds",
                ):
                    key = f"{av.tag}_{av.currency or 'BASE'}"
                    try:
                        acct[key] = float(av.value)
                    except ValueError:
                        pass
            self.signals.account_update.emit(acct)

            positions = []
            for item in self._ib.portfolio():
                positions.append(
                    {
                        "ticker":        item.contract.symbol,
                        "exchange":      item.contract.exchange,
                        "currency":      item.contract.currency,
                        "quantity":      item.position,
                        "avg_cost":      item.averageCost,
                        "market_price":  item.marketPrice,
                        "market_value":  item.marketValue,
                        "pnl":           item.unrealizedPNL,
                    }
                )
            self.signals.position_update.emit(positions)
        except Exception as e:
            self.signals.error.emit(f"Account refresh error: {e}")

    async def _place_order_async(self, action, ticker, quantity,
                                 exchange, currency, order_type, limit_price):
        contract = Stock(ticker, exchange, currency)
        await self._ib.qualifyContractsAsync(contract)
        if order_type == "market":
            order = MarketOrder(action.upper(), quantity)
        else:
            order = LimitOrder(action.upper(), quantity, limit_price)
        trade = self._ib.placeOrder(contract, order)
        return trade.order.orderId

    async def _get_historical_bars_async(self, ticker, bar_size, duration,
                                          exchange, currency) -> list:
        contract = Stock(ticker, exchange, currency)
        await self._ib.qualifyContractsAsync(contract)
        bars = await self._ib.reqHistoricalDataAsync(
            contract,
            endDateTime    = "",
            durationStr    = duration,
            barSizeSetting = bar_size,
            whatToShow     = "TRADES",
            useRTH         = True,
            formatDate     = 1,
        )
        return [
            {
                "date":   str(bar.date),
                "open":   bar.open,
                "high":   bar.high,
                "low":    bar.low,
                "close":  bar.close,
                "volume": bar.volume,
            }
            for bar in bars
        ]

    async def _get_price_async(self, ticker, exchange, currency):
        contract = Stock(ticker, exchange, currency)
        await self._ib.qualifyContractsAsync(contract)
        tk = self._ib.reqMktData(contract, "", False, False)
        await asyncio.sleep(2)
        price = tk.last or tk.close or tk.bid
        self._ib.cancelMktData(contract)
        return price

    # ── Event handlers ───────────────────────────────────────────────────────

    def _on_order_status(self, trade):
        if trade.orderStatus.status in ("Filled", "PartiallyFilled"):
            self.signals.order_filled.emit(
                {
                    "order_id":       trade.order.orderId,
                    "ticker":         trade.contract.symbol,
                    "action":         trade.order.action,
                    "quantity":       trade.orderStatus.filled,
                    "avg_fill_price": trade.orderStatus.avgFillPrice,
                    "status":         trade.orderStatus.status,
                }
            )

    def _on_ib_error(self, req_id, error_code, error_string, contract):
        # 2104/2106/2158 are harmless data-farm messages
        if error_code not in (2104, 2106, 2158, 2119, 2100):
            self.signals.error.emit(f"IB [{error_code}]: {error_string}")
