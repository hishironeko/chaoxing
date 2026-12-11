"""数据库优先缓存，JSON 镜像保留待同步更新。"""

from pathlib import Path
from typing import Final, final

import psycopg
from pydantic import ValidationError

from api.cache_json import CacheEntry, CacheValue, JsonCache
from api.cache_postgres import (
    CacheDatabaseConfig,
    CacheDatabaseUnavailable,
    CacheRow,
    postgres_cache,
)
from api.logger import logger


@final
class CacheDAO:
    DEFAULT_CACHE_FILE: Final = "cache.json"

    def __init__(
        self, file: str = DEFAULT_CACHE_FILE, *, config_file: Path | None = None
    ) -> None:
        self._json = JsonCache(file)
        self._config = CacheDatabaseConfig.load(config_file)
        self._database = postgres_cache(self._config) if self._config.enabled else None

    def get_cache(self, question: str) -> str | None:
        entry = self.get_cache_entry(question)
        return entry["answer"] if entry else None

    def get_cache_entry(self, question: str) -> CacheEntry | None:
        with self._json.lock:
            records = self._json.read()
            value = records.get(question)
            if self._database:
                try:
                    with self._database.connection() as connection:
                        self._sync(connection, records)
                        value = self._database.get(connection, question)
                    self._database.imported_sources.add(self._json.path)
                    records = self._acknowledge(records)
                    if value and records.get(question) != value:
                        records[question] = value
                        self._json.write(records)
                except CacheDatabaseUnavailable:
                    return value.entry() if value else None
            return value.entry() if value else None

    def add_cache(self, question: str, answer: str, verified: bool = False) -> None:
        with self._json.lock:
            records = self._json.read()
            records[question] = CacheValue(
                answer=answer, verified=verified, pending=self._database is not None
            )
            # 先持久化待同步记录；进程异常退出或数据库断线不会丢失更新。
            self._json.write(records)
            if self._database:
                try:
                    with self._database.connection() as connection:
                        self._sync(connection, records)
                    self._database.imported_sources.add(self._json.path)
                    _ = self._acknowledge(records)
                except CacheDatabaseUnavailable:
                    return

    def migrate_json(self) -> int:
        """事务导入 JSON，已有数据库答案保留；返回源文件的缓存数量。"""
        if not self._database:
            raise CacheDatabaseUnavailable("未启用缓存数据库配置")
        with self._json.lock:
            records = self._json.read(recover=False)
            with self._database.connection() as connection:
                self._database.save(connection, records)
            self._database.imported_sources.add(self._json.path)
            _ = self._acknowledge(records)
            return len(records)

    def _sync(
        self, connection: psycopg.Connection[CacheRow], records: dict[str, CacheValue]
    ) -> None:
        if self._database:
            values = (
                records
                if self._json.path not in self._database.imported_sources
                else {
                    question: value
                    for question, value in records.items()
                    if value.pending
                }
            )
            self._database.save(connection, values)

    def _acknowledge(self, records: dict[str, CacheValue]) -> dict[str, CacheValue]:
        if any(value.pending for value in records.values()):
            records = {
                question: value.model_copy(update={"pending": False})
                for question, value in records.items()
            }
            self._json.write(records)
        return records


if __name__ == "__main__":
    try:
        logger.info("JSON 缓存迁移完成，共处理 {} 条缓存", CacheDAO().migrate_json())
    except (CacheDatabaseUnavailable, ValidationError, OSError):
        logger.error("缓存迁移失败，请检查本地数据库配置和 PostgreSQL 服务")
        raise SystemExit(1) from None
