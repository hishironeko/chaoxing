"""Shared answer parsing and option matching for question sources."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence


_OPTION_PREFIX = re.compile(r"^\s*([A-Za-z])(?:\s*[.、)）:]\s*|\s+)(.*?)\s*$")
_ANSWER_PREFIX = re.compile(r"^\s*(?:答案\s*(?:是|为)?\s*[:：]?\s*)", re.IGNORECASE)
_MULTI_SEPARATOR = re.compile(r"[,，\n\r\t;；、|/]+")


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
    return AnswerMatch(submit_value=option.label, cache_value=option.text)
