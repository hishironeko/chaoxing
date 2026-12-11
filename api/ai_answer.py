"""Shared answer parsing and option matching for question sources."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

import requests

from api.logger import logger
from api.answer_matching import (
    AnswerMatch,
    AnswerQuestion,
    JsonValue as MatchingJsonValue,
    format_question,
    match_answer_to_options,
    parse_ai_answer,
)

JsonValue = MatchingJsonValue

SYSTEM_PROMPT = """你是一个专业的在线考试答题助手。

你的任务是根据用户提供的题目和选项，判断正确答案。

必须遵守以下规则：

1. 仔细分析题目和所有选项。
2. 根据题目内容判断正确答案。
3. 不要输出分析过程。
4. 不要解释答案。
5. 不要输出任何额外文字。
6. 不要输出 Markdown。
7. 不要输出代码块。
8. 不要输出“答案：”。
9. 单选题只能输出一个选项字母。
10. 多选题输出所有正确选项字母，并按照 A,B,C,D 的顺序排列。
11. 判断题只输出对应的选项字母。
12. 最终输出必须严格符合要求的格式。

单选题示例输出：

B

多选题示例输出：

A,C,D

判断题示例输出：

A

除了最终答案之外，不允许输出任何内容。"""

class ChatResponse(Protocol):
    status_code: int
    text: str

    def json(self) -> JsonValue: ...


class ChatTransport(Protocol):
    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        json: Mapping[str, JsonValue],
        timeout: float,
    ) -> ChatResponse: ...


class RequestsChatTransport:
    """使用项目现有 requests 依赖的 OpenAI-compatible HTTP 适配器。"""

    def __init__(self) -> None:
        self._session = requests.Session()

    def post(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        json: Mapping[str, JsonValue],
        timeout: float,
    ) -> ChatResponse:
        return self._session.post(url, headers=dict(headers), json=json, timeout=timeout)


@dataclass(frozen=True, slots=True)
class AIConfig:
    """AI 兜底客户端的运行配置。"""

    enabled: bool = False
    api_base: str = ""
    api_key: str = ""
    model: str = ""
    temperature: float = 0.0
    timeout: float = 30.0
    max_retries: int = 2
    retry_delay: float = 1.0
    verify_cache_answer: bool = False
    fallback_api_base: str = ""
    fallback_api_key: str = ""
    fallback_model: str = ""

    @classmethod
    def from_mapping(cls, config: Mapping[str, str | int | float | bool]) -> AIConfig:
        """从现有 config.ini 的 tiku 配置读取 AI 兜底字段。"""
        return cls(
            enabled=_as_bool(_first_config(config, "ai_enabled", "enabled", default=False)),
            api_base=str(
                _first_config(
                    config,
                    "ai_base",
                    "ai_api_base",
                    "api_base",
                    "ai_endpoint",
                    default="",
                )
            ).strip(),
            api_key=str(
                _first_config(config, "ai_key", "api_key", "key", default="")
            ).strip(),
            model=str(
                _first_config(config, "ai_model", "model", default="")
            ).strip(),
            temperature=_as_float(_first_config(config, "ai_temperature", "temperature", default=0.0), 0.0),
            timeout=_as_float(_first_config(config, "ai_timeout", "timeout", default=30.0), 30.0),
            max_retries=max(
                1,
                _as_int(_first_config(config, "ai_max_retries", "max_retries", default=2), 2),
            ),
            retry_delay=max(
                0.0,
                _as_float(_first_config(config, "ai_retry_delay", "retry_delay", default=1.0), 1.0),
            ),
            verify_cache_answer=_as_bool(
                _first_config(config, "verify_cache_answer", "ai_verify_cache_answer", default=False)
            ),
            fallback_api_base=str(
                _first_config(config, "fallback_api_base", "ai_fallback_api_base", default="")
            ).strip(),
            fallback_api_key=str(
                _first_config(config, "fallback_api_key", "ai_fallback_api_key", default="")
            ).strip(),
            fallback_model=str(
                _first_config(config, "fallback_model", "ai_fallback_model", default="")
            ).strip(),
        )

    def fallback(self) -> AIConfig | None:
        fallback_base = self.fallback_api_base or self.api_base
        fallback_key = self.fallback_api_key or self.api_key
        if not (fallback_base and fallback_key and self.fallback_model):
            return None
        return AIConfig(
            enabled=self.enabled,
            api_base=fallback_base,
            api_key=fallback_key,
            model=self.fallback_model,
            temperature=self.temperature,
            timeout=self.timeout,
            max_retries=self.max_retries,
            retry_delay=self.retry_delay,
        )


def _first_config(
    config: Mapping[str, str | int | float | bool],
    *keys: str,
    default: str | int | float | bool,
) -> str | int | float | bool:
    for key in keys:
        value = config.get(key)
        if value not in (None, ""):
            return value
    return default


def _as_bool(value: str | int | float | bool) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on", "y"}


def _as_int(value: str | int | float | bool, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: str | int | float | bool, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class AIAnswerService:
    """通过 OpenAI Chat Completions 兼容接口提供答案兜底。"""

    _RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})

    def __init__(
        self,
        config: AIConfig,
        transport: ChatTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.transport = transport or RequestsChatTransport()
        self._sleep = sleep
        # 模型一旦拒绝 temperature，后续请求直接省略，避免每次都先吃一个 400
        self._omit_temperature = False

    def answer(self, question: AnswerQuestion) -> AnswerMatch | None:
        """请求、解析并验证一道题，所有外部失败均返回 None。"""
        if not self.config.enabled:
            return None
        if not self.config.api_base or not self.config.api_key or not self.config.model:
            logger.warning("AI答题兜底配置不完整，已跳过")
            return None

        endpoint = self._endpoint()
        messages: list[JsonValue] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": format_question(question)},
        ]
        payload = self._build_payload(messages)
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        for attempt in range(1, self.config.max_retries + 1):
            try:
                response = self.transport.post(
                    endpoint,
                    headers=headers,
                    json=payload,
                    timeout=self.config.timeout,
                )
            except requests.RequestException as exc:
                if attempt == self.config.max_retries:
                    logger.warning(f"AI答题请求超时或网络错误，已停止重试: {exc}")
                    return None
                self._sleep(self.config.retry_delay * attempt)
                continue

            # 部分模型（如 kimi-k3）不接受 temperature，去掉该参数立即重试一次
            if self._rejected_temperature(response, payload):
                logger.warning(
                    f"模型不支持 temperature 参数，后续请求将省略该参数，响应={_response_snippet(response)}"
                )
                self._omit_temperature = True
                payload = self._build_payload(messages)
                try:
                    response = self.transport.post(
                        endpoint,
                        headers=headers,
                        json=payload,
                        timeout=self.config.timeout,
                    )
                except requests.RequestException as exc:
                    logger.warning(f"AI答题请求超时或网络错误，已停止重试: {exc}")
                    return None

            if response.status_code in {401, 403}:
                logger.warning(
                    f"AI答题鉴权失败，状态码={response.status_code}，响应={_response_snippet(response)}"
                )
                return None
            if response.status_code != 200:
                if response.status_code not in self._RETRYABLE_STATUS or attempt == self.config.max_retries:
                    logger.warning(
                        f"AI答题请求失败，状态码={response.status_code}，"
                        f"尝试={attempt}/{self.config.max_retries}，响应={_response_snippet(response)}"
                    )
                    return None
                logger.debug(
                    f"AI答题请求失败，状态码={response.status_code}，准备第 {attempt + 1} 次尝试，"
                    f"响应={_response_snippet(response)}"
                )
                self._sleep(self.config.retry_delay * attempt)
                continue

            try:
                data = response.json()
            except (ValueError, json.JSONDecodeError) as exc:
                logger.warning(f"AI答题响应 JSON 解析失败: {exc}")
                return None
            content = _extract_chat_content(data)
            result = parse_ai_answer(content, question)
            if result is None:
                logger.warning("AI答题返回空或非法选项")
            return result
        return None

    def _endpoint(self) -> str:
        base = self.config.api_base.rstrip("/")
        return base if base.endswith("/chat/completions") else f"{base}/chat/completions"

    def _build_payload(self, messages: list[JsonValue]) -> dict[str, JsonValue]:
        """组装请求体；temperature 在模型不兼容时会被省略。"""
        payload: dict[str, JsonValue] = {
            "model": self.config.model,
            "messages": messages,
        }
        if not self._omit_temperature and self.config.temperature is not None:
            payload["temperature"] = self.config.temperature
        return payload

    @staticmethod
    def _rejected_temperature(response: ChatResponse, payload: Mapping[str, JsonValue]) -> bool:
        """判断 400 是否由模型不接受 temperature 引起。"""
        if "temperature" not in payload or response.status_code != 400:
            return False
        try:
            text = (response.text or "").lower()
        except Exception:
            return False
        if "temperature" not in text:
            return False
        return any(
            hint in text
            for hint in ("not supported", "unsupported", "invalid", "unknown")
        )


def _response_snippet(response: ChatResponse, limit: int = 300) -> str:
    """截断上游响应体用于日志，避免刷屏也不丢关键错误信息。"""
    try:
        text = response.text or ""
    except Exception:
        return "<无法读取响应体>"
    text = " ".join(text.split())
    if not text:
        return "<空响应体>"
    if len(text) > limit:
        return text[:limit] + "…"
    return text


def _extract_chat_content(data: JsonValue) -> str:
    if not isinstance(data, dict):
        return ""
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    return content if isinstance(content, str) else ""
