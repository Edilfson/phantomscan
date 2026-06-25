"""paper_broker simüle yürütme matematiği testleri."""
from src.core.models import Order, Side, Token
from src.engine import paper_broker
from tests.conftest import FixedRng


def _token(price=1.0, liquidity=100000.0):
    return Token(address="MintAAA", symbol="TEST", price_usd=price,
                 liquidity_usd=liquidity)


def test_buy_fill_basic():
    no_fail = FixedRng(0.99)  # fail eşiğinin üstünde -> başarılı
    order = Order(bot="t", side=Side.BUY, token=_token(), usd_amount=1000.0)
    fill = paper_broker.execute(order, rng=no_fail)
    assert fill.success
    assert fill.qty > 0
    # likidite yüksek -> taban slippage; fill fiyatı spot fiyatın hafif üstünde
    assert fill.fill_price > 1.0
    # net çıkan = harcanan + network fee
    assert fill.net_usd > 1000.0
    # alınan token sayısı kullanılabilir USD / fill fiyatı
    assert abs(fill.qty - fill.gross_usd / fill.fill_price) < 1e-6


def test_buy_fails_on_chain():
    always_fail = FixedRng(0.0)  # fail eşiğinin altında -> başarısız tx
    order = Order(bot="t", side=Side.BUY, token=_token(), usd_amount=1000.0)
    fill = paper_broker.execute(order, rng=always_fail)
    assert not fill.success
    assert fill.qty == 0
    assert fill.fees_usd > 0  # gas yandı


def test_sell_fill_basic():
    no_fail = FixedRng(0.99)
    order = Order(bot="t", side=Side.SELL, token=_token(price=2.0),
                  usd_amount=0.0, qty=100.0)
    fill = paper_broker.execute(order, rng=no_fail)
    assert fill.success
    # satıcı dezavantajlı -> fill fiyatı spotun altında
    assert fill.fill_price < 2.0
    # net giren = brüt - fee
    assert fill.net_usd < fill.gross_usd
    assert fill.qty == 100.0


def test_illiquid_has_more_slippage():
    no_fail = FixedRng(0.99)
    liquid = paper_broker.execute(
        Order(bot="t", side=Side.BUY, token=_token(liquidity=100000), usd_amount=500),
        rng=no_fail)
    illiquid = paper_broker.execute(
        Order(bot="t", side=Side.BUY, token=_token(liquidity=5000), usd_amount=500),
        rng=no_fail)
    # düşük likiditede daha yüksek slippage -> daha yüksek fill fiyatı
    assert illiquid.fill_price > liquid.fill_price
