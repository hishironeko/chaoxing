import threading
import time

import pytest
from loguru import logger

from accounts_store import AccountsStore
from api.task_context import get_cancel_event
from progress_store import ProgressStore
from task_manager import TaskAlreadyRunning, TaskManager


def _make_manager(tmp_path, global_config=None):
    accounts = AccountsStore(str(tmp_path / "accounts.json"))
    progress = ProgressStore(str(tmp_path / "progress.json"))
    return TaskManager(accounts, progress, config_provider=lambda: dict(global_config or {}))


def _wait_until(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


def test_start_missing_account(tmp_path):
    manager = _make_manager(tmp_path)

    with pytest.raises(KeyError):
        manager.start("nobody")


def test_duplicate_start_rejected(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")
    release = threading.Event()

    def blocking(username, common_config, effective):
        release.wait(5)

    monkeypatch.setattr(manager, "_run_task", blocking)

    manager.start("138")
    assert manager.is_running("138")

    with pytest.raises(TaskAlreadyRunning):
        manager.start("138")

    release.set()


def test_concurrent_start_is_atomic(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")
    release = threading.Event()
    monkeypatch.setattr(manager, "_run_task", lambda username, c, e: release.wait(10))

    import main as main_module

    original_init = main_module.init_chaoxing

    def slow_init(*args, **kwargs):
        time.sleep(0.3)  # 放大检查与创建之间的竞态窗口
        return original_init(*args, **kwargs)

    monkeypatch.setattr(main_module, "init_chaoxing", slow_init)

    results = []

    def try_start():
        try:
            manager.start("138")
            results.append("ok")
        except TaskAlreadyRunning:
            results.append("conflict")

    threads = [threading.Thread(target=try_start) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert results.count("ok") == 1
    assert results.count("conflict") == 1

    release.set()


def test_stop_cancels_running_task(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")
    observed = {}

    def blocking(username, common_config, effective):
        event = get_cancel_event()
        event.wait(5)
        observed["cancelled"] = event.is_set()
        manager._runtime[username]["status"]["status"] = "cancelled"

    monkeypatch.setattr(manager, "_run_task", blocking)

    manager.start("138")
    assert manager.stop("138") is True
    assert _wait_until(lambda: not manager.is_running("138"))
    assert observed["cancelled"] is True
    assert manager.get_status("138")["status"] == "cancelled"


def test_stop_idle_account_returns_false(tmp_path):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")

    assert manager.stop("138") is False


def test_status_reports_stopping_while_task_winds_down(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")
    wind_down = threading.Event()

    def blocking(username, common_config, effective):
        get_cancel_event().wait(5)
        wind_down.wait(5)  # 收到停止指令后仍在收尾

    monkeypatch.setattr(manager, "_run_task", blocking)

    manager.start("138")
    assert _wait_until(lambda: manager.is_running("138"))
    assert manager.get_status("138")["status"] == "running"

    assert manager.stop("138") is True
    assert manager.get_status("138")["status"] == "stopping"
    # 线程仍占用会话，运行守卫必须继续生效，否则重新登录会顶号
    assert manager.is_running("138") is True
    assert manager.stop("138") is True  # 重复停止不该报「当前没有运行中的任务」

    wind_down.set()


def test_dead_task_thread_is_reconciled_to_interrupted(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")

    # 线程异常退出且没走到收尾，原始状态卡在 running
    monkeypatch.setattr(manager, "_run_task", lambda username, common_config, effective: None)

    manager.start("138")
    assert _wait_until(lambda: not manager._runtime["138"]["thread"].is_alive())
    assert manager._runtime["138"]["status"]["status"] == "running"

    assert manager.get_status("138")["status"] == "interrupted"
    assert manager.is_running("138") is False
    # 快照必须同步纠正，否则客户查询页与服务重启后仍显示运行中
    assert manager.progress.get("138")["status"] == "interrupted"


def test_get_status_keeps_running_before_thread_assigned(tmp_path):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")

    # start() 持锁期间先写入 thread=None，落盘后才赋线程；轮询可能读到这个中间态
    manager._runtime["138"] = {
        "thread": None,
        "cancel_event": threading.Event(),
        "chaoxing": None,
        "status": {"status": "running", "stats": {}},
        "details": {"courses": [], "active_jobs": {}},
    }
    manager.progress.update(
        "138", {"status": "running", "percent": 0, "finished_at": None}, force=True
    )

    # thread=None 是「启动中」而非「已退出」，误对账会让 is_running 恒假、防顶号守卫失效
    assert manager.get_status("138")["status"] == "running"
    assert manager.progress.get("138")["status"] == "running"


def test_get_status_falls_back_to_progress_store(tmp_path):
    manager = _make_manager(tmp_path)
    manager.progress.update("138", {"status": "completed", "percent": 100, "updated_at": 1.0})

    snapshot = manager.get_status("138")

    assert snapshot["status"] == "completed"
    assert snapshot["percent"] == 100
    assert manager.get_status("nobody") is None


def test_logs_are_isolated_per_account(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")
    manager.accounts.add("139", "pw")

    def logging_task(username, common_config, effective):
        logger.info(f"来自账号 {username} 的日志")
        manager._runtime[username]["status"]["status"] = "completed"

    monkeypatch.setattr(manager, "_run_task", logging_task)

    manager.start("138")
    manager.start("139")
    assert _wait_until(lambda: not manager.is_running("138") and not manager.is_running("139"))
    logger.complete()

    lines_138 = manager.get_logs("138")
    lines_139 = manager.get_logs("139")

    assert any("来自账号 138" in line["text"] for line in lines_138)
    assert all("来自账号 139" not in line["text"] for line in lines_138)
    assert any("来自账号 139" in line["text"] for line in lines_139)


def test_start_all_starts_every_account(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")
    manager.accounts.add("139", "pw")
    manager.start_stagger_range = (0.0, 0.01)
    release = threading.Event()

    def blocking(username, common_config, effective):
        release.wait(5)

    monkeypatch.setattr(manager, "_run_task", blocking)

    manager.start_all()
    assert _wait_until(lambda: manager.is_running("138") and manager.is_running("139"))

    release.set()


def test_validate_account_does_not_persist_cookies(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    created = {}

    class FakeChaoxing:
        def __init__(self, account=None, tiku=None, persist_cookies=True, **kwargs):
            created["persist_cookies"] = persist_cookies
            created["username"] = account.username

        def login(self, login_with_cookies=False):
            return {"status": True, "msg": "登录成功"}

    monkeypatch.setattr("task_manager.Chaoxing", FakeChaoxing)
    monkeypatch.setattr("task_manager.Tiku", lambda: None)

    result = manager.validate_account("138", "pw")

    assert result["status"] is True
    assert created["persist_cookies"] is False
    assert created["username"] == "138"


def test_fetch_courses_returns_login_failure(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)

    class FakeChaoxing:
        def __init__(self, *args, **kwargs):
            pass

        def login(self, login_with_cookies=False):
            return {"status": False, "msg": "密码错误"}

    monkeypatch.setattr("task_manager.Chaoxing", FakeChaoxing)
    monkeypatch.setattr("task_manager.Tiku", lambda: None)

    result = manager.fetch_courses("138", "bad")

    assert result["status"] is False
    assert result["msg"] == "密码错误"


def test_start_writes_running_snapshot(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")
    release = threading.Event()

    def blocking(username, common_config, effective):
        release.wait(5)

    monkeypatch.setattr(manager, "_run_task", blocking)

    manager.start("138")

    snapshot = manager.progress.get("138")
    assert snapshot["status"] == "running"
    assert snapshot["percent"] == 0

    release.set()


def test_effective_config_merges_override(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path, global_config={"speed": 1.0, "jobs": 4})
    manager.accounts.add("138", "pw", override={"speed": 1.8, "jobs": 2})
    captured = {}

    def capturing(username, common_config, effective):
        captured["common"] = common_config
        captured["effective"] = effective

    monkeypatch.setattr(manager, "_run_task", capturing)

    manager.start("138")
    _wait_until(lambda: not manager.is_running("138"))

    assert captured["effective"]["speed"] == 1.8
    assert captured["effective"]["jobs"] == 2
    assert captured["common"]["speed"] == 1.8
    assert captured["common"]["username"] == "138"


def test_start_passes_independent_ai_config_to_chaoxing(tmp_path, monkeypatch):
    manager = _make_manager(
        tmp_path,
        global_config={
            "tiku_config": {"provider": "TikuYanxi", "tokens": "token"},
            "ai_config": {"enabled": True, "model": "fallback"},
        },
    )
    manager.accounts.add("138", "pw")
    captured = {}

    from types import SimpleNamespace

    import main as main_module

    def fake_init(common_config, tiku_config, **kwargs):
        captured.update(
            {
                "common_config": common_config,
                "tiku_config": tiku_config,
                **kwargs,
            }
        )
        return SimpleNamespace(session=None)

    monkeypatch.setattr(main_module, "init_chaoxing", fake_init)
    monkeypatch.setattr(manager, "_run_task", lambda username, common, effective: None)

    manager.start("138")
    assert _wait_until(lambda: not manager.is_running("138"))

    assert captured["tiku_config"]["provider"] == "TikuYanxi"
    assert captured["ai_config"] == {"enabled": True, "model": "fallback"}
    assert captured["persist_cookies"] is False


class _FakeNotification:
    def config_set(self, cfg):
        pass

    def get_notification_from_config(self):
        return self

    def init_notification(self):
        pass

    def send(self, msg):
        pass


def _stub_run_env(monkeypatch, fake_chaoxing, process_course):
    import api.notification
    import main as main_module

    monkeypatch.setattr(main_module, "init_chaoxing", lambda *a, **k: fake_chaoxing)
    monkeypatch.setattr(main_module, "filter_courses", lambda courses, selected: courses)
    monkeypatch.setattr(main_module, "process_course", process_course)
    monkeypatch.setattr(api.notification, "Notification", _FakeNotification)


def test_snapshot_contains_per_course_task_points(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")

    courses = [
        {"courseId": "c1", "clazzId": "z1", "cpi": "p1", "title": "课程一"},
        {"courseId": "c2", "clazzId": "z2", "cpi": "p2", "title": "课程二"},
    ]
    points = {
        "c1": [
            {"id": "pt1", "title": "第一章", "has_finished": True, "jobCount": 2},
            {"id": "pt2", "title": "第二章", "has_finished": False, "jobCount": 3},
        ],
        "c2": [
            {"id": "pt3", "title": "第一章", "has_finished": False, "jobCount": 1},
        ],
    }

    class FakeChaoxing:
        session = object()

        def login(self, login_with_cookies=False):
            return {"status": True, "msg": "ok"}

        def get_course_list(self):
            return courses

        def get_course_point(self, course_id, clazz_id, cpi):
            return {"points": points.get(course_id, [])}

    def process_course(chaoxing, course, common_config):
        if course["courseId"] == "c1":
            common_config["chapter_done_callback"](course, {"id": "pt2", "title": "第二章"})

    _stub_run_env(monkeypatch, FakeChaoxing(), process_course)

    manager.start("138")
    assert _wait_until(lambda: not manager.is_running("138"))

    snapshot = manager.progress.get("138")
    assert snapshot["status"] == "completed"
    assert snapshot["courses"] == [
        {"title": "课程一", "status": "completed", "completed_tasks": 5, "total_tasks": 5},
        {"title": "课程二", "status": "completed", "completed_tasks": 0, "total_tasks": 1},
    ]
    assert snapshot["stats"]["completed_tasks"] == 5
    assert snapshot["stats"]["total_tasks"] == 6


def test_snapshot_lists_queued_courses_before_processing(tmp_path, monkeypatch):
    manager = _make_manager(tmp_path)
    manager.accounts.add("138", "pw")

    courses = [
        {"courseId": "c1", "clazzId": "z1", "cpi": "p1", "title": "课程一"},
        {"courseId": "c2", "clazzId": "z2", "cpi": "p2", "title": "课程二"},
    ]
    release = threading.Event()

    class FakeChaoxing:
        session = object()

        def login(self, login_with_cookies=False):
            return {"status": True, "msg": "ok"}

        def get_course_list(self):
            return courses

        def get_course_point(self, course_id, clazz_id, cpi):
            return {"points": []}

    def blocking_course(chaoxing, course, common_config):
        release.wait(5)

    _stub_run_env(monkeypatch, FakeChaoxing(), blocking_course)

    manager.start("138")
    assert _wait_until(lambda: manager.is_running("138"))
    assert _wait_until(lambda: (manager.progress.get("138") or {}).get("courses"))

    snapshot = manager.progress.get("138")
    assert [c["title"] for c in snapshot["courses"]] == ["课程一", "课程二"]
    assert snapshot["courses"][1]["status"] == "pending"
    assert snapshot["courses"][1]["total_tasks"] == 0

    release.set()
