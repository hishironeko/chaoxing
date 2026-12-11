"""JSON 缓存镜像与断线待同步记录。"""

import os
import shutil
import tempfile
from pathlib import Path
from typing import ClassVar, Final, TypedDict, final
from uuid import uuid4

from filelock import FileLock
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from api.logger import logger


class CacheEntry(TypedDict):
    answer: str
    verified: bool


class CacheValue(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, strict=True)

    answer: str
    verified: bool = False
    pending: bool = False

    def entry(self) -> CacheEntry:
        return {"answer": self.answer, "verified": self.verified}


_JSON_CACHE: Final = TypeAdapter(dict[str, str | CacheValue])
_CACHE_VALUES: Final = TypeAdapter(dict[str, CacheValue])


@final
class JsonCache:
    """由调用方在 lock 内读改写，跨线程和进程保持原子性。"""

    def __init__(self, file: str) -> None:
        self.path = Path(file).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = FileLock(str(self.path) + ".lock")

    def read(self, *, recover: bool = True) -> dict[str, CacheValue]:
        if not self.path.is_file():
            return {}
        payload = self.path.read_bytes()
        try:
            return self._parse(payload)
        except ValidationError:
            if not recover:
                raise
            backup = self.path.with_name(f"{self.path.name}.bak.{uuid4().hex}")
            _ = shutil.copy2(self.path, backup)
            text = payload.decode("utf-8", errors="ignore")
            first, last = text.find("{"), text.rfind("}")
            try:
                records = self._parse(text[first : last + 1])
            except ValidationError:
                records = {}
            self.write(records)
            logger.warning(
                "JSON 缓存镜像损坏，已备份并恢复 {} 条缓存；备份={}",
                len(records),
                backup,
            )
            return records

    @staticmethod
    def _parse(payload: str | bytes) -> dict[str, CacheValue]:
        raw = _JSON_CACHE.validate_json(payload)
        records: dict[str, CacheValue] = {}
        for question, value in raw.items():
            match value:
                case str():
                    records[question] = CacheValue(answer=value)
                case CacheValue():
                    records[question] = value
        return records

    def write(self, data: dict[str, CacheValue]) -> None:
        payload = _CACHE_VALUES.dump_json(data, indent=4)
        descriptor, name = tempfile.mkstemp(prefix=self.path.name, dir=self.path.parent)
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as target:
                _ = target.write(payload)
                target.flush()
                os.fsync(target.fileno())
            _ = temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)
