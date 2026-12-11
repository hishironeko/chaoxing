import configparser
from pathlib import Path

from api import ai_answer
from api.ai_answer import AIAnswerService, AIConfig, AnswerMatch, AnswerQuestion, match_answer_to_options
from api.answer import AI, CacheDAO, SiliconFlow, Tiku
import requests


class CacheStub:
    def get_cache(self, question):
        return None

    def get_cache_entry(self, question):
        answer = self.get_cache(question)
        return {"answer": answer, "verified": False} if answer else None


def test_cache_text_is_matched_to_current_option(monkeypatch):
    class StubCache(CacheStub):
        def __init__(self):
            pass

        def get_cache(self, question):
            return " 北京 "

        def add_cache(self, question, answer, verified=False):
            raise AssertionError("cache hit must not rewrite the cache")

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)

    class CacheHitTiku(Tiku):
        def _query(self, question):
            raise AssertionError("cache hit must not query question bank")

    class NoCallAI:
        def answer(self, question):
            raise AssertionError("cache hit must not call AI")

    tiku = CacheHitTiku()
    tiku.DISABLE = False
    tiku._ai_fallback = NoCallAI()
    question = {
        "title": "中国的首都是哪里？",
        "type": "single",
        "options": "A. 上海\nB. 北京\nC. 广州\nD. 深圳",
    }

    assert tiku.query(question) == "B"


def test_invalid_question_bank_answer_uses_ai_fallback(monkeypatch):
    class StubCache(CacheStub):
        saved = None

        def __init__(self):
            pass

        def get_cache(self, question):
            return None

        def add_cache(self, question, answer, verified=False):
            self.saved = (question, answer)

    class StubAI:
        def answer(self, question):
            return AnswerMatch(submit_value="B", cache_value="北京")

    class BankTiku(Tiku):
        def _query(self, question):
            return "E"

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)

    tiku = BankTiku()
    tiku.DISABLE = False
    tiku._ai_fallback = StubAI()
    question = {
        "title": "中国的首都是哪里？",
        "type": "single",
        "options": "A. 上海\nB. 北京\nC. 广州\nD. 深圳",
    }

    assert tiku.query(question) == "B"


def test_valid_question_bank_answer_does_not_call_ai(monkeypatch):
    class StubCache(CacheStub):
        def __init__(self):
            pass

        def get_cache(self, question):
            return None

        def add_cache(self, question, answer, verified=False):
            assert answer == "北京"

    class NoCallAI:
        def answer(self, question):
            raise AssertionError("valid question-bank answer must not call AI")

    class BankTiku(Tiku):
        def _query(self, question):
            return "北京"

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)

    tiku = BankTiku()
    tiku.DISABLE = False
    tiku._ai_fallback = NoCallAI()

    assert tiku.query(
        {
            "title": "中国的首都是哪里？",
            "type": "single",
            "options": "A. 上海\nB. 北京\nC. 广州\nD. 深圳",
        }
    ) == "B"


def test_enabled_cache_verification_replaces_unverified_cache(monkeypatch):
    class StubCache:
        saved = []

        def __init__(self):
            pass

        def get_cache_entry(self, question):
            return {"answer": "上海", "verified": False}

        def add_cache(self, question, answer, verified=False):
            self.saved.append((question, answer, verified))

    class StubAI:
        config = type("Config", (), {"verify_cache_answer": True})()

        def answer(self, question):
            return AnswerMatch("B", "北京")

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)
    tiku = Tiku()
    tiku.DISABLE = False
    tiku._ai_fallback = StubAI()

    assert tiku.query({"title": "首都", "type": "single", "options": "A. 上海\nB. 北京"}) == "B"
    assert StubCache.saved[-1][2] is True


def test_verified_cache_entry_skips_ai_review_and_question_bank(monkeypatch):
    class StubCache:
        def __init__(self):
            pass

        def get_cache_entry(self, question):
            return {"answer": "北京", "verified": True}

    class NoCallAI:
        config = type("Config", (), {"verify_cache_answer": True})()

        def answer(self, question):
            raise AssertionError("verified cache entries must not call AI")

    class NoQuestionBank(Tiku):
        def _query(self, question):
            raise AssertionError("verified cache entries must not query the bank")

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)
    tiku = NoQuestionBank()
    tiku.DISABLE = False
    tiku._ai_fallback = NoCallAI()

    assert tiku.query({"title": "首都", "type": "single", "options": "A. 上海\nB. 北京"}) == "B"


