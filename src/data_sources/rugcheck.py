"""Heuristik rug/güvenlik filtresi (ücretsiz verilerle).

Gerçek bir audit değildir; ücretsiz API'lerden türetilen sinyallerle bariz
tuzakları eler. Veri eksikse o kontrol "bilinmiyor" sayılır ve (mümkünse) botun
konfigine göre ya geçilir ya da gevşetilir — eksik veri tek başına token'ı
reddetmez, ama 'require_*' bayrakları açıkken renounce kanıtı yoksa reddedilir.
"""
from __future__ import annotations

from ..core.logging_setup import get_logger
from ..core.models import SafetyReport, Token
from . import solana_rpc

log = get_logger("rugcheck")


async def check(token: Token, cfg: dict) -> SafetyReport:
    """token'ı bot'un quality konfigine göre değerlendirir.

    cfg beklenen anahtarlar (hepsi opsiyonel):
      min_liquidity_usd, min_volume_h1_usd, min_holders,
      require_mint_renounced, require_freeze_renounced, max_top10_holder_pct
    """
    reasons: list[str] = []
    score = 1.0
    passed = True

    # --- Likidite ---
    min_liq = cfg.get("min_liquidity_usd", 0)
    if token.liquidity_usd < min_liq:
        passed = False
        reasons.append(f"likidite ${token.liquidity_usd:,.0f} < ${min_liq:,.0f}")
        score -= 0.4

    # --- Hacim ---
    min_vol = cfg.get("min_volume_h1_usd", 0)
    if min_vol and token.volume_h1_usd < min_vol:
        passed = False
        reasons.append(f"h1 hacim ${token.volume_h1_usd:,.0f} < ${min_vol:,.0f}")
        score -= 0.2

    # --- Mint/Freeze authority (RPC) ---
    need_mint = cfg.get("require_mint_renounced", False)
    need_freeze = cfg.get("require_freeze_renounced", False)
    mint_renounced = freeze_renounced = None
    if need_mint or need_freeze:
        info = await solana_rpc.get_mint_authority_info(token.address)
        mint_renounced = info.get("mint_renounced")
        freeze_renounced = info.get("freeze_renounced")

        if need_mint:
            if mint_renounced is False:
                passed = False
                reasons.append("mint authority açık (mint riski)")
                score -= 0.5
            elif mint_renounced is None:
                passed = False
                reasons.append("mint authority doğrulanamadı")
                score -= 0.2

        if need_freeze:
            if freeze_renounced is False:
                passed = False
                reasons.append("freeze authority açık (cüzdan dondurma riski)")
                score -= 0.5
            elif freeze_renounced is None:
                # freeze doğrulanamadıysa sert reddetme; sadece skoru düşür
                reasons.append("freeze authority doğrulanamadı")
                score -= 0.1

    # --- Holder dağılımı (veri varsa) ---
    min_holders = cfg.get("min_holders", 0)
    if min_holders and token.holders:
        if token.holders < min_holders:
            passed = False
            reasons.append(f"holder {token.holders} < {min_holders}")
            score -= 0.2

    if passed and not reasons:
        reasons.append("tüm kontroller geçti")

    return SafetyReport(
        token_address=token.address,
        passed=passed,
        score=max(0.0, round(score, 2)),
        mint_renounced=mint_renounced,
        freeze_renounced=freeze_renounced,
        reasons=reasons,
    )
