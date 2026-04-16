import sqlite3
import os
import json
from datetime import datetime
import threading

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_FILE = os.path.join(_BASE, "data", "trades.db")

_DDL = """
CREATE TABLE IF NOT EXISTS trades (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     TEXT    NOT NULL,
    mode          TEXT    NOT NULL,
    action        TEXT    NOT NULL,
    ticker        TEXT    NOT NULL,
    quantity      REAL    NOT NULL,
    price         REAL,
    total_value   REAL,
    order_type    TEXT    DEFAULT 'market',
    status        TEXT    DEFAULT 'pending',
    pnl           REAL    DEFAULT 0,
    reasoning     TEXT,
    ibkr_order_id INTEGER
);

CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     TEXT    NOT NULL,
    mode          TEXT    NOT NULL,
    cash          REAL    NOT NULL,
    positions_json TEXT   NOT NULL,
    total_value   REAL    NOT NULL,
    total_pnl     REAL    DEFAULT 0
);

CREATE TABLE IF NOT EXISTS news_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT    NOT NULL,
    source      TEXT    NOT NULL,
    title       TEXT    NOT NULL,
    summary     TEXT,
    url         TEXT,
    tickers     TEXT,
    sentiment   TEXT,
    processed   INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS analysis_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT    NOT NULL,
    news_count  INTEGER,
    analysis    TEXT,
    trades_json TEXT,
    executed    INTEGER DEFAULT 0
);
"""


class Database:
    def __init__(self):
        os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_DDL)
        self._conn.commit()

    def _exec(self, sql, params=()):
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _fetch(self, sql, params=()):
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    # ── Trades ──────────────────────────────────────────────────────────────

    def insert_trade(self, mode, action, ticker, quantity, price=None,
                     total_value=None, order_type="market", status="pending",
                     reasoning=None, ibkr_order_id=None):
        cur = self._exec(
            """INSERT INTO trades
               (timestamp,mode,action,ticker,quantity,price,total_value,
                order_type,status,reasoning,ibkr_order_id)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (datetime.now().isoformat(), mode, action, ticker, quantity,
             price, total_value, order_type, status, reasoning, ibkr_order_id),
        )
        return cur.lastrowid

    def update_trade(self, trade_id, **kwargs):
        sets = ", ".join(f"{k}=?" for k in kwargs)
        vals = list(kwargs.values()) + [trade_id]
        self._exec(f"UPDATE trades SET {sets} WHERE id=?", vals)

    def get_trades(self, limit=200, mode=None):
        if mode:
            return self._fetch(
                "SELECT * FROM trades WHERE mode=? ORDER BY timestamp DESC LIMIT ?",
                (mode, limit),
            )
        return self._fetch(
            "SELECT * FROM trades ORDER BY timestamp DESC LIMIT ?", (limit,)
        )

    def get_total_pnl(self, mode=None):
        sql = "SELECT COALESCE(SUM(pnl),0) FROM trades WHERE status='filled'"
        params = ()
        if mode:
            sql += " AND mode=?"
            params = (mode,)
        with self._lock:
            return self._conn.execute(sql, params).fetchone()[0]

    # ── Portfolio snapshots ─────────────────────────────────────────────────

    def save_snapshot(self, mode, cash, positions, total_value, total_pnl=0):
        self._exec(
            """INSERT INTO portfolio_snapshots
               (timestamp,mode,cash,positions_json,total_value,total_pnl)
               VALUES (?,?,?,?,?,?)""",
            (datetime.now().isoformat(), mode, cash,
             json.dumps(positions), total_value, total_pnl),
        )

    def get_snapshots(self, limit=500, mode=None):
        if mode:
            return self._fetch(
                """SELECT * FROM portfolio_snapshots WHERE mode=?
                   ORDER BY timestamp ASC LIMIT ?""",
                (mode, limit),
            )
        return self._fetch(
            "SELECT * FROM portfolio_snapshots ORDER BY timestamp ASC LIMIT ?",
            (limit,),
        )

    # ── News ─────────────────────────────────────────────────────────────────

    def insert_news(self, source, title, summary=None, url=None,
                    tickers=None, sentiment=None):
        with self._lock:
            exists = self._conn.execute(
                "SELECT id FROM news_items WHERE title=?", (title,)
            ).fetchone()
            if exists:
                return None
            cur = self._conn.execute(
                """INSERT INTO news_items
                   (timestamp,source,title,summary,url,tickers,sentiment)
                   VALUES (?,?,?,?,?,?,?)""",
                (datetime.now().isoformat(), source, title, summary, url,
                 json.dumps(tickers) if tickers else None, sentiment),
            )
            self._conn.commit()
            return cur.lastrowid

    def get_news(self, limit=60, unprocessed_only=False):
        if unprocessed_only:
            return self._fetch(
                "SELECT * FROM news_items WHERE processed=0 ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            )
        return self._fetch(
            "SELECT * FROM news_items ORDER BY timestamp DESC LIMIT ?", (limit,)
        )

    def mark_news_processed(self, news_ids):
        with self._lock:
            for nid in news_ids:
                self._conn.execute(
                    "UPDATE news_items SET processed=1 WHERE id=?", (nid,)
                )
            self._conn.commit()

    # ── Analysis log ─────────────────────────────────────────────────────────

    def log_analysis(self, news_count, analysis, trades):
        self._exec(
            """INSERT INTO analysis_log
               (timestamp,news_count,analysis,trades_json)
               VALUES (?,?,?,?)""",
            (datetime.now().isoformat(), news_count, analysis, json.dumps(trades)),
        )
