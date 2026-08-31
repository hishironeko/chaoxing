# -*- coding: utf-8 -*-
"""任务上下文传播。

contextvars 不会自动传入新线程，线程池工作线程又会被复用，
因此上下文必须在创建/提交线程时捕获快照，进入线程后再固化。
"""
import contextvars
import threading
from typing import Any, Callable, Optional

from api.logger import logger

TASK_CONTEXT: contextvars.ContextVar[Optional[dict]] = contextvars.ContextVar(
    "task_context", default=None
)


def current_context() -> dict:
    return dict(TASK_CONTEXT.get() or {})


def get_cancel_event() -> Optional[threading.Event]:
    return (TASK_CONTEXT.get() or {}).get("cancel_event")


def is_cancelled() -> bool:
    event = get_cancel_event()
    return event is not None and event.is_set()


def _run_with_context(ctx: dict, fn: Callable, args: tuple, kwargs: dict) -> Any:
    token = TASK_CONTEXT.set(ctx)
    try:
        with logger.contextualize(task_id=ctx.get("task_id")):
            return fn(*args, **kwargs)
    finally:
        TASK_CONTEXT.reset(token)


def start_thread_with_context(
    target: Callable,
    args: tuple = (),
    kwargs: Optional[dict] = None,
    *,
    context: Optional[dict] = None,
    name: Optional[str] = None,
    daemon: bool = False,
) -> threading.Thread:
    """启动线程并把任务上下文固化进去。

    context 为 None 时捕获当前线程的上下文快照。
    """
    ctx = dict(context) if context is not None else current_context()
    thread = threading.Thread(
        target=_run_with_context,
        args=(ctx, target, tuple(args), dict(kwargs or {})),
        name=name,
        daemon=daemon,
    )
    thread.start()
    return thread


def submit_with_context(executor, fn: Callable, *args, context: Optional[dict] = None, **kwargs):
    """向线程池提交任务并在执行时固化任务上下文。

    上下文在提交时捕获：线程池工作线程被复用时不会串任务。
    """
    ctx = dict(context) if context is not None else current_context()
    return executor.submit(_run_with_context, ctx, fn, args, kwargs)
