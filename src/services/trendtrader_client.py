# -*- coding: utf-8 -*-
"""
趋势动物 (TrendTrader) API 客户端

封装第三方趋势交易 API，供定时选股机器人使用。
- apiKey 通过 query param 传递
- 复用 tenacity 重试策略（仿 src/search_service.py），瞬时网络错误自动重试
- get_ticker_snapshot 强制要求 fields 参数，避免拉全字段产生高额计费
- 计费以官方 getSnapshotColumnBilling 实时返回为准（非 getApiDocIntro 概要）

参考：https://www.trendtrader.cn/apiData/data/getApiDocIntro
"""
import logging
from typing import Any, Dict, List, Optional

import requests
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.config import get_config

logger = logging.getLogger(__name__)

# 瞬时网络错误（可重试）
_TRANSIENT_EXCEPTIONS = (
    requests.exceptions.SSLError,
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ChunkedEncodingError,
)

_DEFAULT_BASE_URL = "https://www.trendtrader.cn/apiData/data"
_SUCCESS_CODE = "00000"


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(_TRANSIENT_EXCEPTIONS),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
def _get_with_retry(url: str, *, params: Dict[str, Any], timeout: int) -> requests.Response:
    """GET with retry on transient SSL/network errors."""
    return requests.get(url, params=params, timeout=timeout)


class TrendTraderError(Exception):
    """趋势动物 API 业务/调用错误。"""


class TrendTraderClient:
    """趋势动物 API 客户端（应用无关，按需实例化）。

    无 apiKey 时 ``enabled`` 为 False，调用会抛 ``TrendTraderError``，
    上层据此降级（不拖垮主流程）。
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = 15,
    ) -> None:
        config = get_config()
        self._api_key = api_key or getattr(config, "trendtrader_api_key", None)
        self._base_url = (
            base_url
            or getattr(config, "trendtrader_base_url", None)
            or _DEFAULT_BASE_URL
        ).rstrip("/")
        self._timeout = timeout
        self._enabled = bool(self._api_key)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _get(self, endpoint: str, **params: Any) -> List[Dict[str, Any]]:
        """调用 GET 接口，返回 data 数组；失败抛 TrendTraderError。"""
        if not self._api_key:
            raise TrendTraderError("趋势动物 API Key 未配置（TRENDTRADER_API_KEY）")
        url = f"{self._base_url}/{endpoint}"
        request_params = {"apiKey": self._api_key, **params}
        try:
            resp = _get_with_retry(url, params=request_params, timeout=self._timeout)
        except _TRANSIENT_EXCEPTIONS as e:
            raise TrendTraderError(f"趋势动物接口网络失败: {endpoint} - {e}") from e
        if resp.status_code != 200:
            raise TrendTraderError(
                f"趋势动物接口 HTTP {resp.status_code}: {endpoint}"
            )
        try:
            payload = resp.json()
        except ValueError as e:
            raise TrendTraderError(
                f"趋势动物接口返回非 JSON: {endpoint} - {e}"
            ) from e
        code = str(payload.get("code", ""))
        if code != _SUCCESS_CODE:
            raise TrendTraderError(
                f"趋势动物接口业务失败: {endpoint} code={code} msg={payload.get('msg')}"
            )
        data = payload.get("data")
        if data is None:
            return []
        if not isinstance(data, list):
            return [data]
        return data

    # ---- 免费接口 ----

    def get_update_status(self) -> List[Dict[str, Any]]:
        """各类资产数据更新状态（免费）。取数前据此确认 asOfDate 为最新交易日。"""
        return self._get("getUpdateStatus")

    def get_snapshot_column_billing(self) -> List[Dict[str, Any]]:
        """截面字段计费标准（免费，计费真源）。"""
        return self._get("getSnapshotColumnBilling")

    def get_account_balance(self, view_level: str = "summary") -> List[Dict[str, Any]]:
        """账户余额/用量/消费明细（免费）。view_level: summary / usage / ledger。"""
        return self._get("getAccountBalance", viewLevel=view_level)

    # ---- 计费接口 ----

    def search_ticker(self, keyword: str) -> List[Dict[str, Any]]:
        """名称/代码模糊搜索，返回 tmId 等（0.01 元/次）。"""
        return self._get("searchTicker", keyword=keyword)

    def get_component_ticker(
        self, tm_id: int, get_all_basic_components: bool = False
    ) -> List[Dict[str, Any]]:
        """取组合/榜单成分（0.1 元/次 + 行费，命中缓存不计费）。"""
        return self._get(
            "getComponentTicker",
            tmId=int(tm_id),
            getAllBasicComponentsFlag=1 if get_all_basic_components else 0,
        )

    def get_ticker_snapshot(
        self, tm_ids: List[Any], fields: List[str]
    ) -> List[Dict[str, Any]]:
        """取截面趋势指标（按字段×行数计费，命中缓存不计费）。

        Args:
            tm_ids: 品种 ID 列表（tmId），内部逗号拼接。
            fields: **必填**，返回字段列表。为控制成本强制要求，禁止拉全字段。

        Returns:
            data 数组，元素为各品种请求字段的取值。
        """
        if not fields:
            raise TrendTraderError(
                "get_ticker_snapshot 必须指定 fields，避免拉全字段产生高额计费"
            )
        if not tm_ids:
            return []
        tm_ids_str = ",".join(str(t) for t in tm_ids)
        fields_str = ",".join(fields)
        return self._get("getTickerSnapshot", tmIds=tm_ids_str, fields=fields_str)

    def get_balance_summary(self) -> Optional[Dict[str, Any]]:
        """便捷取账户概要（余额等），失败返回 None。"""
        try:
            data = self.get_account_balance("summary")
            return data[0] if data else None
        except TrendTraderError as e:
            logger.warning("[TrendTrader] 获取余额失败: %s", e)
            return None
