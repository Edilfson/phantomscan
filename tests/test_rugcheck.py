"""rugcheck heuristik filtre testleri (ağ erişimi mock'lanır)."""
import pytest

from src.core.models import Token
from src.data_sources import rugcheck, solana_rpc


@pytest.mark.asyncio
async def test_low_liquidity_fails():
    token = Token(address="M", symbol="LOW", price_usd=1.0, liquidity_usd=1000)
    report = await rugcheck.check(token, {"min_liquidity_usd": 15000})
    assert not report.passed
    assert any("likidite" in r for r in report.reasons)


@pytest.mark.asyncio
async def test_sufficient_liquidity_passes():
    token = Token(address="M", symbol="OK", price_usd=1.0, liquidity_usd=50000)
    report = await rugcheck.check(token, {"min_liquidity_usd": 15000})
    assert report.passed


@pytest.mark.asyncio
async def test_mint_authority_required(monkeypatch):
    async def fake_info(_mint):
        return {"mint_renounced": False, "freeze_renounced": True,
                "supply": None, "decimals": None}
    monkeypatch.setattr(solana_rpc, "get_mint_authority_info", fake_info)

    token = Token(address="M", symbol="RUG", price_usd=1.0, liquidity_usd=50000)
    report = await rugcheck.check(
        token, {"min_liquidity_usd": 15000, "require_mint_renounced": True})
    assert not report.passed
    assert any("mint authority" in r for r in report.reasons)


@pytest.mark.asyncio
async def test_mint_renounced_passes(monkeypatch):
    async def fake_info(_mint):
        return {"mint_renounced": True, "freeze_renounced": True,
                "supply": None, "decimals": None}
    monkeypatch.setattr(solana_rpc, "get_mint_authority_info", fake_info)

    token = Token(address="M", symbol="SAFE", price_usd=1.0, liquidity_usd=50000)
    report = await rugcheck.check(
        token, {"min_liquidity_usd": 15000, "require_mint_renounced": True,
                "require_freeze_renounced": True})
    assert report.passed
