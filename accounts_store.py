# -*- coding: utf-8 -*-
"""账号存储：服务器端明文 JSON，加锁 + 原子写入。"""
import json
import os
import threading
import time


class AccountsStore:
    _UPDATABLE = ("password", "note", "override", "selected_courses")

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self._accounts = self._load()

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
            json.dump(self._accounts, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.path)

    def add(self, username: str, password: str, note: str = "", override: dict | None = None, selected_courses: list | None = None) -> dict:
        with self._lock:
            if username in self._accounts:
                raise ValueError(f"账号已存在: {username}")
            record = {
                "username": username,
                "password": password,
                "note": note,
                "override": override,
                "selected_courses": selected_courses or [],
                "created_at": time.time(),
            }
            self._accounts[username] = record
            self._save()
            return dict(record)

    def update(self, username: str, **fields) -> dict:
        with self._lock:
            record = self._accounts.get(username)
            if record is None:
                raise KeyError(username)
            for key, value in fields.items():
                if key in self._UPDATABLE:
                    record[key] = value
            self._save()
            return dict(record)

    def remove(self, username: str) -> None:
        with self._lock:
            if username not in self._accounts:
                raise KeyError(username)
            del self._accounts[username]
            self._save()

    def get(self, username: str) -> dict | None:
        with self._lock:
            record = self._accounts.get(username)
            return dict(record) if record is not None else None

    def list(self) -> list[dict]:
        with self._lock:
            return [dict(record) for record in self._accounts.values()]
