# -*- coding: utf-8 -*-
"""
趋势动物选股池扫描器

职责：
- scan_pool：每交易日扫描「温转热A股」组合成分 → 按强度筛选 → 取上限 → 附板块温度强度
- diff_pool：对比最近一次历史选股池，得出新增/移除
- persist_pool：写入当日选股池到数据库

不负责调度与推送（由 trend_pool_scheduler 编排）。
计费以官方 getSnapshotColumnBilling 实时返回为准；命中缓存不计费。
"""
from dataclasses import dataclass, asdict, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from src.config import Config, get_config
from src.services.trendtrader_client import TrendTraderClient, TrendTraderError
from src.storage import DatabaseManager

_ASSET_A_SHARE = "A股"
_TEMP_FIELD = "trendTemperatureCurr"


@dataclass
class TrendPoolEntry:
    tm_id: Optional[int]
    ticker_name: Optional[str]
    ticker_symbol: Optional[str]
    strength_global: Optional[float]      # 筛选用强度字段（默认 trendStrengthGlobalCurr）的值
    temperature: Optional[str]            # 温度档位词（热/沸/温/...）
    industry_tm_id: Optional[int]
    industry_name: Optional[str]
    sector_temperature: Optional[str]
    sector_strength_global: Optional[float]

    def to_storage_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TrendPoolScanResult:
    as_of_date: str                       # 数据日期 YYYY-MM-DD
    entries: List[TrendPoolEntry]
    total_candidates: int                 # 筛选后、截断前的数量
    pool_max_size: int
    truncated: bool                       # 是否因上限截断
    combo_ticker_count: int               # 组合成分总数
    strength_field: str
    strength_threshold: float

    @property
    def is_empty(self) -> bool:
        return len(self.entries) == 0

    def to_storage_rows(self) -> List[Dict[str, Any]]:
        return [e.to_storage_dict() for e in self.entries]

    def as_of_date_obj(self) -> date:
        return datetime.strptime(self.as_of_date, "%Y-%m-%d").date()


@dataclass
class TrendPoolDiff:
    is_first: bool                        # 无历史记录
    has_change: bool
    added_names: List[str] = field(default_factory=list)
    removed_names: List[str] = field(default_factory=list)
    latest_date: Optional[str] = None     # 对比的上一池数据日期


def _to_float(v: Any) -> Optional[float]:
    if isinstance(v, (int, float)):
        return float(v)
    return None


def scan_pool(
    client: TrendTraderClient, config: Optional[Config] = None
) -> TrendPoolScanResult:
    """扫描「温转热A股」组合 → 按强度筛选 → 取上限 → 附板块温度强度。

    Args:
        client: 已配置 apiKey 的 TrendTraderClient。
        config: 可选，默认 get_config()。
    """
    config = config or get_config()
    strength_field = config.trendtrader_strength_field
    threshold = config.trendtrader_strength_threshold
    max_size = config.trendtrader_pool_max_size
    show_sector = config.trendtrader_show_sector
    hot_pool_tmid = config.trendtrader_hot_pool_tmid

    # 1) 确认 A 股数据日期
    status = client.get_update_status()
    a_share = next((s for s in status if s.get("asset") == _ASSET_A_SHARE), None)
    if not a_share or not a_share.get("asOfDate"):
        raise TrendTraderError("getUpdateStatus 未返回有效的 A 股 asOfDate")
    as_of_date = a_share["asOfDate"]

    # 2) 取组合成分
    components = client.get_component_ticker(hot_pool_tmid)
    comp_tmids = [c["tmId"] for c in components if c.get("tmId") is not None]
    if not comp_tmids:
        return TrendPoolScanResult(
            as_of_date=as_of_date, entries=[], total_candidates=0,
            pool_max_size=max_size, truncated=False, combo_ticker_count=0,
            strength_field=strength_field, strength_threshold=threshold,
        )

    # 3) 取股票快照（强度 + 温度 + 板块归属）
    stock_fields = [strength_field, _TEMP_FIELD, "industryTmId", "industryName"]
    stock_rows = client.get_ticker_snapshot(comp_tmids, stock_fields)

    # 4) 筛选 strength >= threshold
    candidates = [
        r for r in stock_rows
        if _to_float(r.get(strength_field)) is not None
        and _to_float(r.get(strength_field)) >= threshold
    ]
    total_candidates = len(candidates)

    # 5) 按强度降序取前 max_size
    candidates.sort(
        key=lambda r: _to_float(r.get(strength_field)) or -1.0,
        reverse=True,
    )
    truncated = total_candidates > max_size
    selected = candidates[:max_size]

    # 6) 板块温度强度（按 industryTmId 去重批量取）
    sector_map: Dict[Any, Dict[str, Any]] = {}
    if show_sector and selected:
        seen = set()
        sector_tmids = []
        for r in selected:
            it = r.get("industryTmId")
            if it is not None and it not in seen:
                seen.add(it)
                sector_tmids.append(it)
        if sector_tmids:
            sector_rows = client.get_ticker_snapshot(
                sector_tmids, [_TEMP_FIELD, strength_field]
            )
            for r in sector_rows:
                sector_map[r.get("tmId")] = r

    # 7) 拼装
    entries: List[TrendPoolEntry] = []
    for r in selected:
        it = r.get("industryTmId")
        sec = sector_map.get(it, {}) if show_sector else {}
        entries.append(
            TrendPoolEntry(
                tm_id=r.get("tmId"),
                ticker_name=r.get("tickerName"),
                ticker_symbol=r.get("tickerSymbol"),
                strength_global=_to_float(r.get(strength_field)),
                temperature=r.get(_TEMP_FIELD),
                industry_tm_id=it,
                industry_name=r.get("industryName"),
                sector_temperature=sec.get(_TEMP_FIELD) if show_sector else None,
                sector_strength_global=(
                    _to_float(sec.get(strength_field)) if show_sector else None
                ),
            )
        )

    return TrendPoolScanResult(
        as_of_date=as_of_date,
        entries=entries,
        total_candidates=total_candidates,
        pool_max_size=max_size,
        truncated=truncated,
        combo_ticker_count=len(comp_tmids),
        strength_field=strength_field,
        strength_threshold=threshold,
    )


def diff_pool(result: TrendPoolScanResult) -> TrendPoolDiff:
    """对比最近一次历史选股池，得出新增/移除（不写库）。

    对比基准为数据库中最近一个有记录的交易日池（可能是昨天，也可能跨周末）。
    """
    db = DatabaseManager.get_instance()
    latest = db.get_latest_trend_pool()
    today_names = {e.ticker_name for e in result.entries if e.ticker_name}

    if latest is None:
        return TrendPoolDiff(
            is_first=True,
            has_change=True,
            added_names=sorted(today_names),
            removed_names=[],
            latest_date=None,
        )

    latest_date, latest_rows = latest
    latest_names = {r.get("ticker_name") for r in latest_rows if r.get("ticker_name")}
    added = sorted(today_names - latest_names)
    removed = sorted(latest_names - today_names)
    return TrendPoolDiff(
        is_first=False,
        has_change=bool(added or removed),
        added_names=added,
        removed_names=removed,
        latest_date=str(latest_date),
    )


def persist_pool(result: TrendPoolScanResult) -> int:
    """写入当日选股池到数据库（覆盖式）。返回写入条数。"""
    db = DatabaseManager.get_instance()
    return db.save_trend_pool_daily(result.as_of_date_obj(), result.to_storage_rows())
