# -*- coding: utf-8 -*-
"""两层配置的纯函数合并：全局默认 + 账号级整组覆盖。"""

_SCALAR_KEYS = ("speed", "jobs", "notopen_action")
_DICT_KEYS = ("tiku_config", "ai_config", "notification_config", "ocr_config")

_DEFAULTS = {
    "speed": 1.0,
    "jobs": 4,
    "notopen_action": "retry",
    "tiku_config": {},
    "ai_config": {},
    "notification_config": {},
    "ocr_config": {},
}


def merge_effective_config(global_config: dict | None, override: dict | None) -> dict:
    """生成账号的生效配置。

    覆盖按顶层分组整组替换（不做键级合并）；override 中值为 None 的键视为未设置。
    speed 夹在 1.0~2.0。
    """
    result = {}
    for key, default in _DEFAULTS.items():
        value = (global_config or {}).get(key)
        result[key] = default if value is None else value

    for key in _SCALAR_KEYS + _DICT_KEYS:
        value = (override or {}).get(key)
        if value is not None:
            result[key] = value

    try:
        result["speed"] = min(2.0, max(1.0, float(result["speed"])))
    except (TypeError, ValueError):
        result["speed"] = 1.0

    return result
