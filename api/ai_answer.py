"""Shared answer parsing and option matching for question sources."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol

import requests

from api.logger import logger


_OPTION_PREFIX = re.compile(r"^\s*([A-Za-z])(?:\s*[.、)）:]\s*|\s+)(.*?)\s*$")
_ANSWER_PREFIX = re.compile(r"^\s*(?:答案\s*(?:是|为)?\s*[:：]?\s*)", re.IGNORECASE)
_MULTI_SEPARATOR = re.compile(r"[,，\n\r\t;；、|/]+")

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

type JsonScalar = str | int | float | bool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]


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


@dataclass(frozen=True, slots=True)
class AnswerQuestion:
    """题目的最小结构化表示，供答案来源共同使用。"""

    title: str
    question_type: str
    options: tuple[str, ...]

    @classmethod
    def from_parts(
        cls,
        title: str,
        question_type: str,
        options: str | Sequence[str] | None,
    ) -> AnswerQuestion:
        """从现有题目字段解析出结构化题目。"""
        if options is None:
            option_lines: Sequence[str] = ()
        elif isinstance(options, str):
            option_lines = options.splitlines()
        else:
            option_lines = options
        return cls(
            title=title,
            question_type=question_type,
            options=tuple(line.strip() for line in option_lines if str(line).strip()),
        )


@dataclass(frozen=True, slots=True)
class AnswerMatch:
    """答案在当前题目中的提交值和缓存值。"""

    submit_value: str
    cache_value: str


@dataclass(frozen=True, slots=True)
class _Option:
    label: str
    text: str


def _normalise_text(value: str) -> str:
    return re.sub(r"\s+", "", value).strip(".,，。；;：:")


def _options(question: AnswerQuestion) -> tuple[_Option, ...]:
    parsed: list[_Option] = []
    for index, raw in enumerate(question.options):
        match = _OPTION_PREFIX.match(raw)
        if match:
            label, text = match.groups()
        else:
            label, text = chr(ord("A") + index), raw
        parsed.append(_Option(label.upper(), text.strip()))
    return tuple(parsed)


def _clean_answer_text(raw_answer: str) -> str:
    text = raw_answer.strip()
    text = re.sub(r"^```(?:text|json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = _ANSWER_PREFIX.sub("", text, count=1)
    return text.strip().strip("。．.!！:：")


def _answer_tokens(raw_answer: str) -> list[str]:
    text = _clean_answer_text(raw_answer)
    if not text:
        return []
    if _MULTI_SEPARATOR.search(text):
        return [part.strip() for part in _MULTI_SEPARATOR.split(text) if part.strip()]
    compact = re.sub(r"\s+", "", text)
    if len(compact) > 1 and compact.isalpha() and compact.isascii():
        return list(compact)
    return [text]


def _find_option(value: str, options: tuple[_Option, ...]) -> _Option | None:
    normalised = _normalise_text(value)
    for option in options:
        if normalised == option.label or normalised == _normalise_text(option.text):
            return option
    return None


def match_answer_to_options(question: AnswerQuestion, raw_answer: str) -> AnswerMatch | None:
    """严格把答案来源映射为当前题目的提交值和缓存文字。"""
    answer = _clean_answer_text(raw_answer)
    options = _options(question)
    if question.question_type in {"completion", "shortanswer", "unknown"}:
        if answer:
            return AnswerMatch(answer, answer)
        return None
    if not options:
        return None

    tokens = _answer_tokens(answer)
    if not tokens:
        return None
    if question.question_type == "multiple":
        matched: list[_Option] = []
        for token in tokens:
            option = _find_option(token, options)
            if option is None or option in matched:
                return None
            matched.append(option)
        matched.sort(key=lambda option: option.label)
        return AnswerMatch(
            submit_value=",".join(option.label for option in matched),
            cache_value="\n".join(option.text for option in matched),
        )

    option = _find_option(tokens[0], options) if len(tokens) == 1 else None
    if option is None:
        return None
    if question.question_type == "judgement":
        return AnswerMatch(submit_value=option.text, cache_value=option.text)
    return AnswerMatch(submit_value=option.label, cache_value=option.text)


def _answer_value_to_text(value: JsonValue) -> str:
    if isinstance(value, list):
        return "\n".join(str(item) for item in value if str(item).strip())
    if isinstance(value, str):
        return value
    return ""


def parse_ai_answer(raw_content: str, question: AnswerQuestion) -> AnswerMatch | None:
    """清洗 AI 响应并严格映射到题目选项。"""
    cleaned = _clean_answer_text(raw_content)
    if not cleaned:
        return None
    candidate = cleaned
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        candidate = _answer_value_to_text(payload.get("Answer") or payload.get("answer"))
    return match_answer_to_options(question, candidate)


def format_question(question: AnswerQuestion) -> str:
    """将结构化题目格式化为 AI 可读的纯文本。"""
    type_names = {
        "single": "单选题",
        "multiple": "多选题",
        "completion": "填空题",
        "judgement": "判断题",
        "shortanswer": "简答题",
    }
    type_name = type_names.get(question.question_type, question.question_type)
    options = "\n".join(question.options)
    result = f"题型：{type_name}\n\n题目：\n{question.title}"
    if options:
        result = f"{result}\n\n选项：\n{options}"
    return result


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

    def answer(self, question: AnswerQuestion) -> AnswerMatch | None:
        """请求、解析并验证一道题，所有外部失败均返回 None。"""
        if not self.config.enabled:
            return None
        if not self.config.api_base or not self.config.api_key or not self.config.model:
            logger.warning("AI答题兜底配置不完整，已跳过")
            return None

        endpoint = self._endpoint()
        payload: dict[str, JsonValue] = {
            "model": self.config.model,
            "temperature": self.config.temperature,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": format_question(question)},
            ],
        }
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
            except (requests.Timeout, requests.ConnectionError) as exc:
                if attempt == self.config.max_retries:
                    logger.warning(f"AI答题请求超时或网络错误，已停止重试: {exc}")
                    return None
                self._sleep(self.config.retry_delay * attempt)
                continue

            if response.status_code in {401, 403}:
                logger.warning(f"AI答题鉴权失败，状态码={response.status_code}")
                return None
            if response.status_code != 200:
                if response.status_code not in self._RETRYABLE_STATUS or attempt == self.config.max_retries:
                    logger.warning(f"AI答题请求失败，状态码={response.status_code}")
                    return None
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
