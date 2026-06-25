"""Momentum Bot — hacim patlaması / teyitli kırılım yakalar.

Yeni değil ama hacmi ve fiyatı hızla artan, rug riski daha düşük 'teyitli'
yükselişleri hedefler. Sinyal: saatlik hacmin ortalama saatlik hacme oranı
(ivme) + fiyat kırılımı + alıcı baskısı.
"""
from __future__ import annotations

from ..core.models import Token
from ..data_sources import dexscreener, rugcheck
from .base_bot import BaseBot

_MAX_EVAL_PER_TICK = 8
# Momentum evrenini taramak için trend arama terimleri (Alpha Researcher güncelleyebilir)
_SCAN_TERMS = ["SOL", "pump", "trending"]


class MomentumBot(BaseBot):
    name = "momentum"

    def _volume_accel(self, token: Token) -> float:
        avg_hourly = token.volume_h24_usd / 24.0
        if avg_hourly <= 0:
            return 0.0
        return token.volume_h1_usd / avg_hourly

    async def _candidates(self) -> list[Token]:
        seen: dict[str, Token] = {}
        # 1) boost'lanan (öne çıkan) tokenlar
        for addr in (await dexscreener.get_latest_boosts())[:10]:
            tok = await dexscreener.get_token(addr)
            if tok:
                seen[tok.address] = tok
        # 2) trend arama
        for term in _SCAN_TERMS:
            for tok in (await dexscreener.search(term))[:10]:
                seen.setdefault(tok.address, tok)
        return list(seen.values())

    async def find_entries(self) -> list[tuple[Token, float, str]]:
        uni = self.cfg.get("universe", {})
        sig = self.cfg.get("signal", {})
        pos_pct = self.cfg.get("entry", {}).get("position_pct", 0.07)

        min_liq = uni.get("min_liquidity_usd", 40000)
        min_vol24 = uni.get("min_volume_h24_usd", 50000)
        min_accel = sig.get("min_volume_accel", 3.0)
        min_pc = sig.get("min_price_change_h1_pct", 0.08)
        min_bsr = sig.get("min_buy_sell_ratio", 1.4)

        out: list[tuple[Token, float, str]] = []
        evaluated = 0
        for token in await self._candidates():
            if evaluated >= _MAX_EVAL_PER_TICK:
                break
            if self.pf.has_position(token.address) or token.price_usd <= 0:
                continue
            evaluated += 1

            if token.liquidity_usd < min_liq or token.volume_h24_usd < min_vol24:
                continue
            accel = self._volume_accel(token)
            if accel < min_accel:
                continue
            if token.price_change_h1_pct < min_pc:
                continue
            if token.buy_sell_ratio < min_bsr:
                continue

            # momentum'da likidite yüksek; yine de temel güvenlik kontrolü
            report = await rugcheck.check(token, {"min_liquidity_usd": min_liq})
            if not report.passed:
                continue

            reason = (f"momentum accel={accel:.1f}x "
                      f"Δh1=+%{token.price_change_h1_pct*100:.0f} "
                      f"b/s={token.buy_sell_ratio:.1f}")
            out.append((token, pos_pct, reason))
        return out