def test_question_bank_answer_is_verified_when_enabled(monkeypatch):
    class StubCache:
        saved = []

        def __init__(self):
            pass

        def get_cache_entry(self, question):
            return None

        def add_cache(self, question, answer, verified=False):
            self.saved.append((question, answer, verified))

    class StubAI:
        config = type("Config", (), {"verify_cache_answer": True})()

        def answer(self, question):
            return AnswerMatch("A", "上海")

    class BankTiku(Tiku):
        def _query(self, question):
            return "北京"

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)
    tiku = BankTiku()
    tiku.DISABLE = False
    tiku._ai_fallback = StubAI()

    assert tiku.query({"title": "首都", "type": "single", "options": "A. 上海\nB. 北京"}) == "A"
    assert StubCache.saved[-1][2] is True


def test_unreviewed_ai_answer_is_not_marked_verified(monkeypatch):
    class StubCache:
        saved = []

        def __init__(self):
            pass

        def get_cache_entry(self, question):
            return None

        def add_cache(self, question, answer, verified=False):
            self.saved.append((question, answer, verified))

    class StubAI:
        config = type("Config", (), {"verify_cache_answer": False})()

        def answer(self, question):
            return AnswerMatch("B", "北京")

    class BankTiku(Tiku):
        def _query(self, question):
            return "E"

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)
    tiku = BankTiku()
    tiku.DISABLE = False
    tiku._ai_fallback = StubAI()

    assert tiku.query({"title": "首都", "type": "single", "options": "A. 上海\nB. 北京"}) == "B"
    assert StubCache.saved[-1][2] is False


def test_enabled_verification_reviews_ai_fallback_answer_before_returning(monkeypatch):
    class StubCache:
        saved = []

        def __init__(self):
            pass

        def get_cache_entry(self, question):
            return None

        def add_cache(self, question, answer, verified=False):
            self.saved.append((question, answer, verified))

    class StubAI:
        config = type("Config", (), {"verify_cache_answer": True})()

        def __init__(self):
            self.answers = iter(
                [AnswerMatch("A", "上海"), AnswerMatch("B", "北京")]
            )

        def answer(self, question):
            return next(self.answers)

    class BankTiku(Tiku):
        def _query(self, question):
            return "E"

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)
    tiku = BankTiku()
    tiku.DISABLE = False
    tiku._ai_fallback = StubAI()

    assert tiku.query({"title": "首都", "type": "single", "options": "A. 上海\nB. 北京"}) == "B"
    assert StubCache.saved[-1][1:] == ("北京", True)


def test_ai_fallback_is_used_after_primary_returns_no_answer():
    class StubAI:
        def __init__(self, result):
            self.result = result
            self.calls = 0

        def answer(self, question):
            self.calls += 1
            return self.result

    primary = StubAI(None)
    secondary = StubAI(AnswerMatch("B", "北京"))
    tiku = Tiku()
    tiku._ai_fallback = primary
    tiku._ai_secondary = secondary

    result = tiku._ask_ai(AnswerQuestion.from_parts("首都", "single", "A. 上海\nB. 北京"))

    assert result == AnswerMatch("B", "北京")
    assert primary.calls == 1
    assert secondary.calls == 1


def test_ai_providers_initialize_review_and_secondary_services(monkeypatch):
    services = []

    class ServiceStub:
        def __init__(self, config):
            self.config = config
            services.append(self)

    monkeypatch.setattr("api.answer.AIAnswerService", ServiceStub)
    ai_config = {
        "ai_enabled": "true",
        "ai_base": "https://primary.example/v1",
        "ai_key": "primary-key",
        "ai_model": "primary-model",
        "verify_cache_answer": "true",
        "fallback_model": "backup-model",
    }
    tiku_config = {
        "provider": "AI",
        "endpoint": "https://provider.example/v1",
        "key": "provider-key",
        "model": "provider-model",
    }
    provider = AI()
    provider.config_set(tiku_config, ai_config)
    provider.init_tiku()

    assert provider._ai_fallback is services[0]
    assert provider._ai_secondary is services[1]
    assert provider._ai_fallback.config.verify_cache_answer is True

    siliconflow = SiliconFlow()
    siliconflow.config_set(
        {
            "provider": "SiliconFlow",
            "siliconflow_key": "provider-key",
        },
        ai_config,
    )
    siliconflow.init_tiku()
    assert siliconflow._ai_fallback is services[2]
    assert siliconflow._ai_secondary is services[3]


