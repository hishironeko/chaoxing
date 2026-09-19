import threading
import time
from collections import deque

import pytest

import app as app_module
from accounts_store import AccountsStore
from progress_store import ProgressStore
from task_manager import TaskManager


@pytest.fixture
def manager(tmp_path):
    accounts = AccountsStore(str(tmp_path / "accounts.json"))
    progress = ProgressStore(str(tmp_path / "progress.json"))
    return TaskManager(accounts, progress, config_provider=lambda: {})


@pytest.fixture
def client(manager, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "manager", manager)
    monkeypatch.setattr(app_module, "CONFIG_FILE", str(tmp_path / "web_config.json"))
    monkeypatch.setattr(app_module, "_query_hits", {})
    monkeypatch.setattr(app_module, "DELETE_STOP_TIMEOUT", 0.3)
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_add_account_validates_login_first(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": False, "msg": "密码错误"})

    resp = client.post("/api/accounts", json={"username": "138", "password": "bad"})

    assert resp.status_code == 401
    assert resp.get_json()["msg"] == "密码错误"
    assert manager.accounts.get("138") is None


def test_add_account_success_without_password_echo(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True, "msg": "登录成功"})

    resp = client.post("/api/accounts", json={"username": "138", "password": "pw", "note": "客户A"})

    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["username"] == "138"
    assert data["note"] == "客户A"
    assert "password" not in data


def test_add_duplicate_account_conflict(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})

    resp = client.post("/api/accounts", json={"username": "138", "password": "pw"})

    assert resp.status_code == 409


def test_list_accounts_hides_password(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})

    resp = client.get("/api/accounts")

    assert resp.status_code == 200
    entries = resp.get_json()["data"]
    assert len(entries) == 1
    assert "password" not in entries[0]
    assert entries[0]["status"]["status"] == "idle"


def test_duplicate_start_conflict(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})
    release = threading.Event()
    monkeypatch.setattr(manager, "_run_task", lambda username, c, e: release.wait(5))

    assert client.post("/api/accounts/138/start").status_code == 200
    assert client.post("/api/accounts/138/start").status_code == 409

    release.set()


def test_start_unknown_account_404(client):
    assert client.post("/api/accounts/nobody/start").status_code == 404
    assert client.get("/api/accounts/nobody/status").status_code == 404


def test_stop_and_status_flow(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})
    observed = {}

    def blocking(username, common_config, effective):
        from api.task_context import get_cancel_event
        get_cancel_event().wait(5)
        observed["cancelled"] = True
        manager._runtime[username]["status"]["status"] = "cancelled"

    monkeypatch.setattr(manager, "_run_task", blocking)

    client.post("/api/accounts/138/start")
    assert client.post("/api/accounts/138/stop").status_code == 200

    deadline = time.time() + 5
    while manager.is_running("138") and time.time() < deadline:
        time.sleep(0.05)

    assert observed.get("cancelled") is True
    assert client.get("/api/accounts/138/status").get_json()["data"]["status"] == "cancelled"


def test_delete_running_account_conflict(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})
    release = threading.Event()
    # 无视取消事件的“卡死”任务：停止后仍运行 → 删除必须 409
    monkeypatch.setattr(manager, "_run_task", lambda username, c, e: release.wait(30))

    client.post("/api/accounts/138/start")
    assert client.delete("/api/accounts/138").status_code == 409
    assert manager.accounts.get("138") is not None

    release.set()


def test_delete_idle_account_keeps_snapshot(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})
    manager.progress.update("138", {"status": "completed", "percent": 100})

    assert client.delete("/api/accounts/138").status_code == 200
    assert manager.accounts.get("138") is None
    assert manager.progress.get("138")["status"] == "completed"  # 快照保留


def test_update_password_rejected_while_running(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})
    release = threading.Event()
    monkeypatch.setattr(manager, "_run_task", lambda username, c, e: release.wait(5))

    client.post("/api/accounts/138/start")
    resp = client.put("/api/accounts/138", json={"password": "new"})
    assert resp.status_code == 409

    # 备注仍可改
    assert client.put("/api/accounts/138", json={"note": "新备注"}).status_code == 200

    release.set()


def test_fetch_courses_rejected_while_running(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})
    release = threading.Event()
    monkeypatch.setattr(manager, "_run_task", lambda username, c, e: release.wait(5))

    client.post("/api/accounts/138/start")
    assert client.get("/api/accounts/138/courses").status_code == 409

    release.set()


def test_fetch_courses_still_rejected_while_stopping(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})
    wind_down = threading.Event()

    def blocking(username, common_config, effective):
        from api.task_context import get_cancel_event
        get_cancel_event().wait(5)
        wind_down.wait(5)

    monkeypatch.setattr(manager, "_run_task", blocking)

    client.post("/api/accounts/138/start")
    deadline = time.time() + 5
    while not manager.is_running("138") and time.time() < deadline:
        time.sleep(0.05)

    client.post("/api/accounts/138/stop")
    # 已点停止但线程仍占用会话：状态显示停止中，重新登录拉课程仍须拒绝
    assert client.get("/api/accounts/138/status").get_json()["data"]["status"] == "stopping"
    assert client.get("/api/accounts/138/courses").status_code == 409

    wind_down.set()


