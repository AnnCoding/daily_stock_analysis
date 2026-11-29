# -*- coding: utf-8 -*-
"""
趋势选股池扫描器单元测试（mock 客户端，不联网、不计费）。

覆盖：强度筛选、上限截断、板块去重、板块缺失不编造、diff（首次/变化/无变化）、文案。
"""
import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.services import trend_pool_scanner as tps
from src.services.trend_pool_scheduler import format_pool_message


def _config(**overrides):
    base = dict(
        trendtrader_strength_field="trendStrengthGlobalCurr",
        trendtrader_strength_threshold=90.0,
        trendtrader_pool_max_size=20,
        trendtrader_show_sector=True,
        trendtrader_hot_pool_tmid=622466,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _client(stock_rows, sector_rows=None, components=None, as_of="2026-07-22"):
    client = MagicMock()
    client.get_update_status.return_value = [{"asset": "A股", "asOfDate": as_of}]
    client.get_component_ticker.return_value = components if components is not None else [
        {"tmId": 1}, {"tmId": 2}, {"tmId": 3},
    ]
    calls = []

    def _snap(tm_ids, fields):
        calls.append(1)
        return stock_rows if len(calls) == 1 else (sector_rows or [])

    client.get_ticker_snapshot.side_effect = _snap
    client._snap_calls = calls
    return client


@pytest.mark.unit
def test_filters_by_strength_and_attaches_sector():
    client = _client(
        stock_rows=[
            {"tmId": 1, "tickerName": "A", "tickerSymbol": "600001.SH",
             "trendStrengthGlobalCurr": 95.0, "trendTemperatureCurr": "热",
             "industryTmId": 10, "industryName": "电力"},
            {"tmId": 2, "tickerName": "B", "trendStrengthGlobalCurr": 80.0,
             "trendTemperatureCurr": "温", "industryTmId": 11, "industryName": "半导体"},
        ],
        sector_rows=[{"tmId": 10, "trendTemperatureCurr": "平", "trendStrengthGlobalCurr": 84.9}],
    )
    result = tps.scan_pool(client, _config())
    assert not result.is_empty
    assert len(result.entries) == 1
    assert result.entries[0].ticker_name == "A"
    assert result.entries[0].sector_strength_global == 84.9
    assert result.entries[0].sector_temperature == "平"


@pytest.mark.unit
def test_empty_when_none_qualified():
    client = _client(stock_rows=[{"tmId": 1, "tickerName": "A", "trendStrengthGlobalCurr": 50.0}])
    result = tps.scan_pool(client, _config())
    assert result.is_empty
    assert result.combo_ticker_count == 3
    assert len(client._snap_calls) == 1  # 无候选 → 不查板块


@pytest.mark.unit
def test_truncates_to_max_size_descending():
    rows = [
        {"tmId": i, "tickerName": f"N{i}", "trendStrengthGlobalCurr": 90.0 + i, "industryTmId": 100}
        for i in range(5)
    ]
    client = _client(stock_rows=rows, sector_rows=[{"tmId": 100, "trendStrengthGlobalCurr": 50.0}])
    result = tps.scan_pool(client, _config(trendtrader_pool_max_size=2))
    assert result.truncated
    assert result.total_candidates == 5
    assert len(result.entries) == 2
    assert result.entries[0].strength_global == 94.0  # 降序取最大


@pytest.mark.unit
def test_sector_dedup_single_query():
    client = _client(
        stock_rows=[
            {"tmId": 1, "tickerName": "A", "trendStrengthGlobalCurr": 95.0, "industryTmId": 10, "industryName": "电力"},
            {"tmId": 2, "tickerName": "B", "trendStrengthGlobalCurr": 94.0, "industryTmId": 10, "industryName": "电力"},
        ],
        sector_rows=[{"tmId": 10, "trendStrengthGlobalCurr": 80.0}],
    )
    tps.scan_pool(client, _config())
    sector_call_tmids = client.get_ticker_snapshot.call_args_list[1].args[0]
    assert sector_call_tmids == [10]  # 同板块去重后只查一次


@pytest.mark.unit
def test_missing_sector_not_fabricated():
    client = _client(stock_rows=[
        {"tmId": 1, "tickerName": "A", "trendStrengthGlobalCurr": 95.0, "industryTmId": None, "industryName": None}
    ], sector_rows=[])
    result = tps.scan_pool(client, _config())
    e = result.entries[0]
    assert e.industry_tm_id is None
    assert e.sector_strength_global is None
    assert e.sector_temperature is None


def _entry(name):
    return tps.TrendPoolEntry(
        tm_id=abs(hash(name)) & 0xFFFF, ticker_name=name, ticker_symbol=None,
        strength_global=95.0, temperature="热", industry_tm_id=None,
        industry_name=None, sector_temperature=None, sector_strength_global=None,
    )


def _result(names):
    return tps.TrendPoolScanResult(
        as_of_date="2026-07-22", entries=[_entry(n) for n in names],
        total_candidates=len(names), pool_max_size=20, truncated=False,
        combo_ticker_count=17, strength_field="trendStrengthGlobalCurr",
        strength_threshold=90.0,
    )


@pytest.mark.unit
def test_diff_first_run(monkeypatch):
    monkeypatch.setattr(tps.DatabaseManager, "get_instance",
                        lambda: MagicMock(get_latest_trend_pool=lambda: None))
    diff = tps.diff_pool(_result(["A", "B"]))
    assert diff.is_first and diff.has_change
    assert set(diff.added_names) == {"A", "B"}


@pytest.mark.unit
def test_diff_added_and_removed(monkeypatch):
    latest = ("2026-07-21", [{"ticker_name": "A"}, {"ticker_name": "B"}])
    monkeypatch.setattr(tps.DatabaseManager, "get_instance",
                        lambda: MagicMock(get_latest_trend_pool=lambda: latest))
    diff = tps.diff_pool(_result(["A", "C"]))
    assert not diff.is_first and diff.has_change
    assert diff.added_names == ["C"]
    assert diff.removed_names == ["B"]


@pytest.mark.unit
def test_diff_no_change(monkeypatch):
    latest = ("2026-07-21", [{"ticker_name": "A"}, {"ticker_name": "B"}])
    monkeypatch.setattr(tps.DatabaseManager, "get_instance",
                        lambda: MagicMock(get_latest_trend_pool=lambda: latest))
    diff = tps.diff_pool(_result(["A", "B"]))
    assert not diff.has_change


@pytest.mark.unit
def test_format_message_empty_does_not_fabricate():
    msg = format_pool_message(_result([]), tps.TrendPoolDiff(is_first=True, has_change=True))
    assert "无满足" in msg
    assert "组合共 17 只" in msg
    assert "N0" not in msg  # 不编造标的


@pytest.mark.unit
def test_format_message_with_entries_and_sector():
    result = tps.TrendPoolScanResult(
        as_of_date="2026-07-22",
        entries=[tps.TrendPoolEntry(
            tm_id=1, ticker_name="长江电力", ticker_symbol="600900.SH",
            strength_global=96.0, temperature="热", industry_tm_id=10,
            industry_name="电力", sector_temperature="平", sector_strength_global=84.9,
        )],
        total_candidates=1, pool_max_size=20, truncated=False, combo_ticker_count=17,
        strength_field="trendStrengthGlobalCurr", strength_threshold=90.0,
    )
    msg = format_pool_message(result, tps.TrendPoolDiff(is_first=True, has_change=True))
    assert "长江电力" in msg
    assert "电力板块" in msg
    assert "全局强度" in msg
    assert "仅供参考" in msg