def test_random_answer_review_uses_ai_when_enabled(monkeypatch):
    class StubCache:
        def add_cache(self, question, answer, verified=False):
            assert verified is True

    class StubAI:
        config = type("Config", (), {"verify_cache_answer": True})()

        def answer(self, question):
            return AnswerMatch("B", "北京")

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)
    tiku = Tiku()
    tiku._ai_fallback = StubAI()

    assert tiku.review_answer(
        {"title": "首都", "type": "single", "options": "A. 上海\nB. 北京"},
        "A",
    ) == "B"


def test_cache_entry_round_trips_review_state_and_reads_legacy_values(tmp_path):
    cache_path = tmp_path / "cache.json"
    cache_path.write_text('{"旧题":"旧答案"}', encoding="utf-8")
    cache = CacheDAO(str(cache_path), config_file=tmp_path / "disabled-database.ini")

    assert cache.get_cache_entry("旧题") == {"answer": "旧答案", "verified": False}
    cache.add_cache("新题", "新答案", verified=True)

    assert cache.get_cache_entry("新题") == {"answer": "新答案", "verified": True}
    assert cache.get_cache("新题") == "新答案"


def test_ai_config_builds_independent_fallback_and_inherits_blank_connection_fields():
    primary = AIConfig.from_mapping(
        {
            "enabled": "true",
            "api_base": "https://primary.example/v1",
            "api_key": "primary-key",
            "model": "primary-model",
            "fallback_model": "secondary-model",
        }
    )

    fallback = primary.fallback()

    assert fallback is not None
    assert fallback.api_base == "https://primary.example/v1"
    assert fallback.api_key == "primary-key"
    assert fallback.model == "secondary-model"

    independent = AIConfig.from_mapping(
        {
            "enabled": "true",
            "api_base": "https://primary.example/v1",
            "api_key": "primary-key",
            "model": "primary-model",
            "fallback_api_base": "https://secondary.example/v1",
            "fallback_api_key": "secondary-key",
            "fallback_model": "secondary-model",
        }
    ).fallback()

    assert independent is not None
    assert independent.api_base == "https://secondary.example/v1"
    assert independent.api_key == "secondary-key"


def test_cache_mismatch_continues_to_question_bank(monkeypatch):
    calls = []

    class StubCache(CacheStub):
        def __init__(self):
            pass

        def get_cache(self, question):
            return "南京"

        def add_cache(self, question, answer, verified=False):
            calls.append((question, answer))

    class BankTiku(Tiku):
        def _query(self, question):
            calls.append("question_bank")
            return "广州"

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)

    tiku = BankTiku()
    tiku.DISABLE = False

    assert tiku.query(
        {
            "title": "中国的首都是哪里？",
            "type": "single",
            "options": "A. 上海\nB. 北京\nC. 广州\nD. 深圳",
        }
    ) == "C"
    assert calls == ["question_bank", ("中国的首都是哪里？", "广州")]


def test_disabled_ai_preserves_question_bank_failure(monkeypatch):
    class StubCache(CacheStub):
        def __init__(self):
            pass

        def get_cache(self, question):
            return None

        def add_cache(self, question, answer, verified=False):
            raise AssertionError("invalid answers must not be cached")

    class BankTiku(Tiku):
        def _query(self, question):
            return "E"

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)

    tiku = BankTiku()
    tiku.DISABLE = False
    tiku._ai_fallback = None

    assert tiku.query(
        {
            "title": "题目",
            "type": "single",
            "options": "A. 是\nB. 否",
        }
    ) is None


def test_invalid_ai_answer_is_not_cached(monkeypatch):
    class StubCache(CacheStub):
        saved = []

        def __init__(self):
            pass

        def get_cache(self, question):
            return None

        def add_cache(self, question, answer, verified=False):
            self.saved.append((question, answer))

    class StubAI:
        def answer(self, question):
            return None

    class BankTiku(Tiku):
        def _query(self, question):
            return "E"

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)

    tiku = BankTiku()
    tiku.DISABLE = False
    tiku._ai_fallback = StubAI()

    assert tiku.query(
        {
            "title": "题目",
            "type": "single",
            "options": "A. 是\nB. 否",
        }
    ) is None
    assert StubCache.saved == []


