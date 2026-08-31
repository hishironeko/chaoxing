import json

from progress_store import ProgressStore


def _read_disk(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_first_update_persists(tmp_path):
    path = str(tmp_path / "progress.json")
    store = ProgressStore(path)

    store.update("138", {"status": "running", "percent": 0, "stats": {"total_chapters": 10}})

    assert _read_disk(path)["138"]["percent"] == 0
    assert store.get("138")["status"] == "running"


def test_running_updates_are_throttled_on_disk(tmp_path):
    path = str(tmp_path / "progress.json")
    store = ProgressStore(path)

    store.update("138", {"status": "running", "percent": 1})    # 首次：落盘
    store.update("138", {"status": "running", "percent": 50})   # 5s 内：只进内存

    assert _read_disk(path)["138"]["percent"] == 1
    assert store.get("138")["percent"] == 50


def test_force_bypasses_throttle(tmp_path):
    path = str(tmp_path / "progress.json")
    store = ProgressStore(path)

    store.update("138", {"status": "running", "percent": 1})
    store.update("138", {"status": "running", "percent": 60}, force=True)

    assert _read_disk(path)["138"]["percent"] == 60


def test_terminal_status_always_written(tmp_path):
    path = str(tmp_path / "progress.json")
    store = ProgressStore(path)

    store.update("138", {"status": "running", "percent": 1})
    store.update("138", {"status": "completed", "percent": 100, "finished_at": 123.0})

    disk = _read_disk(path)["138"]
    assert disk["status"] == "completed"
    assert disk["percent"] == 100


def test_running_snapshot_becomes_interrupted_on_load(tmp_path):
    path = str(tmp_path / "progress.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"138": {"status": "running", "percent": 40, "updated_at": 1.0}}, f)

    store = ProgressStore(path)

    assert store.get("138")["status"] == "interrupted"
    assert _read_disk(path)["138"]["status"] == "interrupted"


def test_unknown_account_returns_none(tmp_path):
    store = ProgressStore(str(tmp_path / "progress.json"))

    assert store.get("nobody") is None
    assert store.all() == {}
