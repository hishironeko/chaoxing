# -*- coding: utf-8 -*-
"""每账号最近一次进度快照的持久化。

运行中的更新做写盘节流（≥5s 一次），终态与 force 必写，
重启加载时把残留的 running 标记为 interrupted。
"""
import json
import os
import threading
import time

TERMINAL_STATUSES = {"completed", "error", "cancelled", "interrupted"}
_RUNNING_FLUSH_INTERVAL = 5.0


class ProgressStore:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self._snapshots = self._load()
        self._last_flush: dict[str, float] = {}
        self._recover_interrupted()

    def _load(self) -> dict:
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save(self):
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        tmp_path = self.path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self._snapshots, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.path)

    def _recover_interrupted(self):
        with self._lock:
            changed = False
            for snapshot in self._snapshots.values():
                if snapshot.get("status") == "running":
                    snapshot["status"] = "interrupted"
                    snapshot["updated_at"] = time.time()
                    changed = True
            if changed:
                self._save()

    def update(self, username: str, snapshot: dict, force: bool = False) -> None:
        now = time.time()
        with self._lock:
            entry = dict(snapshot)
            entry.setdefault("updated_at", now)
            self._snapshots[username] = entry

            is_terminal = entry.get("status") in TERMINAL_STATUSES
            last = self._last_flush.get(username, 0.0)
            if force or is_terminal or now - last >= _RUNNING_FLUSH_INTERVAL:
                self._save()
                self._last_flush[username] = now

    def get(self, username: str) -> dict | None:
        with self._lock:
            snapshot = self._snapshots.get(username)
            return dict(snapshot) if snapshot is not None else None

    def all(self) -> dict:
        with self._lock:
            return {username: dict(snapshot) for username, snapshot in self._snapshots.items()}
