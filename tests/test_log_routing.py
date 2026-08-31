from loguru import logger

from api.task_context import start_thread_with_context
from api.task_logs import close_task_log, open_task_log, read_task_log


def _flush():
    logger.complete()


def test_logs_routed_to_owning_task_only():
    open_task_log("t1")
    open_task_log("t2")
    try:
        start_thread_with_context(lambda: logger.info("甲账号的日志"), context={"task_id": "t1"}).join()
        start_thread_with_context(lambda: logger.info("乙账号的日志"), context={"task_id": "t2"}).join()
        _flush()

        t1_lines = read_task_log("t1")
        t2_lines = read_task_log("t2")
    finally:
        close_task_log("t1")
        close_task_log("t2")

    assert any("甲账号" in item["text"] for item in t1_lines)
    assert all("乙账号" not in item["text"] for item in t1_lines)
    assert any("乙账号" in item["text"] for item in t2_lines)
    assert all("甲账号" not in item["text"] for item in t2_lines)


def test_read_with_cursor_returns_only_new_lines():
    open_task_log("tc")
    try:
        with logger.contextualize(task_id="tc"):
            logger.info("第一条")
            logger.info("第二条")
        _flush()

        first_batch = read_task_log("tc")
        assert len(first_batch) == 2
        cursor = first_batch[-1]["seq"]

        with logger.contextualize(task_id="tc"):
            logger.info("第三条")
        _flush()

        second_batch = read_task_log("tc", after=cursor)
    finally:
        close_task_log("tc")

    assert len(second_batch) == 1
    assert "第三条" in second_batch[0]["text"]
    assert second_batch[0]["seq"] > cursor


def test_close_task_log_stops_capture():
    open_task_log("tz")
    close_task_log("tz")

    with logger.contextualize(task_id="tz"):
        logger.info("不应被捕获")
    _flush()

    assert read_task_log("tz") == []