def test_multiple_answer_requires_every_option_to_match():
    question = AnswerQuestion.from_parts(
        "哪些属于操作系统？",
        "multiple",
        "A. Windows\nB. Linux\nC. MySQL\nD. macOS",
    )

    valid = match_answer_to_options(question, "Windows\nLinux\nmacOS")
    invalid = match_answer_to_options(question, "Windows\nLinux\n不存在的答案")

    assert valid is not None
    assert valid.submit_value == "A,B,D"
    assert valid.cache_value == "Windows\nLinux\nmacOS"
    assert invalid is None


def test_ai_parser_accepts_json_code_block():
    question = AnswerQuestion.from_parts(
        "中国的首都是哪里？",
        "single",
        "A. 上海\nB. 北京\nC. 广州\nD. 深圳",
    )

    result = ai_answer.parse_ai_answer('```json\n{"Answer": ["B"]}\n```', question)

    assert result is not None
    assert result.submit_value == "B"
    assert result.cache_value == "北京"


def test_ai_service_posts_structured_question_and_parses_response():
    class Response:
        status_code = 200
        text = "ok"

        def json(self):
            return {"choices": [{"message": {"content": "答案是 b"}}]}

    class Transport:
        def __init__(self):
            self.calls = []

        def post(self, url, *, headers, json, timeout):
            self.calls.append((url, headers, json, timeout))
            return Response()

    transport = Transport()
    service = AIAnswerService(
        AIConfig(enabled=True, api_base="https://example.test/v1", api_key="secret", model="m"),
        transport=transport,
        sleep=lambda _: None,
    )
    question = AnswerQuestion.from_parts(
        "中国的首都是哪里？", "single", "A. 上海\nB. 北京\nC. 广州\nD. 深圳"
    )

    result = service.answer(question)

    assert result is not None
    assert result.submit_value == "B"
    assert transport.calls[0][0] == "https://example.test/v1/chat/completions"
    assert "题型：单选题" in transport.calls[0][2]["messages"][1]["content"]


def test_ai_service_does_not_retry_auth_failure():
    class Response:
        status_code = 401
        text = "unauthorized"

        def json(self):
            return {}

    class Transport:
        calls = 0

        def post(self, url, *, headers, json, timeout):
            self.calls += 1
            return Response()

    transport = Transport()
    service = AIAnswerService(
        AIConfig(enabled=True, api_base="https://example.test", api_key="secret", model="m", max_retries=2),
        transport=transport,
        sleep=lambda _: None,
    )
    question = AnswerQuestion.from_parts("题目", "single", "A. 是\nB. 否")

    assert service.answer(question) is None
    assert transport.calls == 1


def test_ai_service_retries_rate_limit_and_server_failure():
    class Response:
        def __init__(self, status_code):
            self.status_code = status_code
            self.text = "failure"

        def json(self):
            return {}

    class Transport:
        def __init__(self):
            self.calls = 0

        def post(self, url, *, headers, json, timeout):
            self.calls += 1
            return Response(429 if self.calls == 1 else 503)

    transport = Transport()
    service = AIAnswerService(
        AIConfig(enabled=True, api_base="https://example.test", api_key="secret", model="m", max_retries=2),
        transport=transport,
        sleep=lambda _: None,
    )

    assert service.answer(AnswerQuestion.from_parts("题目", "single", "A. 是\nB. 否")) is None
    assert transport.calls == 2


def test_tiku_init_enables_configured_ai_fallback(monkeypatch):
    class StubService:
        def __init__(self, config):
            self.config = config

        def answer(self, question):
            return AnswerMatch("B", "北京")

    monkeypatch.setattr("api.answer.AIAnswerService", StubService)
    tiku = Tiku()
    tiku.DISABLE = False
    tiku.config_set(
        {
            "provider": "BankTiku",
            "ai_enabled": "true",
            "ai_base": "https://example.test/v1",
            "ai_key": "secret",
            "ai_model": "m",
        }
    )

    tiku.init_tiku()

    assert isinstance(tiku._ai_fallback, StubService)
    assert tiku._ai_fallback.config.enabled is True


