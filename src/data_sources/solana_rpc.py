"""Public Solana RPC (ücretsiz, anahtarsız).

İki amaç:
1) Token güvenlik metadata'sı: mint & freeze authority renounce edilmiş mi?
   (rugcheck heuristiği kullanır)
2) Cüzdan aktivite takibi: bir cüzdanın son işlemlerindeki token bakiye
   değişimlerinden alış/satış çıkarımı (Copy-Trader Bot).

NOT: Public RPC sıkı rate-limit'lidir; çağrılar idareli yapılır. Gecikme yüksektir
ve bu paper-trading bağlamında kabul edilir (planda belirtildi).
"""
from __future__ import annotations

import time
from typing import Any, Optional

from ..core.config import load_settings
from ..core.logging_setup import get_logger
from . import http

log = get_logger("solana_rpc")
_RPC = load_settings().get("data_sources", {}).get(
    "solana_rpc", "https://api.mainnet-beta.solana.com"
)

# Likidite/quote token'ları (alış/satış yönü çıkarımında "para" tarafı)
_QUOTE_MINTS = {
    "So11111111111111111111111111111111111111112",   # wSOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",   # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",   # USDT
}


async def _rpc(method: str, params: list) -> Optional[Any]:
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    data = await http.post_json(_RPC, payload)
    if not data:
        return None
    if "error" in data:
        log.warning("RPC hata %s: %s", method, data.get("error"))
        return None
    return data.get("result")


async def get_mint_authority_info(mint: str) -> dict[str, Optional[bool]]:
    """mint & freeze authority durumunu döndürür.

    renounced=True => authority null (daha güvenli). Veri alınamazsa None.
    """
    result = await _rpc(
        "getAccountInfo",
        [mint, {"encoding": "jsonParsed", "commitment": "confirmed"}],
    )
    out: dict[str, Optional[bool]] = {
        "mint_renounced": None, "freeze_renounced": None,
        "supply": None, "decimals": None,
    }
    try:
        info = result["value"]["data"]["parsed"]["info"]
    except (TypeError, KeyError):
        return out
    out["mint_renounced"] = info.get("mintAuthority") is None
    out["freeze_renounced"] = info.get("freezeAuthority") is None
    out["decimals"] = info.get("decimals")
    try:
        out["supply"] = float(info.get("supply"))
    except (TypeError, ValueError):
        pass
    return out


async def get_recent_signatures(wallet: str, limit: int = 10) -> list[str]:
    result = await _rpc("getSignaturesForAddress", [wallet, {"limit": limit}])
    if not isinstance(result, list):
        return []
    return [r["signature"] for r in result if "signature" in r]


async def get_wallet_token_deltas(wallet: str, signature: str) -> list[dict[str, Any]]:
    """Bir işlemde cüzdanın token bakiye değişimleri.

    Dönen her kayıt: {mint, delta, is_quote}. delta>0 cüzdana giriş (alım için
    o token alınmış), delta<0 çıkış. Quote token (SOL/USDC) hariç en büyük pozitif
    delta genelde "alınan" tokeni gösterir.
    """
    result = await _rpc(
        "getTransaction",
        [signature, {"encoding": "jsonParsed", "commitment": "confirmed",
                     "maxSupportedTransactionVersion": 0}],
    )
    if not result:
        return []
    meta = result.get("meta") or {}
    pre = meta.get("preTokenBalances") or []
    post = meta.get("postTokenBalances") or []

    def _index(balances: list[dict]) -> dict[str, float]:
        idx: dict[str, float] = {}
        for b in balances:
            if b.get("owner") != wallet:
                continue
            mint = b.get("mint")
            amt = (b.get("uiTokenAmount") or {}).get("uiAmount") or 0.0
            if mint is not None:
                idx[mint] = float(amt)
        return idx

    pre_idx = _index(pre)
    post_idx = _index(post)
    deltas: list[dict[str, Any]] = []
    for mint in set(pre_idx) | set(post_idx):
        delta = post_idx.get(mint, 0.0) - pre_idx.get(mint, 0.0)
        if abs(delta) < 1e-9:
            continue
        deltas.append({
            "mint": mint,
            "delta": delta,
            "is_quote": mint in _QUOTE_MINTS,
        })
    return deltas


async def detect_wallet_trade(wallet: str, signature: str) -> Optional[dict[str, Any]]:
    """Bir işlemi 'buy'/'sell' olarak sınıflar (basit heuristik).

    Dönen: {side, mint, amount, ts} veya None (swap değilse).
    Mantık: quote-token hariç en büyük mutlak değişimli token hedef token'dır.
    O token arttıysa BUY, azaldıysa SELL.
    """
    deltas = await get_wallet_token_deltas(wallet, signature)
    non_quote = [d for d in deltas if not d["is_quote"]]
    if not non_quote:
        return None
    target = max(non_quote, key=lambda d: abs(d["delta"]))
    side = "buy" if target["delta"] > 0 else "sell"
    return {
        "side": side,
        "mint": target["mint"],
        "amount": abs(target["delta"]),
        "ts": time.time(),
    }
