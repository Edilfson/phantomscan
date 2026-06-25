"""Risk yönetimi — pozisyon boyutlama ve limit kontrolleri.

Botlar girişten önce bunu çağırır. Risk Overseer agent drawdown'ı buradan okur.
"""
from __future__ import annotations

from ..core.config import load_settings
from ..core import db
from .portfolio import Portfolio

_settings = load_settings()
_RISK = _settings.get("risk", {})
_START_CAP = _settings.get("starting_capital", 10000.0)


def position_size_usd(pf: Portfolio, position_pct: float) -> float:
    """Bir giriş için harcanacak USD.

    Sermaye yüzdesi bazlı, max_position_pct ve eldeki nakitle sınırlı.
    """
    desired = _START_CAP * position_pct
    cap = _START_CAP * _RISK.get("max_position_pct", 0.10)
    return max(0.0, min(desired, cap, pf.cash_usd))


def can_open(pf: Portfolio) -> tuple[bool, str]:
    """Yeni pozisyon açmaya risk limitleri izin veriyor mu?"""
    if len(pf.positions) >= _RISK.get("max_open_positions", 8):
        return False, "maks açık pozisyon limiti"
    max_exposure = _START_CAP * _RISK.get("max_total_exposure_pct", 0.60)
    if pf.open_exposure_usd() >= max_exposure:
        return False, "maks toplam exposure limiti"
    return True, "ok"


def current_drawdown(bot: str) -> float:
    """Bot'un zirve equity'sinden güncel düşüş oranı (0..1).

    Snapshot geçmişinden hesaplanır. Risk Overseer bunu max_drawdown_pct ile
    karşılaştırır.
    """
    conn = db.get_conn()
    cur = conn.execute(
        "SELECT equity_usd FROM portfolio_snapshots WHERE bot=? ORDER BY ts ASC",
        (bot,),
    )
    equities = [r["equity_usd"] for r in cur.fetchall()]
    if not equities:
        return 0.0
    peak = max(equities)
    current = equities[-1]
    if peak <= 0:
        return 0.0
    return max(0.0, (peak - current) / peak)


def max_drawdown_pct() -> float:
    return _RISK.get("max_drawdown_pct", 0.35)
