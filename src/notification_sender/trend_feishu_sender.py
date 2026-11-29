# -*- coding: utf-8 -*-
"""
趋势选股池飞书推送（自定义机器人 webhook）

复用 FeishuSender 的 webhook 基础（URL / 加签 / 关键词 / 分段），但覆盖单条发送：
用「内联交互卡片（lark_md）」而非模板卡片——自定义机器人 webhook 无模板权限，
模板卡片会被飞书拒绝（code=11246 template is not visible to app）。
内联卡片不依赖模板、支持 Markdown 渲染。与日常分析 bot 完全独立。
"""
import logging
from typing import Any, Dict, Optional

import requests

from src.config import Config, get_config
from src.formatters import format_feishu_markdown
from src.notification_sender.feishu_sender import FeishuSender

logger = logging.getLogger(__name__)

_CARD_TITLE = "趋势选股池"


class TrendFeishuSender(FeishuSender):
    """趋势选股池专用飞书 webhook 推送（内联卡片，不依赖模板）。"""

    def __init__(self, config: Optional[Config] = None):
        config = config or get_config()
        super().__init__(config)
        # 覆盖为趋势专用 webhook（与日常分析 bot 的 FEISHU_WEBHOOK_URL 分开）
        self._feishu_url = getattr(config, "trend_feishu_webhook_url", None)
        self._feishu_secret = (
            getattr(config, "trend_feishu_webhook_secret", None) or ""
        ).strip()
        self._feishu_keyword = (
            getattr(config, "trend_feishu_webhook_keyword", None) or ""
        ).strip()

    @property
    def configured(self) -> bool:
        return bool(self._feishu_url)

    def send(self, content: str) -> bool:
        """推送 Markdown 内容到趋势飞书群。未配置或失败返回 False。"""
        if not self.configured:
            logger.warning(
                "[TrendFeishu] webhook 未配置（TREND_FEISHU_WEBHOOK_URL），跳过推送"
            )
            return False
        try:
            return self.send_to_feishu(content)
        except Exception as e:  # noqa: BLE001
            logger.error("[TrendFeishu] 推送异常: %s", e)
            return False

    def _send_feishu_message(
        self, content: str, *, timeout_seconds: Optional[float] = None
    ) -> bool:
        """覆盖父类：用内联交互卡片（lark_md）替代模板卡片。

        webhook 自定义机器人无模板权限，模板卡片会被拒（code=11246）；
        内联卡片不依赖模板且支持 Markdown 渲染。
        """
        prepared = self._apply_keyword_prefix(content)
        security = self._build_security_fields()

        def _post(payload: Dict[str, Any]) -> bool:
            request_payload = {**payload, **security}
            try:
                response = requests.post(
                    self._feishu_url,
                    json=request_payload,
                    timeout=timeout_seconds or 30,
                    verify=self._webhook_verify_ssl,
                )
            except requests.RequestException as e:  # noqa: BLE001
                logger.error("[TrendFeishu] 请求异常: %s", e)
                return False
            if response.status_code != 200:
                logger.error(
                    "[TrendFeishu] HTTP %s: %s", response.status_code, response.text
                )
                return False
            result = response.json()
            code = result.get("code") if "code" in result else result.get("StatusCode")
            if code == 0:
                logger.info("[TrendFeishu] 推送成功（内联卡片）")
                return True
            logger.error(
                "[TrendFeishu] 飞书错误 code=%s msg=%s", code, result.get("msg")
            )
            return False

        # 内联交互卡片（lark_md）
        formatted = format_feishu_markdown(prepared)
        inline_card = {
            "config": {"wide_screen_mode": True},
            "header": {"title": {"tag": "plain_text", "content": _CARD_TITLE}},
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": formatted}}
            ],
        }
        if _post({"msg_type": "interactive", "card": inline_card}):
            return True
        # 回退纯文本
        return _post({"msg_type": "text", "content": {"text": prepared}})
