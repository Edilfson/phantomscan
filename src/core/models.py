"""Çekirdek veri modelleri (dataclass'lar).

Botlar, engine ve veri kaynakları bu tipleri paylaşır. Hepsi salt-veri taşıyıcıdır;
iş mantığı engine/ ve bots/ içindedir.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


@dataclass
class Token:
    """DexScreener/Jupiter'dan türetilen bir token/pair anlık görüntüsü."""
    address: str                 # token mint adresi
    symbol: str
    name: str = ""
    pair_address: str = ""
    price_usd: float = 0.0
    liquidity_usd: float = 0.0
    volume_h1_usd: float = 0.0
    volume_h24_usd: float = 0.0
    price_change_h1_pct: float = 0.0   # ondalık oran (0.08 = +%8)
    price_change_h24_pct: float = 0.0
    buys_h1: int = 0
    sells_h1: int = 0
    holders: int = 0
    pair_created_at: float = 0.0       # unix saniye
    fetched_at: float = field(default_factory=time.time)

    @property
    def age_minutes(self) -> float:
        if not self.pair_created_at:
            return 0.0
        return (time.time() - self.pair_created_at) / 60.0

    @property
    def buy_sell_ratio(self) -> float:
        if self.sells_h1 <= 0:
            return float(self.buys_h1) if self.buys_h1 else 1.0
        return self.buys_h1 / self.sells_h1


@dataclass
class SafetyReport:
    """rugcheck heuristik çıktısı."""
    token_address: str
    passed: bool
    score: float                 # 0..1, yüksek = daha güvenli
    mint_renounced: Optional[bool] = None
    freeze_renounced: Optional[bool] = None
    top10_holder_pct: Optional[float] = None
    reasons: list[str] = field(default_factory=list)   # neden geçti/kaldı


@dataclass
class Order:
    """paper_broker'a gönderilen bir emir niyeti."""
    bot: str
    side: Side
    token: Token
    usd_amount: float            # BUY için harcanacak USD; SELL için bilgi amaçlı
    qty: float = 0.0             # SELL için satılacak token miktarı
    reason: str = ""             # strateji gerekçesi (loglama)


@dataclass
class Fill:
    """paper_broker'ın bir emri simüle yürütmesinin sonucu."""
    bot: str
    side: Side
    token_address: str
    symbol: str
    requested_usd: float
    fill_price: float            # slippage uygulanmış efektif fiyat
    qty: float                   # alınan/satılan token miktarı
    gross_usd: float             # slippage'lı fiyat * qty
    fees_usd: float              # swap fee + network fee
    net_usd: float               # BUY: cüzdandan çıkan; SELL: cüzdana giren (fee sonrası)
    success: bool
    reason: str = ""
    ts: float = field(default_factory=time.time)


@dataclass
class Position:
    """Bir bot için açık pozisyon."""
    bot: str
    token_address: str
    symbol: str
    qty: float
    avg_entry_price: float
    cost_basis_usd: float        # ödenen toplam (fee dahil)
    opened_at: float = field(default_factory=time.time)
    realized_pnl_usd: float = 0.0    # kademeli satışlardan biriken realized PnL
    peak_price: float = 0.0          # trailing stop için görülen en yüksek fiyat
    tiers_hit: list[float] = field(default_factory=list)  # tetiklenen kar-al kademeleri
    meta: dict = field(default_factory=dict)              # bot'a özel durum (örn. takip cüzdanı)

    def unrealized_pnl_usd(self, current_price: float) -> float:
        return (current_price - self.avg_entry_price) * self.qty

    def multiple(self, current_price: float) -> float:
        if self.avg_entry_price <= 0:
            return 1.0
        return current_price / self.avg_entry_price

    def to_row(self) -> dict:
        d = asdict(self)
        d["tiers_hit"] = ",".join(str(t) for t in self.tiers_hit)
        d["meta"] = _json_dumps(self.meta)
        return d


def _json_dumps(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)
