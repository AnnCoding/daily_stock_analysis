# -*- coding: utf-8 -*-
"""
新浪行业板块 → 个股归属解析器（非东方财富免费源）

用途：作为 ``belong_boards`` 的 fallback。东方财富 ``get_belong_board`` 故障时，
用新浪行业板块（akshare ``stock_sector_spot`` + ``stock_sector_detail``）反查个股
所属行业，避免板块数据单点依赖东方财富。

构建：遍历新浪全部行业板块，取每个板块成分股，建 ``code → [板块名]`` 映射。
缓存：``data/sina_sector_cache.json``，TTL 默认 7 天（板块成分变化慢）。
首次构建需遍历约 30 个板块（约 30s），之后读缓存 O(1)。
"""
import json
import logging
import os
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

_CACHE_FILE = os.path.join("data", "sina_sector_cache.json")
_TTL_DAYS = 7
_INDICATOR = "行业"
_CODE_RE = re.compile(r"\d{6}")


def _normalize_code(code: str) -> str:
    """提取 6 位 A 股代码（兼容 600519 / 600519.SH / sh600519）。"""
    m = _CODE_RE.search(str(code))
    return m.group(0) if m else str(code).strip()


class SinaSectorResolver:
    """单例：新浪行业板块 → 个股归属映射，文件缓存 + TTL。"""

    _instance: Optional["SinaSectorResolver"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        self._cache: Dict[str, List[str]] = {}
        self._built_at: Optional[str] = None
        self._load_cache()
        self._initialized = True

    # ---- 缓存读写 ----
    def _load_cache(self) -> None:
        try:
            if os.path.exists(_CACHE_FILE):
                with open(_CACHE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._cache = {str(k): list(v) for k, v in data.get("mapping", {}).items()}
                self._built_at = data.get("built_at")
        except Exception as e:  # noqa: BLE001
            logger.debug("加载新浪板块缓存失败: %s", e)

    def _save_cache(self) -> None:
        try:
            os.makedirs(os.path.dirname(_CACHE_FILE), exist_ok=True)
            with open(_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(
                    {"built_at": self._built_at, "mapping": self._cache},
                    f,
                    ensure_ascii=False,
                )
        except Exception as e:  # noqa: BLE001
            logger.warning("保存新浪板块缓存失败: %s", e)

    def _is_fresh(self) -> bool:
        if not self._built_at:
            return False
        try:
            built = datetime.strptime(self._built_at, "%Y-%m-%d %H:%M:%S")
            return datetime.now() - built < timedelta(days=_TTL_DAYS)
        except Exception:  # noqa: BLE001
            return False

    # ---- 构建 ----
    def _build_mapping(self) -> Dict[str, List[str]]:
        import akshare as ak

        mapping: Dict[str, List[str]] = {}
        try:
            sectors = ak.stock_sector_spot(indicator=_INDICATOR)
        except Exception as e:  # noqa: BLE001
            logger.warning("获取新浪行业板块列表失败: %s", e)
            return mapping

        labels = sectors["label"].tolist() if "label" in sectors else []
        names = sectors["板块"].tolist() if "板块" in sectors else []
        sector_pairs = [(l, n) for l, n in zip(labels, names) if l]

        for label, name in sector_pairs:
            try:
                detail = ak.stock_sector_detail(sector=label)
            except Exception as e:  # noqa: BLE001
                logger.debug("获取板块 %s 成分失败: %s", name, e)
                continue
            if detail is None or "code" not in detail:
                continue
            for code in detail["code"].tolist():
                code_str = _normalize_code(str(code))
                if not code_str:
                    continue
                mapping.setdefault(code_str, [])
                if name and name not in mapping[code_str]:
                    mapping[code_str].append(name)
        return mapping

    def ensure_built(self, force: bool = False) -> None:
        """按需构建映射（过期或空时重建）。失败保留旧缓存，不抛异常。"""
        if not force and self._cache and self._is_fresh():
            return
        logger.info("[SinaSector] 构建新浪行业板块映射（首次较慢，约 30s）...")
        mapping = self._build_mapping()
        if mapping:
            self._cache = mapping
            self._built_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._save_cache()
            logger.info(
                "[SinaSector] 映射构建完成: %d 只股票覆盖", len(mapping)
            )
        else:
            logger.warning("[SinaSector] 映射构建失败，保留旧缓存")

    # ---- 查询 ----
    def get_sectors(self, code: str) -> List[str]:
        """返回个股所属新浪行业板块名列表（可能为空，不抛异常）。"""
        code_str = _normalize_code(code)
        if not code_str:
            return []
        if not self._cache or not self._is_fresh():
            try:
                self.ensure_built()
            except Exception as e:  # noqa: BLE001
                logger.warning("[SinaSector] 构建异常: %s", e)
        return list(self._cache.get(code_str, []))


def get_sectors(code: str) -> List[str]:
    """模块级便捷入口。"""
    return SinaSectorResolver().get_sectors(code)
