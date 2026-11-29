import pytest
from data_provider.yfinance_fetcher import YfinanceFetcher


@pytest.mark.parametrize("code,expected", [
    ("00941", "0941.HK"), ("hk00941", "0941.HK"),
    ("09988", "9988.HK"), ("000001", "000001.SZ"),
    ("601857", "601857.SS"), ("AAPL", "AAPL"),
])
def test_market_conversion(code, expected):
    assert YfinanceFetcher()._convert_stock_code(code) == expected
