"""Tüm botların ortak temeli.

Sorumluluklar:
- Konfig + portföy yükleme, paused/enabled kontrolü
- Emir yardımcıları (buy/sell -> paper_broker -> portfolio)
- Ortak ÇIKIŞ yönetimi (stop-loss, kademeli kar-al, trailing stop, zaman aşımı)
  konfigden okunur; Strategy Optimizer agent bu parametreleri ayarlar.

Alt sınıflar yalnız GİRİŞ mantığını (find_entries) ve istif özel çıkış kuralını
(ör. copytrader cüzdan satışını izler) tanımlar.
"""
from __future__ import annotations

import time
from typing import Optional

from ..core.config import load_bot_config
from ..core.logging_setup import get_logger
from ..core import db
from ..core.models import Order, Side, Token
from ..data_sources import dexscreener, jupiter
from ..engine import paper_broker, risk
from ..engine.portfolio import Portfolio


class BaseBot:
    name: str = "base"

    def __init__(self):
        self.log = get_logger(self.name)
        self.cfg = load_bot_config(self.name)
        self.exit_cfg = self.cfg.get("exit", {})
        self.pf = Portfolio(self.name)
        self.last_prices: dict[str, float] = {}

    # ------------------------------------------------------------------ #
    def reload_config(self) -> None:
        """Konfigi diskten taze okur (agent değişikliğinden sonra)."""
        self.cfg = load_bot_config(self.name)
        self.exit_cfg = self.cfg.get("exit", {})

    @property
    def enabled(self) -> bool:
        return self.cfg.get("enabled", True)

    @property
    def paused(self) -> bool:
        return self.cfg.get("paused", False)

    # ------------------------------------------------------------------ #
    async def refresh_token(self, address: str) -> Optional[Token]:
        """Token'ın güncel anlık görüntüsü; DexScreener boşsa Jupiter fiyatı yedek."""
        tok = await dexscreener.get_token(address)
        if tok and tok.price_usd > 0:
            self.last_prices[address] = tok.price_usd
            return tok
        price = await jupiter.get_price(address)
        if price:
            self.last_prices[address] = price
            return Token(address=address, symbol="?", price_usd=price)
        return None

    # ------------------------------------------------------------------ #
    async def buy(self, token: Token, usd_amount: float, reason: str) -> bool:
        order = Order(bot=self.name, side=Side.BUY, token=token,
                      usd_amount=usd_amount, reason=reason)
        fill = paper_broker.execute(order)
        return self.pf.apply_buy(fill, token)

    async def sell(self, token: Token, qty: float, reason: str) -> float:
        pos = self.pf.positions.get(token.address)
        if not pos or qty <= 0:
            return 0.0
        order = Order(bot=self.name, side=Side.SELL, token=token,
                      usd_amount=0.0, qty=qty, reason=reason)
        fill = paper_broker.execute(order)
        return self.pf.apply_sell(fill, pos)

    # ------------------------------------------------------------------ #
    async def manage_exits(self) -> None:
        """Tüm açık pozisyonlar için konfig tabanlı çıkış kurallarını uygular."""
        for address in list(self.pf.positions.keys()):
            pos = self.pf.positions.get(address)
            if not pos:
                continue
            token = await self.refresh_token(address)
            if not token or token.price_usd <= 0:
                continue
            price = token.price_usd
            if price > pos.peak_price:
                pos.peak_price = price
                db.upsert_position(pos)

            mult = pos.multiple(price)

            # alt sınıf özel çıkış (ör. copytrader: cüzdan sattı mı)
            forced, reason = await self.custom_exit(pos, token)
            if forced:
                await self.sell(token, pos.qty, reason)
                continue

            # 1) sert stop-loss
            sl = self.exit_cfg.get("stop_loss_pct") or self.exit_cfg.get("hard_stop_loss_pct")
            if sl and price <= pos.avg_entry_price * (1 - sl):
                await self.sell(token, pos.qty, f"stop-loss -%{sl*100:.0f}")
                continue

            # 2) trailing stop (zirveden düşüş)
            ts = self.exit_cfg.get("trailing_stop_pct")
            if ts and pos.peak_price > 0 and price <= pos.peak_price * (1 - ts):
                # yalnız kârdaysak trailing devreye girsin
                if mult > 1.05:
                    await self.sell(token, pos.qty, f"trailing-stop -%{ts*100:.0f}")
                    continue

            # 3) kademeli kar-al
            tiers = self.exit_cfg.get("take_profit_tiers")
            if tiers:
                for tier in tiers:
                    mult_target, frac = tier[0], tier[1]
                    if mult >= mult_target and mult_target not in pos.tiers_hit:
                        qty = pos.qty * frac
                        await self.sell(token, qty, f"kar-al {mult_target}x")
                        pos.tiers_hit.append(mult_target)
                        if address in self.pf.positions:
                            db.upsert_position(self.pf.positions[address])
                        break

            # 3b) tek seviye kar-al (copytrader gibi)
            tp = self.exit_cfg.get("take_profit_pct")
            if tp and mult >= tp and address in self.pf.positions:
                await self.sell(token, self.pf.positions[address].qty,
                                f"kar-al {tp}x")
                continue

            # 4) zaman aşımı
            max_hold = self.exit_cfg.get("max_hold_hours")
            if max_hold and address in self.pf.positions:
                age_h = (time.time() - pos.opened_at) / 3600.0
                if age_h >= max_hold:
                    await self.sell(token, self.pf.positions[address].qty,
                                    f"zaman aşımı {max_hold}h")

    # ------------------------------------------------------------------ #
    async def custom_exit(self, pos, token) -> tuple[bool, str]:
        """Alt sınıflar override edebilir. (force_sell, reason)."""
        return False, ""

    async def find_entries(self) -> list[tuple[Token, float, str]]:
        """Alt sınıflar override eder: (token, position_pct, reason) listesi."""
        raise NotImplementedError

    # ------------------------------------------------------------------ #
    async def tick(self) -> None:
        """Bir döngü adımı. Runner çağırır; istisnaları yakalar/loglar."""
        self.reload_config()
        if not self.enabled or self.paused:
            return
        try:
            await self.manage_exits()
            entries = await self.find_entries()
            for token, position_pct, reason in entries:
                size = risk.position_size_usd(self.pf, position_pct)
                if size <= 0:
                    continue
                ok, why = risk.can_open(self.pf)
                if not ok:
                    db.record_signal(self.name, token.address, token.symbol,
                                     "entry_blocked", False, why)
                    break
                if not self.pf.has_position(token.address):
                    db.record_signal(self.name, token.address, token.symbol,
                                     "entry", True, reason)
                    await self.buy(token, size, reason)
        except Exception as exc:  # noqa: BLE001 — bot çökmesin
            self.log.exception("tick hata")
            db.record_error(self.name, "ERROR", f"{type(exc).__name__}: {exc}")

    def snapshot(self) -> None:
        self.pf.snapshot(self.last_prices)