def test_courses_allowed_after_thread_died_without_finalizing(client, manager, monkeypatch):
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})
    monkeypatch.setattr(manager, "_run_task", lambda username, c, e: None)
    monkeypatch.setattr(
        manager, "fetch_courses",
        lambda u, p: {"status": True, "data": [{"courseId": "c1", "title": "课程一"}]},
    )

    client.post("/api/accounts/138/start")
    deadline = time.time() + 5
    while manager._runtime["138"]["thread"].is_alive() and time.time() < deadline:
        time.sleep(0.05)

    # 前端按状态决定是否禁用「刷新课程」，对账后必须不再是 running
    assert client.get("/api/accounts/138/status").get_json()["data"]["status"] == "interrupted"
    response = client.get("/api/accounts/138/courses")
    assert response.status_code == 200
    assert response.get_json()["data"] == [{"courseId": "c1", "title": "课程一"}]


def test_logs_cursor(client, manager, monkeypatch):
    from loguru import logger
    monkeypatch.setattr(manager, "validate_account", lambda u, p: {"status": True})
    client.post("/api/accounts", json={"username": "138", "password": "pw"})

    def logging_task(username, common_config, effective):
        logger.info("第一行日志")
        logger.info("第二行日志")
        manager._runtime[username]["status"]["status"] = "completed"

    monkeypatch.setattr(manager, "_run_task", logging_task)
    client.post("/api/accounts/138/start")

    deadline = time.time() + 5
    while manager.is_running("138") and time.time() < deadline:
        time.sleep(0.05)
    logger.complete()

    resp = client.get("/api/accounts/138/logs")
    payload = resp.get_json()["data"]
    texts = [line["text"] for line in payload["lines"]]
    assert any("第一行日志" in t for t in texts)
    assert payload["cursor"] >= payload["lines"][-1]["seq"]

    # 游标之后没有新日志
    resp2 = client.get(f"/api/accounts/138/logs?after={payload['cursor']}")
    assert resp2.get_json()["data"]["lines"] == []


def test_query_progress_hit_and_miss_same_shape(client, manager):
    courses = [
        {"title": "课程一", "status": "completed", "completed_tasks": 5, "total_tasks": 5},
        {"title": "课程二", "status": "pending", "completed_tasks": 0, "total_tasks": 0},
    ]
    manager.progress.update("13800001111", {
        "status": "completed",
        "percent": 100,
        "updated_at": 1.0,
        "stats": {"completed_tasks": 5, "total_tasks": 5},
        "courses": courses,
    })

    hit = client.get("/api/query/progress?phone=13800001111").get_json()["data"]
    miss = client.get("/api/query/progress?phone=19999999999").get_json()["data"]

    expected_keys = {"status", "percent", "updated_at", "completed", "total", "courses"}
    assert set(hit.keys()) == set(miss.keys()) == expected_keys
    assert hit["status"] == "completed"
    assert hit["percent"] == 100
    assert hit["completed"] == 5
    assert hit["total"] == 5
    assert hit["courses"] == courses
    assert miss["status"] == "unknown"
    assert miss["completed"] == 0
    assert miss["total"] == 0
    assert miss["courses"] == []


def test_query_progress_legacy_snapshot_without_courses(client, manager):
    manager.progress.update("13800001111", {
        "status": "running",
        "percent": 40.0,
        "updated_at": 1.0,
        "stats": {"completed_tasks": 2, "total_tasks": 5},
    })

    data = client.get("/api/query/progress?phone=13800001111").get_json()["data"]

    assert data["completed"] == 2
    assert data["total"] == 5
    assert data["courses"] == []


def test_query_progress_rate_limited(client):
    for _ in range(10):
        assert client.get("/api/query/progress?phone=138").status_code == 200

    assert client.get("/api/query/progress?phone=138").status_code == 429


def test_config_route_still_works(client, tmp_path, monkeypatch):
    resp = client.get("/api/config")
    assert resp.status_code == 200

    resp = client.post("/api/config", json={"speed": 1.5})
    assert resp.status_code == 200
    assert client.get("/api/config").get_json()["data"]["speed"] == 1.5


def test_port_defaults_to_5000(monkeypatch):
    monkeypatch.delenv("CHAOXING_PORT", raising=False)
    monkeypatch.delenv("PORT", raising=False)

    assert app_module.resolve_port() == 5000


def test_port_reads_chaoxing_port(monkeypatch):
    monkeypatch.setenv("CHAOXING_PORT", "8080")
    monkeypatch.delenv("PORT", raising=False)

    assert app_module.resolve_port() == 8080


def test_port_falls_back_to_port_env(monkeypatch):
    monkeypatch.delenv("CHAOXING_PORT", raising=False)
    monkeypatch.setenv("PORT", "9000")

    assert app_module.resolve_port() == 9000


def test_chaoxing_port_wins_over_port_env(monkeypatch):
    monkeypatch.setenv("CHAOXING_PORT", "8080")
    monkeypatch.setenv("PORT", "9000")

    assert app_module.resolve_port() == 8080


def test_blank_port_env_is_treated_as_unset(monkeypatch):
    # .env 里写了 CHAOXING_PORT= 却没给值时不该报错，按未设置处理
    monkeypatch.setenv("CHAOXING_PORT", "  ")
    monkeypatch.delenv("PORT", raising=False)

    assert app_module.resolve_port() == 5000


@pytest.mark.parametrize("bad", ["abc", "0", "-1", "70000", "80.5"])
def test_invalid_port_raises(monkeypatch, bad):
    monkeypatch.setenv("CHAOXING_PORT", bad)
    monkeypatch.delenv("PORT", raising=False)

    with pytest.raises(ValueError):
        app_module.resolve_port()
