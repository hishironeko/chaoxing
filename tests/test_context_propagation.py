from concurrent.futures import ThreadPoolExecutor
import threading

from api.task_context import TASK_CONTEXT, start_thread_with_context, submit_with_context


def test_thread_receives_context_snapshot():
    seen = {}
    session = object()
    ctx = {"task_id": "t1", "session": session}

    def worker():
        seen.update(TASK_CONTEXT.get())

    start_thread_with_context(worker, context=ctx).join()

    assert seen["task_id"] == "t1"
    assert seen["session"] is session


def test_thread_context_is_snapshot_not_live_reference():
    seen = {}
    ctx = {"task_id": "t1"}
    barrier = threading.Event()

    def worker():
        barrier.wait(2)
        seen.update(TASK_CONTEXT.get())

    thread = start_thread_with_context(worker, context=ctx)
    ctx["task_id"] = "mutated"  # 启动后修改原 dict 不应影响子线程
    barrier.set()
    thread.join()

    assert seen["task_id"] == "t1"


def test_pool_worker_reuse_does_not_leak_context():
    """线程池工作线程会被复用：上下文必须在 submit 时捕获，不能残留上一个任务的"""
    results = {}
    executor = ThreadPoolExecutor(max_workers=1)

    def probe(name):
        results[name] = (TASK_CONTEXT.get() or {}).get("task_id")

    try:
        submit_with_context(executor, probe, "a", context={"task_id": "ta"}).result()
        submit_with_context(executor, probe, "b", context={"task_id": "tb"}).result()
        submit_with_context(executor, probe, "c", context={}).result()
    finally:
        executor.shutdown()

    assert results == {"a": "ta", "b": "tb", "c": None}


def test_helpers_work_without_context():
    seen = {}

    def worker():
        seen["ctx"] = TASK_CONTEXT.get()

    start_thread_with_context(worker).join()
    assert seen["ctx"] == {}
