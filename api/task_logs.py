# -*- coding: utf-8 -*-
"""按任务隔离的日志缓冲。

每个任务（账号）注册一个带 filter 的 loguru sink，日志写入有界缓冲，
读取端用自增序号做游标实现增量拉取。配合 api.task_context 的
logger.contextualize(task_id) 使用。
"""
import collections
import threading
from typing import Optional

from loguru import logger

_MAX_LINES = 2000
_LOG_FORMAT = "{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}"

_lock = threading.Lock()
_buffers: dict[str, dict] = {}


def open_task_log(task_id: str) -> None:
    def sink(message):
        with _lock:
            entry = _buffers.get(task_id)
            if entry is None:
                return
            entry["total"] += 1
            entry["lines"].append((entry["total"], str(message).rstrip("\n")))

    sink_id = logger.add(
        sink,
        filter=lambda record: record["extra"].get("task_id") == task_id,
        format=_LOG_FORMAT,
        level="DEBUG",
        enqueue=True,
    )
    with _lock:
        old = _buffers.get(task_id)
        if old is not None:
            try:
                logger.remove(old["sink_id"])
            except ValueError:
                pass
        _buffers[task_id] = {
            "sink_id": sink_id,
            "lines": collections.deque(maxlen=_MAX_LINES),
            "total": 0,
        }


def close_task_log(task_id: str) -> None:
    with _lock:
        entry = _buffers.pop(task_id, None)
    if entry is not None:
        try:
            logger.remove(entry["sink_id"])
        except ValueError:
            pass


def read_task_log(task_id: str, after: int = 0) -> list[dict]:
    """返回序号大于 after 的日志，按序号升序。"""
    with _lock:
        entry = _buffers.get(task_id)
        if entry is None:
            return []
        return [
            {"seq": seq, "text": text}
            for seq, text in entry["lines"]
            if seq > after
        ]


def latest_seq(task_id: str) -> int:
    with _lock:
        entry = _buffers.get(task_id)
        return entry["total"] if entry else 0
