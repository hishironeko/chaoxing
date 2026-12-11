import configparser
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from pydantic import ValidationError

from api.answer import CacheDAO


@pytest.fixture
def database_config(tmp_path: Path) -> Iterator[Path]:
    source = Path(os.environ.get("CACHE_DATABASE_CONFIG", "data/cache_database.ini"))
    if not source.is_file():
        pytest.skip("需要本地 PostgreSQL 缓存配置")
    config = configparser.ConfigParser(interpolation=None)
    config.read(source, encoding="utf-8")
    section = config["cache_database"]
    schema = "cache_test_" + uuid4().hex
    with psycopg.connect(
        host=section["host"],
        port=int(section["port"]),
        dbname=section["dbname"],
        user=section["user"],
        password=section["password"],
        autocommit=True,
    ) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        section["schema"] = schema
        path = tmp_path / "database.ini"
        with path.open("w", encoding="utf-8") as target:
            config.write(target)
        try:
            yield path
        finally:
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )


def test_migration_preserves_legacy_answers_and_verified_state(
    tmp_path: Path,
    database_config: Path,
) -> None:
    # Given
    source = tmp_path / "cache.json"
    source.write_text(
        '{"旧题":"旧答案","已复核":{"answer":"北京","verified":true}}',
        encoding="utf-8",
    )
    cache = CacheDAO(str(source), config_file=database_config)

    # When
    count = cache.migrate_json()

    # Then
    assert count == 2
    assert cache.get_cache_entry("旧题") == {"answer": "旧答案", "verified": False}
    assert cache.get_cache_entry("已复核") == {"answer": "北京", "verified": True}


def test_database_answer_survives_json_removal_and_repeated_migration(
    tmp_path: Path,
    database_config: Path,
) -> None:
    # Given
    source = tmp_path / "cache.json"
    source.write_text('{"题目":"旧答案"}', encoding="utf-8")
    cache = CacheDAO(str(source), config_file=database_config)
    cache.migrate_json()
    cache.add_cache("题目", "新答案", verified=True)
    source.write_text('{"题目":"旧答案"}', encoding="utf-8")

    # When
    cache.migrate_json()
    source.unlink()
    reloaded = CacheDAO(str(source), config_file=database_config)

    # Then
    assert reloaded.get_cache_entry("题目") == {"answer": "新答案", "verified": True}


def test_offline_updates_survive_restart_and_sync_when_database_recovers(
    tmp_path: Path,
    database_config: Path,
) -> None:
    # Given
    source = tmp_path / "cache.json"
    cache = CacheDAO(str(source), config_file=database_config)
    cache.add_cache("首都", "上海")
    config = configparser.ConfigParser(interpolation=None)
    config.read(database_config, encoding="utf-8")
    config["cache_database"]["port"] = "1"
    config["cache_database"]["connect_timeout"] = "1"
    offline_config = tmp_path / "offline.ini"
    with offline_config.open("w", encoding="utf-8") as target:
        config.write(target)

    # When
    offline = CacheDAO(str(source), config_file=offline_config)
    offline.add_cache("首都", "北京", verified=True)
    offline_entry = CacheDAO(str(source), config_file=offline_config).get_cache_entry(
        "首都"
    )
    restarted = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import json, sys; from pathlib import Path; from api.cache_store import CacheDAO; "
                "print(json.dumps(CacheDAO(sys.argv[1], config_file=Path(sys.argv[2]))"
                ".get_cache_entry(sys.argv[3])))"
            ),
            str(source),
            str(database_config),
            "首都",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    recovered = CacheDAO(str(source), config_file=database_config)
    recovered_entry = json.loads(restarted.stdout)
    source.unlink()

    # Then
    assert offline_entry == {"answer": "北京", "verified": True}
    assert recovered_entry == {"answer": "北京", "verified": True}
    assert recovered.get_cache_entry("首都") == {"answer": "北京", "verified": True}


def test_parallel_writes_preserve_long_unicode_questions(
    tmp_path: Path,
    database_config: Path,
) -> None:
    # Given
    source = tmp_path / "cache.json"
    questions = ["很长的中文题目'" * 1000 + str(index) for index in range(12)]

    def save(question: str) -> None:
        CacheDAO(str(source), config_file=database_config).add_cache(
            question, "A", verified=True
        )

    # When
    with ThreadPoolExecutor(max_workers=6) as executor:
        list(executor.map(save, questions))
    source.unlink()

    # Then
    cache = CacheDAO(str(source), config_file=database_config)
    assert all(
        cache.get_cache_entry(question) == {"answer": "A", "verified": True}
        for question in questions
    )


def test_database_remains_readable_when_json_mirror_is_corrupt(
    tmp_path: Path,
    database_config: Path,
) -> None:
    # Given
    source = tmp_path / "cache.json"
    cache = CacheDAO(str(source), config_file=database_config)
    cache.add_cache("首都", "北京", verified=True)
    source.write_bytes(b"broken json\xff")

    # When
    answer = cache.get_cache_entry("首都")

    # Then
    assert answer == {"answer": "北京", "verified": True}
    backups = list(tmp_path.glob("cache.json.bak.*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"broken json\xff"


def test_explicit_migration_rejects_corrupt_source_without_replacing_it(
    tmp_path: Path,
    database_config: Path,
) -> None:
    # Given
    source = tmp_path / "cache.json"
    source.write_bytes(b"broken json\xff")
    cache = CacheDAO(str(source), config_file=database_config)

    # When / Then
    with pytest.raises(ValidationError):
        cache.migrate_json()
    assert source.read_bytes() == b"broken json\xff"


def test_json_cache_is_usable_when_database_config_is_invalid(tmp_path: Path) -> None:
    # Given
    source = tmp_path / "cache.json"
    source.write_text('{"题目":"答案"}', encoding="utf-8")
    config = tmp_path / "invalid.ini"
    config.write_text(
        "[cache_database]\nenabled=true\nport=invalid\n", encoding="utf-8"
    )

    # When
    cache = CacheDAO(str(source), config_file=config)

    # Then
    assert cache.get_cache("题目") == "答案"


def test_enabling_database_preserves_existing_answer_after_json_only_write(
    tmp_path: Path,
    database_config: Path,
) -> None:
    database = CacheDAO(str(tmp_path / "database.json"), config_file=database_config)
    database.add_cache("题目", "数据库答案", verified=True)
    source = tmp_path / "json-only.json"
    local = CacheDAO(str(source), config_file=tmp_path / "missing.ini")
    local.add_cache("题目", "旧本地答案")

    enabled = CacheDAO(str(source), config_file=database_config)
    enabled.migrate_json()

    assert enabled.get_cache_entry("题目") == {
        "answer": "数据库答案",
        "verified": True,
    }
