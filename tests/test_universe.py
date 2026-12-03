from marketlens.universe import SECTORS, UNIVERSE, all_tickers, stock_tickers, small_universe


def test_100_stocks_plus_benchmark():
    assert len(stock_tickers()) == 100
    assert len(all_tickers()) == 101
    assert "SPY" in all_tickers()


def test_no_duplicate_tickers():
    t = all_tickers()
    assert len(t) == len(set(t))


def test_all_11_sectors_present():
    sectors = {s for _, _, s, b in UNIVERSE if not b}
    assert sectors == set(SECTORS) and len(sectors) == 11


def test_small_universe_keeps_every_sector_and_benchmark():
    small = small_universe(2)
    assert {s for _, _, s, b in small if not b} == set(SECTORS)
    assert any(b for *_, b in small)
