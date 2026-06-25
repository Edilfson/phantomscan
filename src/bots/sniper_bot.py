"""Sniper Bot — yeni çıkan kaliteli coin'leri yakalar.

Akış: DexScreener yeni token profilleri -> yaş penceresi -> rugcheck kalite
filtresi -> geçerse giriş. Çıkış base_bot'un kademeli kar-al/stop mantığıyla.
"""
from __future__ import annotations

from ..core.models import Token
from ..data_sources import dexscreener, rugcheck
from .base_bot import BaseBot

# Rate-limit'e karşı her tick'te değerlendirilecek max yeni token
_MAX_EVAL_PER_TICK = 6


class SniperBot(BaseBot):
    name = "sniper"

    async def find_entries(self) -> list[tuple[Token, float, str]]:
        disc = self.cfg.get("discovery", {})
        quality = self.cfg.get("quality", {})
        pos_pct = self.cfg.get("entry", {}).get("position_pct", 0.05)
        min_age = disc.get("min_pair_age_min", 3)
        max_age = disc.get("max_pair_age_min", 180)

        addresses = await dexscreener.get_latest_profiles()
        out: list[tuple[Token, float, str]] = []
        evaluated = 0
        for addr in addresses:
            if evaluated >= _MAX_EVAL_PER_TICK:
                break
            if self.pf.has_position(addr):
                continue
            token = await dexscreener.get_token(addr)
            if not token or token.price_usd <= 0:
                continue
            evaluated += 1

            age = token.age_minutes
            if age and (age < min_age or age > max_age):
                continue

            report = await rugcheck.check(token, quality)
            if not report.passed:
                self.log.debug("eleme %s: %s", token.symbol, "; ".join(report.reasons))
                continue

            reason = f"yeni coin (yaş {age:.0f}dk, skor {report.score})"
            out.append((token, pos_pct, reason))
        return out
