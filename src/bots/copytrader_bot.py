"""Copy-Trader Bot — büyük 'smart money' cüzdanları kopyalar.

Akış: config/wallets.yaml'daki cüzdanların son işlemlerini public RPC ile tara,
token bakiye değişiminden alış/satış çıkar. Cüzdan alınca (kalite filtresinden
geçerse) kopyala; cüzdan satınca biz de sat (follow_wallet_sell).

Sınır: ücretsiz RPC gecikmesi yüksek; girişler gerçek-zamanlı değildir. Paper
simülasyonda kabul edilir.
"""
from __future__ import annotations

from ..core.config import load_wallets
from ..core.models import Token
from ..data_sources import dexscreener, rugcheck, solana_rpc
from .base_bot import BaseBot

_SIGS_PER_WALLET = 8


class CopyTraderBot(BaseBot):
    name = "copytrader"

    def __init__(self):
        super().__init__()
        self._seen_sigs: dict[str, set[str]] = {}
        self._initialized = False
        # takip edilen cüzdanların sattığı, bizde açık olan token mint'leri
        self._sell_mints: set[str] = set()

    async def _scan_wallets(self) -> list[tuple[Token, float, str]]:
        mirror = self.cfg.get("mirror", {})
        quality = self.cfg.get("quality", {})
        pos_pct = mirror.get("position_pct", 0.06)
        max_age = mirror.get("max_token_age_min", 1440)
        min_liq = quality.get("min_liquidity_usd", 10000)

        wallets = load_wallets()
        buys: list[tuple[Token, float, str]] = []

        for w in wallets:
            addr = w["address"]
            label = w.get("label", addr[:6])
            sigs = await solana_rpc.get_recent_signatures(addr, _SIGS_PER_WALLET)
            seen = self._seen_sigs.setdefault(addr, set())

            for sig in sigs:
                if sig in seen:
                    continue
                seen.add(sig)
                # ilk çalıştırmada geçmişi kopyalama; sadece işaretle
                if not self._initialized:
                    continue

                trade = await solana_rpc.detect_wallet_trade(addr, sig)
                if not trade:
                    continue
                mint = trade["mint"]

                if trade["side"] == "sell":
                    if self.pf.has_position(mint):
                        self._sell_mints.add(mint)
                    continue

                # BUY — kopyalama değerlendirmesi
                if self.pf.has_position(mint):
                    continue
                token = await dexscreener.get_token(mint)
                if not token or token.price_usd <= 0:
                    continue
                if token.liquidity_usd < min_liq:
                    continue
                if token.age_minutes and token.age_minutes > max_age:
                    continue
                report = await rugcheck.check(token, quality)
                if not report.passed:
                    continue
                buys.append((token, pos_pct, f"copy {label} alımı"))

        # geçmiş artık işaretlendi
        self._seen_sigs = {k: set(list(v)[-50:]) for k, v in self._seen_sigs.items()}
        self._initialized = True
        return buys

    async def find_entries(self) -> list[tuple[Token, float, str]]:
        return await self._scan_wallets()

    async def custom_exit(self, pos, token) -> tuple[bool, str]:
        if not self.exit_cfg.get("follow_wallet_sell", True):
            return False, ""
        if pos.token_address in self._sell_mints:
            self._sell_mints.discard(pos.token_address)
            return True, "takip edilen cüzdan sattı"
        return False, ""
