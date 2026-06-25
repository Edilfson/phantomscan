"""SQLite kalıcı durum katmanı.

Tek dosya (data/phantomscan.db) tüm botların ve agent'ların paylaştığı durum:
- trades: her simüle alış/satış (denetlenebilir geçmiş)
- positions: açık pozisyonlar (kapanınca silinir; geçmiş trades'te kalır)
- portfolio_snapshots: zaman serisi PnL takibi (dashboard + Strategy Optimizer)
- signals: botların ürettiği sinyaller (girilsin girilmesin — analiz için)
- agent_changes: agent'ların yaptığı kod/konfig değişikliği günlüğü (geri alınabilir)
- error_log: çalışma zamanı hataları (Reliability Engineer tarar)

Çağrılar senkron tutulur (lokal SQLite hızlıdır). asyncio runner kısa bloklayan
çağrılar yapar; thread güvenliği için tek bağlantı + kilit kullanılır.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from typing import Any, Optional

from .config import db_path
from .models import Fill, Position, Side

_conn: Optional[sqlite3.Connection] = None
_lock = threading.Lock()


SCHEMA = """
CREATE TABLE IF NOT EXISTS trades (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    bot           TEXT NOT NULL,
    side          TEXT NOT NULL,
    token_address TEXT NOT NULL,
    symbol        TEXT,
    qty           REAL,
    fill_price    REAL,
    gross_usd     REAL,
    fees_usd      REAL,
    net_usd       REAL,
    realized_pnl  REAL DEFAULT 0,
    success       INTEGER,
    reason        TEXT,
    ts            REAL
);

CREATE TABLE IF NOT EXISTS positions (
    bot              TEXT NOT NULL,
    token_address    TEXT NOT NULL,
    symbol           TEXT,
    qty              REAL,
    avg_entry_price  REAL,
    cost_basis_usd   REAL,
    opened_at        REAL,
    realized_pnl_usd REAL DEFAULT 0,
    peak_price       REAL DEFAULT 0,
    tiers_hit        TEXT DEFAULT '',
    meta             TEXT DEFAULT '{}',
    PRIMARY KEY (bot, token_address)
);

CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    bot             TEXT NOT NULL,
    cash_usd        REAL,
    positions_value REAL,
    equity_usd      REAL,
    realized_pnl    REAL,
    unrealized_pnl  REAL,
    open_positions  INTEGER,
    ts              REAL
);

CREATE TABLE IF NOT EXISTS signals (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    bot           TEXT NOT NULL,
    token_address TEXT,
    symbol        TEXT,
    kind          TEXT,
    acted         INTEGER DEFAULT 0,
    detail        TEXT,
    ts            REAL
);

CREATE TABLE IF NOT EXISTS agent_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    agent       TEXT NOT NULL,
    target      TEXT,
    summary     TEXT,
    diff        TEXT,
    revertable  INTEGER DEFAULT 1,
    ts          REAL
);

CREATE TABLE IF NOT EXISTS error_log (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    source    TEXT,
    level     TEXT,
    message   TEXT,
    ts        REAL
);

CREATE INDEX IF NOT EXISTS idx_trades_bot_ts ON trades(bot, ts);
CREATE INDEX IF NOT EXISTS idx_snap_bot_ts ON portfolio_snapshots(bot, ts);
"""


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(db_path(), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL;")
        _conn.execute("PRAGMA synchronous=NORMAL;")
    return _conn


def init_db() -> None:
    with _lock:
        conn = get_conn()
        conn.executescript(SCHEMA)
        conn.commit()


# --------------------------------------------------------------------------- #
# Trades
# --------------------------------------------------------------------------- #
def record_trade(fill: Fill, realized_pnl: float = 0.0) -> None:
    with _lock:
        conn = get_conn()
        conn.execute(
            """INSERT INTO trades
               (bot, side, token_address, symbol, qty, fill_price, gross_usd,
                fees_usd, net_usd, realized_pnl, success, reason, ts)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                fill.bot, fill.side.value, fill.token_address, fill.symbol,
                fill.qty, fill.fill_price, fill.gross_usd, fill.fees_usd,
                fill.net_usd, realized_pnl, int(fill.success), fill.reason, fill.ts,
            ),
        )
        conn.commit()


