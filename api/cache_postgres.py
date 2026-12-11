"""同步 PostgreSQL 缓存连接，供现有 Flask 与线程池调用。"""

import configparser
import hashlib
import os
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import ClassVar, NamedTuple, final, override

import psycopg
from psycopg import sql
from psycopg.rows import class_row
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from api.cache_json import CacheValue
from api.logger import logger


class CacheDatabaseConfig(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = False
    host: str = "localhost"
    port: int = Field(default=5432, ge=1, le=65535)
    dbname: str = "mydb"
    user: str = "shironeko"
    password: SecretStr = SecretStr("")
    schema_name: str = Field(default="public", alias="schema")
    connect_timeout: int = Field(default=2, ge=1, le=60)

    @override
    def __hash__(self) -> int:
        return hash(
            (
                self.enabled,
                self.host,
                self.port,
                self.dbname,
                self.user,
                self.password,
                self.schema_name,
                self.connect_timeout,
            )
        )

    @classmethod
    def load(cls, file: Path | None = None) -> "CacheDatabaseConfig":
        path = file or Path(
            os.environ.get("CACHE_DATABASE_CONFIG", "data/cache_database.ini")
        )
        parser = configparser.ConfigParser(interpolation=None)
        try:
            _ = parser.read(path, encoding="utf-8")
            if not parser.has_section("cache_database"):
                return cls()
            return cls.model_validate(dict(parser["cache_database"]))
        except (configparser.Error, ValidationError, OSError, UnicodeError):
            _warn_invalid_config(path)
            return cls()


@lru_cache(maxsize=16)
def _warn_invalid_config(path: Path) -> None:
    logger.warning("缓存数据库配置无效，使用 JSON 镜像；请检查配置文件 {}", path)


class CacheDatabaseUnavailable(RuntimeError):
    """缓存数据库暂时不可用，调用方可使用 JSON 镜像。"""


class CacheRow(NamedTuple):
    answer: str
    verified: bool


@final
class PostgresCache:
    """连接状态和短暂退避在进程内共享，避免每题重复报错。"""

    def __init__(self, config: CacheDatabaseConfig) -> None:
        self.config = config
        self.table = sql.Identifier(config.schema_name, "answer_cache")
        self.imported_sources: set[Path] = set()
        self._ready = False
        self._retry_after = 0.0
        self._unavailable = False
        self._lock = threading.RLock()

    @contextmanager
    def connection(self) -> Generator[psycopg.Connection[CacheRow]]:
        with self._lock:
            if time.monotonic() < self._retry_after:
                raise CacheDatabaseUnavailable()
            try:
                with psycopg.Connection[CacheRow].connect(
                    host=self.config.host,
                    port=self.config.port,
                    dbname=self.config.dbname,
                    user=self.config.user,
                    password=self.config.password.get_secret_value(),
                    connect_timeout=self.config.connect_timeout,
                    options="-c statement_timeout=5000 -c lock_timeout=2000",
                    row_factory=class_row(CacheRow),
                ) as connection:
                    if not self._ready:
                        _ = connection.execute(
                            sql.SQL(
                                """CREATE TABLE IF NOT EXISTS {} (
                                    question_hash text PRIMARY KEY, question text NOT NULL,
                                    answer text NOT NULL, verified boolean NOT NULL DEFAULT false,
                                    updated_at timestamptz NOT NULL DEFAULT now())"""
                            ).format(self.table)
                        )
                        connection.commit()
                        self._ready = True
                    yield connection
                if self._unavailable:
                    logger.info("缓存数据库连接已恢复，待同步答案已写入数据库")
                self._unavailable = False
            except psycopg.Error as exc:
                self._ready = False
                self._retry_after = time.monotonic() + 5
                if not self._unavailable:
                    logger.warning(
                        "缓存数据库不可用，使用 JSON 镜像；数据库恢复后自动同步 (SQLSTATE={})",
                        exc.sqlstate,
                    )
                self._unavailable = True
                raise CacheDatabaseUnavailable() from exc

    def save(
        self, connection: psycopg.Connection[CacheRow], records: dict[str, CacheValue]
    ) -> None:
        insert = sql.SQL(
            """INSERT INTO {} (question_hash, question, answer, verified) VALUES (%s, %s, %s, %s)
            ON CONFLICT (question_hash) DO NOTHING"""
        ).format(self.table)
        update = sql.SQL(
            """INSERT INTO {} (question_hash, question, answer, verified) VALUES (%s, %s, %s, %s)
            ON CONFLICT (question_hash) DO UPDATE SET answer=EXCLUDED.answer,
            verified=EXCLUDED.verified, updated_at=now() WHERE {}.question=EXCLUDED.question"""
        ).format(self.table, sql.Identifier("answer_cache"))
        with connection.cursor() as cursor:
            for question, value in records.items():
                _ = cursor.execute(
                    update if value.pending else insert,
                    (
                        hashlib.sha256(question.encode("utf-8")).hexdigest(),
                        question,
                        value.answer,
                        value.verified,
                    ),
                )

    def get(
        self, connection: psycopg.Connection[CacheRow], question: str
    ) -> CacheValue | None:
        row = connection.execute(
            sql.SQL(
                "SELECT answer, verified FROM {} WHERE question_hash=%s AND question=%s"
            ).format(self.table),
            (hashlib.sha256(question.encode("utf-8")).hexdigest(), question),
        ).fetchone()
        return CacheValue(answer=row.answer, verified=row.verified) if row else None


@lru_cache(maxsize=16)
def postgres_cache(config: CacheDatabaseConfig) -> PostgresCache:
    return PostgresCache(config)
