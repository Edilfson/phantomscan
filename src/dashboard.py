"""CLI dashboard — bot portföylerini, açık pozisyonları ve son işlemleri gösterir.

Kullanım:
    python -m src.dashboard          # tek seferlik rapor
    python -m src.dashboard --watch  # 10sn'de bir yenile
"""
from __future__ import annotations

import argparse
import time

from rich.console import Console
from rich.table import Table
from rich import box

from .core.config import load_settings
from .core import db

console = Console()
_START_CAP = load_settings().get("starting_capital", 10000.0)
_BOTS = ["sniper", "copytrader", "momentum"]


def _portfolio_table() -> Table:
    t = Table(title="PhantomScan — Portföy Özeti (PAPER)", box=box.ROUNDED)
    t.add_column("Bot")
    t.add_column("Nakit $", justify="right")
    t.add_column("Pozisyon $", justify="right")
    t.add_column("Equity $", justify="right")
    t.add_column("PnL $", justify="right")
    t.add_column("PnL %", justify="right")
    t.add_column("Açık", justify="right")

    for bot in _BOTS:
        snap = db.latest_snapshot(bot)
        if not snap:
            t.add_row(bot, f"{_START_CAP:,.0f}", "0", f"{_START_CAP:,.0f}",
                      "0", "0.0%", "0")
            continue
        equity = snap["equity_usd"]
        pnl = equity - _START_CAP
        pnl_pct = pnl / _START_CAP * 100
        color = "green" if pnl >= 0 else "red"
        t.add_row(
            bot,
            f"{snap['cash_usd']:,.0f}",
            f"{snap['positions_value']:,.0f}",
            f"{equity:,.0f}",
            f"[{color}]{pnl:+,.0f}[/{color}]",
            f"[{color}]{pnl_pct:+.1f}%[/{color}]",
            str(snap["open_positions"]),
        )
    return t


def _positions_table() -> Table:
    t = Table(title="Açık Pozisyonlar", box=box.SIMPLE)
    t.add_column("Bot")
    t.add_column("Sembol")
    t.add_column("Miktar", justify="right")
    t.add_column("Giriş $", justify="right")
    t.add_column("Maliyet $", justify="right")
    t.add_column("Realized $", justify="right")
    any_row = False
    for bot in _BOTS:
        for p in db.load_positions(bot):
            any_row = True
            t.add_row(bot, p["symbol"], f"{p['qty']:.4g}",
                      f"{p['avg_entry_price']:.6g}", f"{p['cost_basis_usd']:,.0f}",
                      f"{p['realized_pnl_usd']:+,.0f}")
    if not any_row:
        t.add_row("-", "açık pozisyon yok", "", "", "", "")
    return t


def _recent_trades_table(limit: int = 12) -> Table:
    t = Table(title=f"Son {limit} İşlem", box=box.SIMPLE)
    t.add_column("Bot")
    t.add_column("Yön")
    t.add_column("Sembol")
    t.add_column("Fiyat $", justify="right")
    t.add_column("Net $", justify="right")
    t.add_column("Realized $", justify="right")
    t.add_column("OK")
    conn = db.get_conn()
    cur = conn.execute(
        "SELECT * FROM trades ORDER BY ts DESC LIMIT ?", (limit,))
    rows = cur.fetchall()
    if not rows:
        t.add_row("-", "henüz işlem yok", "", "", "", "", "")
    for r in rows:
        side_color = "green" if r["side"] == "buy" else "yellow"
        ok = "[green]✓[/green]" if r["success"] else "[red]✗[/red]"
        t.add_row(r["bot"], f"[{side_color}]{r['side']}[/{side_color}]",
                  r["symbol"], f"{r['fill_price']:.6g}", f"{r['net_usd']:+,.1f}",
                  f"{r['realized_pnl']:+,.1f}", ok)
    return t


def _agent_changes_table(limit: int = 5) -> Table:
    t = Table(title=f"Son Agent Değişiklikleri", box=box.SIMPLE)
    t.add_column("Agent")
    t.add_column("Hedef")
    t.add_column("Özet")
    conn = db.get_conn()
    cur = conn.execute(
        "SELECT * FROM agent_changes ORDER BY ts DESC LIMIT ?", (limit,))
    rows = cur.fetchall()
    if not rows:
        t.add_row("-", "henüz değişiklik yok", "")
    for r in rows:
        t.add_row(r["agent"], r["target"] or "", r["summary"] or "")
    return t


def render() -> None:
    db.init_db()
    console.clear()
    console.print(_portfolio_table())
    console.print(_positions_table())
    console.print(_recent_trades_table())
    console.print(_agent_changes_table())


def main() -> None:
    parser = argparse.ArgumentParser(description="PhantomScan dashboard")
    parser.add_argument("--watch", action="store_true", help="10sn'de bir yenile")
    args = parser.parse_args()
    if args.watch:
        try:
            while True:
                render()
                time.sleep(10)
        except KeyboardInterrupt:
            pass
    else:
        render()


if __name__ == "__main__":
    main()