# --------------------------------------------------------------------------- #
# Positions
# --------------------------------------------------------------------------- #
def upsert_position(pos: Position) -> None:
    row = pos.to_row()
    with _lock:
        conn = get_conn()
        conn.execute(
            """INSERT INTO positions
               (bot, token_address, symbol, qty, avg_entry_price, cost_basis_usd,
                opened_at, realized_pnl_usd, peak_price, tiers_hit, meta)
               VALUES (:bot,:token_address,:symbol,:qty,:avg_entry_price,:cost_basis_usd,
                       :opened_at,:realized_pnl_usd,:peak_price,:tiers_hit,:meta)
               ON CONFLICT(bot, token_address) DO UPDATE SET
                 qty=excluded.qty,
                 avg_entry_price=excluded.avg_entry_price,
                 cost_basis_usd=excluded.cost_basis_usd,
                 realized_pnl_usd=excluded.realized_pnl_usd,
                 peak_price=excluded.peak_price,
                 tiers_hit=excluded.tiers_hit,
                 meta=excluded.meta""",
            row,
        )
        conn.commit()


def delete_position(bot: str, token_address: str) -> None:
    with _lock:
        conn = get_conn()
        conn.execute(
            "DELETE FROM positions WHERE bot=? AND token_address=?",
            (bot, token_address),
        )
        conn.commit()


def load_positions(bot: str) -> list[dict[str, Any]]:
    with _lock:
        conn = get_conn()
        cur = conn.execute("SELECT * FROM positions WHERE bot=?", (bot,))
        return [dict(r) for r in cur.fetchall()]


# --------------------------------------------------------------------------- #
# Snapshots
# --------------------------------------------------------------------------- #
def record_snapshot(bot: str, cash: float, pos_value: float, realized: float,
                    unrealized: float, open_positions: int) -> None:
    with _lock:
        conn = get_conn()
        conn.execute(
            """INSERT INTO portfolio_snapshots
               (bot, cash_usd, positions_value, equity_usd, realized_pnl,
                unrealized_pnl, open_positions, ts)
               VALUES (?,?,?,?,?,?,?,?)""",
            (bot, cash, pos_value, cash + pos_value, realized, unrealized,
             open_positions, time.time()),
        )
        conn.commit()


def latest_snapshot(bot: str) -> Optional[dict[str, Any]]:
    with _lock:
        conn = get_conn()
        cur = conn.execute(
            "SELECT * FROM portfolio_snapshots WHERE bot=? ORDER BY ts DESC LIMIT 1",
            (bot,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


# --------------------------------------------------------------------------- #
# Signals / agent_changes / errors
# --------------------------------------------------------------------------- #
def record_signal(bot: str, token_address: str, symbol: str, kind: str,
                  acted: bool, detail: str) -> None:
    with _lock:
        conn = get_conn()
        conn.execute(
            """INSERT INTO signals (bot, token_address, symbol, kind, acted, detail, ts)
               VALUES (?,?,?,?,?,?,?)""",
            (bot, token_address, symbol, kind, int(acted), detail, time.time()),
        )
        conn.commit()


def record_agent_change(agent: str, target: str, summary: str,
                        diff: str = "", revertable: bool = True) -> None:
    with _lock:
        conn = get_conn()
        conn.execute(
            """INSERT INTO agent_changes (agent, target, summary, diff, revertable, ts)
               VALUES (?,?,?,?,?,?)""",
            (agent, target, summary, diff, int(revertable), time.time()),
        )
        conn.commit()


def record_error(source: str, level: str, message: str) -> None:
    with _lock:
        conn = get_conn()
        conn.execute(
            "INSERT INTO error_log (source, level, message, ts) VALUES (?,?,?,?)",
            (source, level, message, time.time()),
        )
        conn.commit()


# --------------------------------------------------------------------------- #
# Analitik yardımcılar (agent'lar kullanır)
# --------------------------------------------------------------------------- #
def closed_trade_stats(bot: str, since_ts: float = 0.0) -> dict[str, Any]:
    """Bir bot için kapanan satışlardan kazanç istatistikleri (realized PnL bazlı)."""
    with _lock:
        conn = get_conn()
        cur = conn.execute(
            """SELECT realized_pnl FROM trades
               WHERE bot=? AND side='sell' AND success=1 AND ts>=?""",
            (bot, since_ts),
        )
        pnls = [r["realized_pnl"] for r in cur.fetchall()]
    if not pnls:
        return {"trades": 0, "win_rate": 0.0, "total_pnl": 0.0,
                "avg_win": 0.0, "avg_loss": 0.0}
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    return {
        "trades": len(pnls),
        "win_rate": len(wins) / len(pnls),
        "total_pnl": sum(pnls),
        "avg_win": (sum(wins) / len(wins)) if wins else 0.0,
        "avg_loss": (sum(losses) / len(losses)) if losses else 0.0,
    }
