# -*- coding: utf-8 -*-
"""
===================================
股票分析命令
===================================

分析指定股票或已登记指数，调用 AI 生成分析报告。
"""

import logging
import re
import unicodedata
from dataclasses import replace
from typing import List, Optional, Tuple, Union

from bot.commands.base import BotCommand
from bot.models import BotMessage, BotResponse
from src.services.stock_code_utils import is_code_like, resolve_index_stock_code_for_analysis
from src.services.stock_list_parser import (
    AnalysisTarget,
    ParseStatus,
    default_index_registry,
    parse_analysis_target,
)

logger = logging.getLogger(__name__)


class AnalyzeCommand(BotCommand):
    """
    股票分析命令
    分析指定股票代码、基金代码或已登记指数，生成 AI 分析报告并推送。

    用法：
        /analyze 600519              - 分析贵州茅台（精简报告）
        /analyze 比亚迪              - 支持股票名称
        /analyze 600519 比亚迪 300750 - 支持多个股票
        /analyze 600519 full          - 分析并生成完整报告
        /analyze sh000016             - 分析上证50指数
        /analyze 930955.CSI           - 分析红利低波100指数（alias 收敛）
        /analyze 上证50               - 按注册名称分析上证50指数
    """

    @property
    def name(self) -> str:
        return "analyze"

    @property
    def aliases(self) -> List[str]:
        return ["a", "分析", "查"]

    @property
    def description(self) -> str:
        return "分析指定股票、基金或指数（基金代码需加 JJ 前缀，如 JJ023408）"

    @property
    def usage(self) -> str:
        return "/analyze <股票代码|JJ基金代码|指数代码|名称> [标的2] [full]"

    def validate_args(self, args: List[str]) -> Optional[str]:
        """验证参数（仅结构检查；语义校验在 execute 中完成）"""
        if not args:
            return "请输入股票代码、JJ+基金代码或指数名称"
        return None

    def execute(self, message: BotMessage, args: List[str]) -> BotResponse:
        """执行分析命令"""
        # 将所有参数按空格/逗号/顿号拆分
        raw_items = []
        for arg in args:
            for part in re.split(r'[,，、\s]+', arg):
                part = part.strip()
                if part:
                    raw_items.append(part)

        # 分离报告类型参数
        report_type = "simple"
        type_keywords = ["full", "完整", "详细"]
        stock_items = []
        for item in raw_items:
            if item.lower() in type_keywords:
                report_type = "full"
            else:
                # 合并被空格拆开的 ETF/LOF 名称，例如 ["创业板", "ETF"] -> ["创业板ETF"]
                if (
                    item.upper() in ("ETF", "LOF")
                    and stock_items
                    and re.search(r'[\u4e00-\u9fff]', stock_items[-1])
                ):
                    stock_items[-1] = f"{stock_items[-1]}{item.upper()}"
                else:
                    stock_items.append(item)

        if not stock_items:
            return BotResponse.error_response("请输入股票代码、JJ+基金代码或指数名称")

        # 解析所有标的（股票/基金/指数），同时收集用户问题文本
        resolved_targets: List[Tuple[str, Optional[AnalysisTarget]]] = []
        failed: List[str] = []
        error_messages: List[str] = []
        question_parts: List[str] = []
        for item in stock_items:
            code, target_or_err = self._resolve_analysis_input(item)
            if code is not None and not isinstance(target_or_err, str):
                resolved_targets.append((code, target_or_err))
            else:
                # 尝试剥离前导非数字非字母字符（处理"下300001"等粘连情况）
                stripped = re.sub(r'^[^\da-zA-Z]+', '', item)
                if stripped and stripped != item:
                    stripped_code, stripped_target = self._resolve_analysis_input(stripped)
                    if stripped_code is not None and not isinstance(stripped_target, str):
                        resolved_targets.append((stripped_code, stripped_target))
                        continue
                # 包含中文且不像代码的，视为用户问题
                if re.search(r'[\u4e00-\u9fff]', item) and not is_code_like(item):
                    question_parts.append(item)
                else:
                    failed.append(item)
                    if isinstance(target_or_err, str):
                        error_messages.append(target_or_err)

        if not resolved_targets:
            if error_messages and len(error_messages) == 1 and not question_parts:
                return BotResponse.error_response(error_messages[0])
            failed_label = ", ".join(failed) if failed else ", ".join(question_parts)
            return BotResponse.error_response(
                f"无法识别: {failed_label}\n"
                f"请输入股票代码（如 600519）、JJ+基金代码（如 JJ023408）或指数代码/名称"
            )

        # 拼接用户问题
        user_question = '，'.join(question_parts) if question_parts else None
        codes = [c for c, _ in resolved_targets]

        logger.info(f"[AnalyzeCommand] 分析标的: {codes}, 报告类型: {report_type}, 用户问题: {user_question}")

        try:
            from src.services.task_service import get_task_service
            from src.enums import ReportType

            service = get_task_service()

            # 提交分析任务
            success_codes = []
            last_task_id = ""
            for code, analysis_target in resolved_targets:
                result = service.submit_analysis(
                    code=code,
                    report_type=ReportType.from_str(report_type),
                    source_message=message,
                    user_question=user_question,
                    analysis_target=analysis_target,
                )
                if result.get("success"):
                    success_codes.append(code)
                    last_task_id = result.get("task_id", "")
                else:
                    failed.append(code)

            if success_codes:
                code_list = "、".join(f"`{c}`" for c in success_codes)
                logger.info(f"[AnalyzeCommand] 分析任务已提交: {success_codes}")
                response = BotResponse(
                    text=f"分析任务已提交（{code_list}），完成后将自动推送结果。",
                    markdown=True,
                    reaction_only=True,
                    at_user=False,
                )
                response.extra = {
                    "task_id": last_task_id,
                    "stock_code": success_codes[0],
                }
                return response
            else:
                return BotResponse.error_response("提交分析任务失败")

        except Exception as e:
            logger.error(f"[AnalyzeCommand] Execution failed: {e}")
            return BotResponse.error_response(f"分析失败: {str(e)[:100]}")

    def _resolve_analysis_input(
        self, raw: str
    ) -> Tuple[Optional[str], Union[AnalysisTarget, str, None]]:
        """Resolve one ``/analyze`` argument into ``(code, analysis_target)``.

        Registered index first, existing stock-name resolution as fallback.

        1. Explicit index identity/alias (``sh000016`` / ``930955.CSI`` /
           ``csi930955``) via
           :meth:`IndexRegistry.find_by_explicit_key`.
        2. Exact registered display name (``上证50``) via
           :meth:`IndexRegistry.find_by_display_name` — before any stock-name
           fallback; ambiguous names fail with an explicit error.
        3. Parser INDEX acceptance: when :func:`parse_analysis_target`
           classifies the raw input as INDEX (e.g. dotted-prefix aliases such
           as ``SH.000016`` the registry key lookup misses), submit the
           registry canonical with the matching structured target. Parser
           STOCK results are deliberately ignored here so the legacy stock
           gate stays authoritative for stock shapes.
        4. Explicit CSI forms (``csi`` + one or more digits, or one or more
           digits + ``.csi``) that no registry entry claimed — they surface
           the parser's ``unsupported`` details (never a stock-name fallback
           or a US-ticker guess).
        5. Legacy stock-code gate, preserved exactly as before this change
           (case-insensitive): A-share six digits, ``HK`` + five digits, and
           US 1-5 letters with optional ``.XX`` suffix. Matches keep the
           legacy code path (no structured target) so lowercase real tickers
           like ``usfd`` still resolve to ``USFD``.
        6. Any remaining parser-UNSUPPORTED input (e.g. ``us1``,
           ``600519.BJ``, ``1234567.SH``) is an explicit error — never sent
           into stock-name resolution.
        7. Anything code-like the legacy gate rejected (``12345``, bare
           ``00700``, ``600519.SH``, unregistered ``sh999999``) is an
           explicit error — never silently submitted.
        8. Non-code names through :func:`resolve_name_to_code` (stock only).

        Only INDEX targets are carried downstream; stock inputs keep the
        legacy code path so ``600519`` is never rewritten into a parser
        canonical. On failure returns ``(None, error_message)``.
        """
        from src.services.name_to_code_resolver import resolve_name_to_code

        registry = default_index_registry()

        # 1) Explicit index identity/alias — registered index wins over any
        #    stock-name fallback and is submitted with its lowercase
        #    canonical_id verbatim.
        if registry.find_by_explicit_key(raw) is not None:
            target = parse_analysis_target(raw, registry=registry)
            return target.canonical_id, target

        # 2) Exact registered display name — independent of identity aliases;
        #    a Chinese name must never become a parser identity alias.
        if registry.is_ambiguous_display_name(raw):
            return None, (
                f"指数名称 `{raw}` 存在歧义，请改用显式代码（如 `sh000016`）"
            )
        entry = registry.find_by_display_name(raw)
        if entry is not None:
            target = replace(
                parse_analysis_target(entry.canonical_id, registry=registry),
                raw_input=raw,
            )
            return target.canonical_id, target

        # 3) Parser INDEX acceptance — the shared parser recognizes forms the
        #    registry key lookup above misses (e.g. dotted-prefix aliases
        #    ``SH.000016`` / ``SZ.399001``). Only an INDEX result short-circuits
        #    here; STOCK and UNSUPPORTED results continue to the legacy gates
        #    below so the legacy stock contract stays authoritative.
        target = parse_analysis_target(raw, registry=registry)
        if target.asset_type == ParseStatus.INDEX:
            return target.canonical_id, target

        # 4) Explicit CSI forms — registered ones were claimed in step 1, so
        #    anything reaching here is unregistered and must surface the
        #    parser's UNSUPPORTED details. The full numeric explicit CSI
        #    family (``csi`` + one or more digits, or one or more digits +
        #    ``.csi``) is covered, not only six-digit forms.
        normalized = unicodedata.normalize("NFKC", raw).strip().casefold()
        if re.fullmatch(r"(?:csi\d+|\d+\.csi)", normalized):
            reason = target.unsupported_reason or f"无法识别标的: {raw}"
            return None, f"无法分析 `{raw}`：{reason}"

        # 5) Legacy stock-code gate — case-insensitive, exactly the shapes the
        #    old ``validate_args`` accepted. Matches keep the legacy code
        #    path (no structured target), including lowercase real tickers
        #    like ``usfd`` -> ``USFD``.
        upper = raw.upper()
        if upper in ("ETF", "LOF"):
            return None, f"无法识别标的: {raw}（请提供具体 ETF 名称或 6 位代码，如 创业板ETF 或 159915）"
        if (
            re.fullmatch(r"\d{6}", upper)
            or re.fullmatch(r"JJ\d{6}", upper)
            or re.fullmatch(r"HK\d{5}", upper)
            or re.fullmatch(r"[A-Z]{1,5}(?:\.[A-Z]{1,2})?", upper)
        ):
            if re.fullmatch(r"JJ\d{6}", upper):
                return upper, None
            return resolve_index_stock_code_for_analysis(raw), None

        # 6) Any remaining parser-UNSUPPORTED input is an explicit error —
        #    never sent into stock-name resolution. This covers malformed
        #    code shapes the parser rejected (``us1``, ``600519.BJ``,
        #    ``1234567.SH``) that the legacy gate above did not claim.
        if target.asset_type == ParseStatus.UNSUPPORTED:
            reason = target.unsupported_reason or f"无法识别标的: {raw}"
            return None, f"无法分析 `{raw}`：{reason}"

        # 7) Code-like inputs the legacy gate rejected are explicit errors —
        #    never submitted, never routed into stock-name resolution. This
        #    includes ``sh``/``sz`` prefixed six-digit forms (``sh999999``)
        #    that ``is_code_like`` misses because the bare digits classify as
        #    a different exchange.
        if is_code_like(raw) or re.fullmatch(r"(?:sh|sz)\d{6}", normalized):
            return None, (
                f"无效的标的代码: `{raw}`"
                f"（A股6位数字 / HK+5位数字 / 美股1-5个字母 / 已登记指数代码或名称）"
            )

        # 8) Name input → stock-name fallback.
        code = resolve_name_to_code(raw)
        if not code:
            return None, f"无法识别标的: {raw}"
        return code, None
