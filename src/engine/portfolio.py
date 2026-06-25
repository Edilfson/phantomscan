"""Bot başına portföy defteri — nakit, pozisyonlar, PnL.

Durum SQLite'a kalıcıdır: nakit son snapshot'tan, açık pozisyonlar positions
tablosundan yüklenir. Realized PnL trades tablosunda birikir.
"""
from __future__ import annotations

import time
from typing import Optional

from ..core.config import load_settings
from ..core.logging_setup import get_logger
from ..core import db
from ..core.models import Fill, Position, Side, Token

log = get_logger("portfolio")
_START_CAP = load_settings().get("starting_capital", 10000.0)


class Portfolio:
    def __init__(self, bot: str):
        self.bot = bot
        self.cash_usd: float = _START_CAP
        self.positions: dict[str, Position] = {}
        self._load()

    # ------------------------------------------------------------------ #
    def _load(self) -> None:
        snap = db.latest_snapshot(self.bot)
        if snap is not None:
            self.cash_usd = snap["cash_usd"]
        for row in db.load_positions(self.bot):
            tiers = [float(x) for x in (row.get("tiers_hit") or "").split(",") if x]
            import json
            meta = json.loads(row.get("meta") or "{}")
            self.positions[row["token_address"]] = Position(
                bot=self.bot,
                token_address=row["token_address"],
                symbol=row["symbol"],
                qty=row["qty"],
                avg_entry_price=row["avg_entry_price"],
                cost_basis_usd=row["cost_basis_usd"],
                opened_at=row["opened_at"],
                realized_pnl_usd=row["realized_pnl_usd"],
                peak_price=row["peak_price"],
                tiers_hit=tiers,
                meta=meta,
            )
        log.info("[%s] portföy yüklendi: nakit=$%.2f açık_pozisyon=%d",
                 self.bot, self.cash_usd, len(self.positions))

    # ------------------------------------------------------------------ #
    def has_position(self, token_address: str) -> bool:
        return token_address in self.positions

    def open_exposure_usd(self) -> float:
        return sum(p.cost_basis_usd for p in self.positions.values())

    # ------------------------------------------------------------------ #
    def apply_buy(self, fill: Fill, token: Token) -> bool:
        """Başarılı BUY fill'i deftere işler. Başarısızsa sadece gas düşülür."""
        if not fill.success:
            self.cash_usd -= fill.fees_usd          # yanan gas
            db.record_trade(fill, realized_pnl=0.0)
            return False
        if fill.net_usd > self.cash_usd:
            log.warning("[%s] yetersiz nakit, alım iptal %s", self.bot, fill.symbol)
            return False

        self.cash_usd -= fill.net_usd
        existing = self.positions.get(fill.token_address)
        if existing:
            # ortalama maliyeti güncelle
            new_qty = existing.qty + fill.qty
            new_cost = existing.cost_basis_usd + fill.net_usd
            existing.qty = new_qty
            existing.cost_basis_usd = new_cost
            existing.avg_entry_price = new_cost / new_qty if new_qty else 0.0
            pos = existing
        else:
            pos = Position(
                bot=self.bot,
                token_address=fill.token_address,
                symbol=fill.symbol,
                qty=fill.qty,
                avg_entry_price=fill.net_usd / fill.qty if fill.qty else 0.0,
                cost_basis_usd=fill.net_usd,
                opened_at=time.time(),
                peak_price=token.price_usd,
                meta={},
            )
            self.positions[fill.token_address] = pos

        db.record_trade(fill, realized_pnl=0.0)
        db.upsert_position(pos)
        log.info("[%s] ALIM %s qty=%.4f @ $%.6g (-$%.2f)",
                 self.bot, fill.symbol, fill.qty, fill.fill_price, fill.net_usd)
        return True

    def apply_sell(self, fill: Fill, pos: Position) -> float:
        """Başarılı SELL fill'i deftere işler. Realized PnL döndürür."""
        if not fill.success:
            self.cash_usd -= fill.fees_usd          # yanan gas
            db.record_trade(fill, realized_pnl=0.0)
            return 0.0

        sold_qty = min(fill.qty, pos.qty)
        cost_of_sold = sold_qty * pos.avg_entry_price
        realized = fill.net_usd - cost_of_sold

        self.cash_usd += fill.net_usd
        pos.qty -= sold_qty
        pos.cost_basis_usd -= cost_of_sold
        pos.realized_pnl_usd += realized

        db.record_trade(fill, realized_pnl=realized)
        log.info("[%s] SATIM %s qty=%.4f @ $%.6g (+$%.2f) realized=$%.2f",
                 self.bot, fill.symbol, sold_qty, fill.fill_price,
                 fill.net_usd, realized)

        if pos.qty <= 1e-9:
            db.delete_position(self.bot, pos.token_address)
            self.positions.pop(pos.token_address, None)
            log.info("[%s] pozisyon kapandı %s (toplam realized=$%.2f)",
                     self.bot, pos.symbol, pos.realized_pnl_usd)
        else:
            db.upsert_position(pos)
        return realized

    # ------------------------------------------------------------------ #
    def positions_value(self, price_map: dict[str, float]) -> float:
        total = 0.0
        for addr, pos in self.positions.items():
            price = price_map.get(addr, pos.avg_entry_price)
            total += pos.qty * price
        return total

    def unrealized_pnl(self, price_map: dict[str, float]) -> float:
        total = 0.0
        for addr, pos in self.positions.items():
            price = price_map.get(addr, pos.avg_entry_price)
            total += pos.unrealized_pnl_usd(price)
        return total

    def equity(self, price_map: dict[str, float]) -> float:
        return self.cash_usd + self.positions_value(price_map)

    def snapshot(self, price_map: dict[str, float]) -> None:
        realized = db.closed_trade_stats(self.bot).get("total_pnl", 0.0)
        db.record_snapshot(
            self.bot,
            cash=self.cash_usd,
            pos_value=self.positions_value(price_map),
            realized=realized,
            unrealized=self.unrealized_pnl(price_map),
            open_positions=len(self.positions),
        )
