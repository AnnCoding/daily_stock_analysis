# -*- coding: utf-8 -*-
"""
趋势动物选股池调度器

每个 A 股交易日到点（默认 17:30）执行一次：扫描选股池 → 与历史对比 →
状态有更新（或首次）则推送飞书 → 写库。非交易日 / 非目标时间 / 当日已跑 均跳过。

设计要点：
- 失败不拖垮主服务（单次扫描异常仅记录日志）
- 余额低于阈值时暂停扫描并告警
- 当天仅触发一次（去重）
"""
import logging
import threading
from datetime import date, datetime
from typing import Dict, Optional

from src.config import Config, get_config
from src.core.trading_calendar import is_market_open
from src.notification_sender.trend_feishu_sender import TrendFeishuSender
from src.services.trend_pool_scanner import (
    TrendPoolDiff,
    TrendPoolScanResult,
    diff_pool,
    persist_pool,
    scan_pool,
)
from src.services.trendtrader_client import TrendTraderClient, TrendTraderError

logger = logging.getLogger(__name__)

_POLL_INTERVAL = 60  # 秒；每分钟检查一次时间槽

_FIELD_LABELS = {
    "trendStrengthGlobalCurr": "全局强度",
    "trendStrengthLocalCurr": "局部强度",
}


def _strength_label(field: str) -> str:
    return _FIELD_LABELS.get(field, field)


def format_pool_message(result: TrendPoolScanResult, diff: TrendPoolDiff) -> str:
    """把扫描结果 + diff 渲染为飞书 Markdown 文案。无标的时如实说明。"""
    label = _strength_label(result.strength_field)
    cond = f"{label} ≥ {result.strength_threshold:g}"
    lines = [f"🔥 温转热A股选股池  {result.as_of_date}（数据日）"]

    if result.is_empty:
        lines.append(f"今日无满足「{cond}」的标的。")
        lines.append(f"（「温转热A股」组合共 {result.combo_ticker_count} 只）")
        lines.append("⚠️ 仅供参考，不构成投资建议，盈亏自负")
        return "\n".join(lines)

    count_line = f"{cond}，共 {len(result.entries)} 只"
    if result.truncated:
        count_line += (
            f"（候选 {result.total_candidates} 只，按强度取前 {result.pool_max_size}）"
        )
    if diff.is_first:
        count_line += "（首次推送）"
    elif diff.has_change:
        marks = []
        if diff.added_names:
            marks.append(f"🟢+{len(diff.added_names)}")
        if diff.removed_names:
            marks.append(f"🔴-{len(diff.removed_names)}")
        count_line += f"（较 {diff.latest_date} {' '.join(marks)}）"
    else:
        count_line += "（较上次无变化）"
    lines.append(count_line)

    if diff.added_names:
        lines.append(f"🟢 新进：{'、'.join(diff.added_names)}")
    if diff.removed_names:
        lines.append(f"🔴 移出：{'、'.join(diff.removed_names)}")
    lines.append("")

    for e in result.entries:
        name = e.ticker_name or "?"
        sym = e.ticker_symbol or ""
        temp = e.temperature or "—"
        sg = f"{e.strength_global:g}" if e.strength_global is not None else "—"
        lines.append(f"{name} {sym}  {temp}｜{label} {sg}")
        if e.industry_name:
            sec_temp = e.sector_temperature or "—"
            sec_sg = (
                f"{e.sector_strength_global:g}"
                if e.sector_strength_global is not None
                else "—"
            )
            lines.append(f"  └ {e.industry_name}板块：{sec_temp}｜{label} {sec_sg}")
        elif e.industry_tm_id is None:
            lines.append("  └ 板块归属未知")

    lines.append("")
    lines.append("⚠️ 仅供参考，不构成投资建议，盈亏自负")
    return "\n".join(lines)


class TrendPoolScheduler:
    """趋势选股池调度器 — 后台线程，A 股交易日到点触发一次。"""

    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._fired_today: Dict[str, bool] = {}
        self._sender_inst: Optional[TrendFeishuSender] = None

    # ---- 生命周期 ----
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        config = get_config()
        self._thread = threading.Thread(
            target=self._run_loop, name="trend_pool_scheduler", daemon=True
        )
        self._thread.start()
        logger.info(
            "[TrendPool] 调度器已启动，触发时间: %s（仅 A 股交易日）",
            config.trendtrader_scan_time,
        )

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)

    # ---- 内部 ----
    def _sender(self) -> TrendFeishuSender:
        if self._sender_inst is None:
            self._sender_inst = TrendFeishuSender()
        return self._sender_inst

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._check_and_fire()
            except Exception as e:  # noqa: BLE001
                logger.error("[TrendPool] 调度循环异常: %s", e)
            self._stop_event.wait(_POLL_INTERVAL)

    def _check_and_fire(self) -> None:
        config = get_config()
        now = datetime.now()
        try:
            hh, mm = (config.trendtrader_scan_time or "17:30").split(":")
            target_h, target_m = int(hh), int(mm)
        except (ValueError, AttributeError):
            target_h, target_m = 17, 30

        if not (now.hour == target_h and now.minute == target_m):
            return
        if not is_market_open("cn", date.today()):
            return
        today_key = date.today().isoformat()
        if self._fired_today.get(today_key):
            return
        try:
            self.run_once()
        except Exception as e:  # noqa: BLE001
            logger.error("[TrendPool] 调度执行异常: %s", e)
        self._fired_today[today_key] = True
        # 清理历史日期 key
        self._fired_today = {k: v for k, v in self._fired_today.items() if k == today_key}

    # ---- 主逻辑（可被手动/测试直接调用）----
    def run_once(self, config: Optional[Config] = None) -> bool:
        """执行一次扫描+对比+推送+写库。返回是否成功完成扫描。"""
        config = config or get_config()
        client = TrendTraderClient()
        if not client.enabled:
            logger.warning("[TrendPool] API Key 未配置，跳过扫描")
            return False

        # 余额护栏
        balance = client.get_balance_summary()
        if balance and balance.get("balance") is not None:
            try:
                bal = float(balance["balance"])
                if bal < config.trendtrader_balance_warn_threshold:
                    logger.warning(
                        "[TrendPool] 余额 %.3f 低于阈值 %.2f，暂停扫描",
                        bal,
                        config.trendtrader_balance_warn_threshold,
                    )
                    self._sender().send(
                        f"⚠️ 趋势动物余额不足：{bal:.3f} 元（阈值 "
                        f"{config.trendtrader_balance_warn_threshold:g} 元），已暂停选股扫描。"
                    )
                    return False
            except (TypeError, ValueError):
                pass

        # 扫描
        try:
            result = scan_pool(client, config)
        except TrendTraderError as e:
            logger.error("[TrendPool] 扫描失败: %s", e)
            return False

        diff = diff_pool(result)

        # 推送策略：首次 或 有状态变化 才推（含「池子变空」这种 removed 全部的情况）
        should_push = diff.is_first or diff.has_change
        if should_push:
            pushed = self._sender().send(format_pool_message(result, diff))
            if not pushed:
                logger.warning("[TrendPool] 飞书推送未成功（webhook 未配置或发送失败）")

        # 写库（无论是否推送，记录当日池）
        try:
            persist_pool(result)
        except Exception as e:  # noqa: BLE001
            logger.error("[TrendPool] 写库失败: %s", e)

        logger.info(
            "[TrendPool] 扫描完成: 日期=%s 候选=%d 入池=%d 推送=%s",
            result.as_of_date,
            result.total_candidates,
            len(result.entries),
            should_push,
        )
        return True
