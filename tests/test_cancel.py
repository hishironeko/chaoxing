import threading
import time

import pytest

from api.base import Account, Chaoxing, StudyResult
from api.live_process import LiveProcessor
from api.task_context import TASK_CONTEXT, is_cancelled

import main
from main import ChapterResult, ChapterTask, JobProcessor


@pytest.fixture
def cancelled_context():
    event = threading.Event()
    event.set()
    token = TASK_CONTEXT.set({"cancel_event": event})
    yield event
    TASK_CONTEXT.reset(token)


def test_is_cancelled_without_context():
    assert is_cancelled() is False


def test_is_cancelled_follows_event():
    event = threading.Event()
    token = TASK_CONTEXT.set({"cancel_event": event})
    try:
        assert is_cancelled() is False
        event.set()
        assert is_cancelled() is True
    finally:
        TASK_CONTEXT.reset(token)


class _VideoInfoResp:
    def json(self):
        return {"status": "success", "dtoken": "d", "crc": "c", "key": "k", "duration": "60"}


def test_study_video_returns_cancelled_at_loop_head(cancelled_context, monkeypatch):
    cx = Chaoxing(account=Account("u", "p"))
    cx.session.get = lambda url, headers=None: _VideoInfoResp()
    monkeypatch.setattr(
        Chaoxing, "video_progress_log", lambda self, *args, **kwargs: (False, 200)
    )

    job = {"name": "测试视频", "playTime": "0", "objectid": "oid"}
    result = cx.study_video({}, job, {}, _speed=1.0)

    assert result is StudyResult.CANCELLED


def test_process_chapter_cancelled_at_entry(cancelled_context):
    class _StubChaoxing:
        class _Limiter:
            def limit_rate(self, *args, **kwargs):
                pass

        rate_limiter = _Limiter()

        def get_job_list(self, *args, **kwargs):
            raise AssertionError("已取消时不应再请求超星接口")

    point = {"title": "第一章", "has_finished": False}
    result = main.process_chapter(_StubChaoxing(), {"title": "课程"}, point, 1.0)

    assert result is ChapterResult.CANCELLED


def test_process_course_cancelled_at_entry(cancelled_context):
    class _StubChaoxing:
        def get_course_point(self, *args, **kwargs):
            raise AssertionError("已取消时不应再请求章节列表")

    course = {"title": "课程", "courseId": "1", "clazzId": "2", "cpi": "3"}
    main.process_course(_StubChaoxing(), course, {"speed": 1.0, "jobs": 1, "notopen_action": "retry"})


def test_process_job_video_cancel_skips_audio_retry(cancelled_context):
    calls = []

    class _StubChaoxing:
        def study_video(self, course, job, job_info, _speed, _type, progress_callback=None):
            calls.append(_type)
            return StudyResult.CANCELLED

    job = {"type": "video", "jobid": "j"}
    result = main.process_job(_StubChaoxing(), {"title": "课程"}, job, {}, 1.0)

    assert result is StudyResult.CANCELLED
    assert calls == ["Video"]  # 取消后不再尝试音频解码


def _make_processor():
    return JobProcessor(
        chaoxing=None,
        course={"title": "课程"},
        tasks=[],
        config={"speed": 1.0, "jobs": 1, "notopen_action": "retry"},
    )


def test_worker_exception_does_not_leak_task_accounting(monkeypatch):
    def _raising(*args, **kwargs):
        raise RuntimeError("HTTPSConnectionPool: Max retries exceeded")

    monkeypatch.setattr(main, "process_chapter", _raising)

    processor = _make_processor()
    processor.max_tries = 1  # 失败即销账，不进重试队列
    task = ChapterTask(index=0, point={"title": "第0章"})
    processor.task_queue.put(task)

    threading.Thread(target=processor.worker_thread, daemon=True).start()

    deadline = time.time() + 3
    while processor.task_queue.unfinished_tasks > 0 and time.time() < deadline:
        time.sleep(0.05)

    # worker 带着未销账的任务死掉，run() 的等待就永远结束不了
    assert processor.task_queue.unfinished_tasks == 0
    assert task.result is ChapterResult.ERROR
    assert task in processor.failed_tasks


def test_run_returns_on_cancel_despite_leaked_accounting(monkeypatch):
    event = threading.Event()
    processor = _make_processor()
    processor.task_queue.put(ChapterTask(index=0, point={"title": "第0章"}))
    processor.task_queue.get()  # 模拟 worker 取出任务后死掉、未销账
    monkeypatch.setattr(processor, "worker_thread", lambda: None)
    monkeypatch.setattr(processor, "retry_thread", lambda: None)

    done = threading.Event()

    def _run():
        token = TASK_CONTEXT.set({"cancel_event": event})
        try:
            processor.run()
        finally:
            TASK_CONTEXT.reset(token)
        done.set()

    event.set()  # 停止指令
    threading.Thread(target=_run, daemon=True).start()

    assert done.wait(3), "run() 未在取消后返回：join 在账目泄漏时永久阻塞"


def test_worker_drains_queue_on_cancel(cancelled_context, monkeypatch):
    def _exploding_process_chapter(*args, **kwargs):
        raise AssertionError("已取消时不应再处理章节")

    monkeypatch.setattr(main, "process_chapter", _exploding_process_chapter)

    processor = _make_processor()
    tasks = [ChapterTask(index=i, point={"title": f"第{i}章"}) for i in range(3)]
    for task in tasks:
        processor.task_queue.put(task)

    processor.worker_thread()

    assert processor.task_queue.unfinished_tasks == 0
    assert all(task.result is ChapterResult.CANCELLED for task in tasks)


def test_retry_thread_drains_and_accounts_task_done(cancelled_context):
    processor = _make_processor()
    task = ChapterTask(index=0, point={"title": "第0章"})
    processor.task_queue.put(task)  # unfinished=1
    processor.task_queue.get()      # 模拟 worker 取出后未销账
    processor.retry_queue.put(task)

    processor.retry_thread()

    assert processor.task_queue.unfinished_tasks == 0
    assert processor.retry_queue.empty()
    assert task.result is ChapterResult.CANCELLED


def test_run_live_exits_promptly_on_cancel(cancelled_context):
    class _StubLive:
        name = "测试直播"

        def __init__(self):
            self.finish_calls = 0

        def get_status(self):
            return {"temp": {"data": {"duration": 3600}}}

        def do_finish(self):
            self.finish_calls += 1
            return True

    live = _StubLive()
    start = time.time()
    result = LiveProcessor.run_live(live, speed=1.0)
    elapsed = time.time() - start

    assert result is False
    assert elapsed < 3
    assert live.finish_calls == 0