def test_tiku_init_uses_independent_ai_config_with_real_question_bank(monkeypatch):
    class StubService:
        def __init__(self, config):
            self.config = config

    monkeypatch.setattr("api.answer.AIAnswerService", StubService)
    tiku = Tiku()
    tiku.DISABLE = False
    tiku.config_set(
        {"provider": "TikuYanxi", "tokens": "bank-token"},
        {
            "enabled": "true",
            "api_base": "https://ai.example/v1",
            "api_key": "secret",
            "model": "fallback-model",
        },
    )

    tiku = tiku.get_tiku_from_config()
    tiku.init_tiku()

    assert tiku._ai_fallback.config.enabled is True
    assert tiku._ai_fallback.config.api_base == "https://ai.example/v1"
    assert tiku._ai_fallback.config.model == "fallback-model"


def test_empty_independent_ai_config_does_not_read_legacy_file(monkeypatch):
    class UnexpectedService:
        def __init__(self, config):
            raise AssertionError("an explicit empty AI group must keep fallback disabled")

    monkeypatch.setattr("api.answer.AIAnswerService", UnexpectedService)
    tiku = Tiku()
    tiku.DISABLE = False
    tiku.config_set({"provider": "TikuYanxi", "tokens": "bank-token"}, {})
    monkeypatch.setattr(tiku, "_get_ai_conf", lambda: {"enabled": "true", "api_key": "secret", "api_base": "https://ai.example", "model": "m"})

    tiku.init_tiku()

    assert tiku._ai_fallback is None


def test_tiku_init_keeps_ai_fallback_disabled_by_default(monkeypatch):
    class UnexpectedService:
        def __init__(self, config):
            raise AssertionError("disabled AI must not construct a fallback service")

    monkeypatch.setattr("api.answer.AIAnswerService", UnexpectedService)
    tiku = Tiku()
    tiku.DISABLE = False
    tiku.config_set(
        {
            "provider": "TikuYanxi",
            "ai_enabled": "false",
            "ai_base": "https://example.test/v1",
            "ai_key": "secret",
            "ai_model": "m",
        }
    )

    tiku.init_tiku()

    assert tiku._ai_fallback is None


def test_judgement_answer_uses_option_text_for_existing_submitter():
    question = AnswerQuestion.from_parts("Python 是编程语言。", "judgement", "A. 正确\nB. 错误")

    result = match_answer_to_options(question, "A")

    assert result is not None
    assert result.submit_value == "正确"
    assert result.cache_value == "正确"


def test_ai_service_retries_timeout_a_limited_number_of_times():
    class Transport:
        calls = 0

        def post(self, url, *, headers, json, timeout):
            self.calls += 1
            raise requests.Timeout("slow")

    transport = Transport()
    service = AIAnswerService(
        AIConfig(enabled=True, api_base="https://example.test", api_key="secret", model="m", max_retries=2),
        transport=transport,
        sleep=lambda _: None,
    )

    assert service.answer(AnswerQuestion.from_parts("题目", "single", "A. 是\nB. 否")) is None
    assert transport.calls == 2


def test_ai_service_handles_other_requests_failures():
    class Transport:
        calls = 0

        def post(self, url, *, headers, json, timeout):
            self.calls += 1
            raise requests.RequestException("proxy failed")

    transport = Transport()
    service = AIAnswerService(
        AIConfig(enabled=True, api_base="https://example.test", api_key="secret", model="m"),
        transport=transport,
        sleep=lambda _: None,
    )

    assert service.answer(AnswerQuestion.from_parts("题目", "single", "A. 是\nB. 否")) is None
    assert transport.calls == 2


def test_example_config_is_parseable_and_uses_current_tiku_contract():
    config = configparser.ConfigParser()
    config.read(Path(__file__).parents[1] / "config.ini.example", encoding="utf-8")

    tiku = config["tiku"]
    ai = config["ai"]

    assert tiku["provider"] == "TikuYanxi"
    assert tiku["tokens"] == ""
    assert ai["enabled"] == "false"
    assert ai["api_base"] == "https://api.openai.com/v1"
    assert ai["api_key"] == ""
    assert ai["model"] == "gpt-4o-mini"
