"""工作线程的异常韧性：任何单任务异常都不应杀死线程或卡住 run()。"""

import threading
import time

import main as main_module
from main import ChapterResult, ChapterTask, JobProcessor


def _processor(tasks=None):
    return JobProcessor(
        chaoxing=None,
        course={},
        tasks=tasks or [],
        config={"speed": 1.0, "jobs": 1, "notopen_action": "retry"},
    )


def _wait_until(predicate, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_worker_survives_systemexit_from_chapter(monkeypatch):
    """SystemExit 是 BaseException，不能穿透 worker 把线程带走。"""
    calls = {"n": 0}

    def fake_process_chapter(*args, **kwargs):
        calls["n"] += 1
        raise SystemExit(1)

    monkeypatch.setattr(main_module, "process_chapter", fake_process_chapter)

    processor = _processor()
    task = ChapterTask(index=0, point={"title": "测试章节"})
    processor.task_queue.put(task)

    worker = threading.Thread(target=processor.worker_thread, daemon=True)
    worker.start()

    assert _wait_until(lambda: calls["n"] >= 1), "章节处理没有被调用"
    time.sleep(0.2)

    assert worker.is_alive(), "SystemExit 不应杀死工作线程"
    assert task.result is ChapterResult.ERROR, "被中断的章节应记为失败而不是悬空"
    assert processor.retry_queue.qsize() == 1, "失败章节应进入重试队列"


def test_worker_survives_unexpected_base_exception(monkeypatch):
    """其他 BaseException 同样不能杀死线程。"""

    class Weird(BaseException):
        pass

    def fake_process_chapter(*args, **kwargs):
        raise Weird("boom")

    monkeypatch.setattr(main_module, "process_chapter", fake_process_chapter)

    processor = _processor()
    task = ChapterTask(index=0, point={"title": "测试章节"})
    processor.task_queue.put(task)

    worker = threading.Thread(target=processor.worker_thread, daemon=True)
    worker.start()

    assert _wait_until(lambda: task.result is ChapterResult.ERROR)
    time.sleep(0.2)
    assert worker.is_alive(), "未知 BaseException 不应杀死工作线程"


def test_run_returns_when_all_workers_die(monkeypatch):
    """兜底：即使工作线程全部意外退出，run() 也不能永久阻塞。"""
    monkeypatch.setattr(main_module, "process_chapter", lambda *a, **k: ChapterResult.SUCCESS)

    processor = _processor()
    # 只放一个任务，但把 worker_num 设为 0，模拟没有任何工作线程消费队列
    processor.worker_num = 0
    processor.tasks = [ChapterTask(index=0, point={"title": "测试章节"})]
    processor.task_queue.put(processor.tasks[0])

    started = time.time()
    processor.run()
    elapsed = time.time() - started

    assert elapsed < 5, f"run() 在无工作线程时阻塞了 {elapsed:.1f}s"
