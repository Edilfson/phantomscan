"""Simüle yürütme motoru (paper broker).

Gerçek bir DEX'e işlem GÖNDERMEZ. Güncel piyasa fiyatından, gerçekçi sürtünme
modeliyle alış/satışı simüle eder:
- slippage: likidite düştükçe artar (base..illiquid arası)
- swap fee (DEX ~%0.3) + sabit network/priority fee (USD)
- başarısız tx olasılığı: işlem zincirde patlayabilir; gas yanar, pozisyon açılmaz

Bu sürtünme bilinçli olarak eklenir ki paper sonuçları aşırı iyimser olmasın.
"""
from __future__ import annotations

import random

from ..core.config import load_settings
from ..core.logging_setup import get_logger
from ..core.models import Fill, Order, Side, Token

log = get_logger("paper_broker")
_EXEC = load_settings().get("execution", {})

_BASE_SLIP = _EXEC.get("base_slippage_pct", 0.01)
_ILLIQ_SLIP = _EXEC.get("illiquid_slippage_pct", 0.07)
_ILLIQ_LIQ = _EXEC.get("illiquid_liquidity_usd", 30000)
_SWAP_FEE = _EXEC.get("swap_fee_pct", 0.003)
_NET_FEE = _EXEC.get("network_fee_usd", 0.03)
_FAIL_PROB = _EXEC.get("failed_tx_probability", 0.04)


def _slippage_pct(token: Token) -> float:
    """Likidite ne kadar düşükse slippage o kadar yüksek."""
    if token.liquidity_usd >= _ILLIQ_LIQ or token.liquidity_usd <= 0:
        return _BASE_SLIP
    # likidite 0..ILLIQ_LIQ arası lineer ölçek: base -> illiq
    ratio = 1.0 - (token.liquidity_usd / _ILLIQ_LIQ)
    return _BASE_SLIP + (_ILLIQ_SLIP - _BASE_SLIP) * ratio


def _failed(reason_prefix: str, order: Order) -> Fill:
    """Zincirde başarısız işlem — gas (network fee) yanar, pozisyon değişmez."""
    return Fill(
        bot=order.bot, side=order.side, token_address=order.token.address,
        symbol=order.token.symbol, requested_usd=order.usd_amount,
        fill_price=order.token.price_usd, qty=0.0, gross_usd=0.0,
        fees_usd=_NET_FEE, net_usd=_NET_FEE if order.side == Side.BUY else -_NET_FEE,
        success=False, reason=f"{reason_prefix}: tx zincirde başarısız (gas yandı)",
    )


def execute(order: Order, rng: random.Random | None = None) -> Fill:
    """Bir emri simüle yürütür ve Fill döndürür."""
    r = rng or random
    price = order.token.price_usd
    if price <= 0:
        return Fill(
            bot=order.bot, side=order.side, token_address=order.token.address,
            symbol=order.token.symbol, requested_usd=order.usd_amount,
            fill_price=0.0, qty=0.0, gross_usd=0.0, fees_usd=0.0, net_usd=0.0,
            success=False, reason="geçersiz fiyat (0)",
        )

    # Başarısız tx simülasyonu
    if r.random() < _FAIL_PROB:
        return _failed(order.side.value, order)

    slip = _slippage_pct(order.token)

    if order.side == Side.BUY:
        # alıcı dezavantajlı: efektif fiyat slippage kadar yukarı
        fill_price = price * (1 + slip)
        spend = order.usd_amount
        swap_fee = spend * _SWAP_FEE
        usable = spend - swap_fee                 # fee düşülünce token'a kalan
        if usable <= 0:
            return _failed("buy", order)
        qty = usable / fill_price
        fees = swap_fee + _NET_FEE
        net = spend + _NET_FEE                     # cüzdandan toplam çıkan
        return Fill(
            bot=order.bot, side=Side.BUY, token_address=order.token.address,
            symbol=order.token.symbol, requested_usd=spend, fill_price=fill_price,
            qty=qty, gross_usd=usable, fees_usd=fees, net_usd=net,
            success=True, reason=order.reason,
        )

    # SELL — satıcı dezavantajlı: efektif fiyat slippage kadar aşağı
    fill_price = price * (1 - slip)
    qty = order.qty
    gross = qty * fill_price
    swap_fee = gross * _SWAP_FEE
    fees = swap_fee + _NET_FEE
    net = gross - fees                              # cüzdana giren (fee sonrası)
    return Fill(
        bot=order.bot, side=Side.SELL, token_address=order.token.address,
        symbol=order.token.symbol, requested_usd=gross, fill_price=fill_price,
        qty=qty, gross_usd=gross, fees_usd=fees, net_usd=net,
        success=True, reason=order.reason,
    )
