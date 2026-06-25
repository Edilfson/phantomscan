"""Portfolio defteri ve PnL testleri."""
from src.core.models import Order, Side, Token
from src.engine import paper_broker
from src.engine.portfolio import Portfolio
from tests.conftest import FixedRng

NO_FAIL = FixedRng(0.99)


def _buy(pf, token, usd):
    fill = paper_broker.execute(
        Order(bot=pf.bot, side=Side.BUY, token=token, usd_amount=usd), rng=NO_FAIL)
    pf.apply_buy(fill, token)
    return fill


def test_buy_opens_position_and_debits_cash(mem_db):
    pf = Portfolio("sniper")
    start_cash = pf.cash_usd
    token = Token(address="MintX", symbol="X", price_usd=1.0, liquidity_usd=100000)
    _buy(pf, token, 1000.0)

    assert pf.has_position("MintX")
    assert pf.cash_usd < start_cash
    pos = pf.positions["MintX"]
    assert pos.qty > 0
    assert pos.cost_basis_usd > 0


def test_full_sell_realizes_profit_and_closes(mem_db):
    pf = Portfolio("sniper")
    token = Token(address="MintX", symbol="X", price_usd=1.0, liquidity_usd=100000)
    _buy(pf, token, 1000.0)
    pos = pf.positions["MintX"]
    qty = pos.qty

    # fiyat 3x oldu -> kârla sat
    token_up = Token(address="MintX", symbol="X", price_usd=3.0, liquidity_usd=100000)
    sell_fill = paper_broker.execute(
        Order(bot="sniper", side=Side.SELL, token=token_up, usd_amount=0, qty=qty),
        rng=NO_FAIL)
    realized = pf.apply_sell(sell_fill, pos)

    assert realized > 0                      # 3x satış kâr getirmeli
    assert not pf.has_position("MintX")      # tam satış -> pozisyon kapandı


def test_partial_sell_keeps_position(mem_db):
    pf = Portfolio("momentum")
    token = Token(address="MintY", symbol="Y", price_usd=1.0, liquidity_usd=100000)
    _buy(pf, token, 1000.0)
    pos = pf.positions["MintY"]
    half = pos.qty / 2

    token_up = Token(address="MintY", symbol="Y", price_usd=2.0, liquidity_usd=100000)
    sell_fill = paper_broker.execute(
        Order(bot="momentum", side=Side.SELL, token=token_up, usd_amount=0, qty=half),
        rng=NO_FAIL)
    pf.apply_sell(sell_fill, pos)

    assert pf.has_position("MintY")          # yarısı satıldı, pozisyon açık
    assert pf.positions["MintY"].qty > 0
