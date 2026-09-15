from api import ai_answer
from api.ai_answer import AIAnswerService, AIConfig, AnswerMatch, AnswerQuestion, match_answer_to_options
from api.answer import Tiku
import requests


def test_cache_text_is_matched_to_current_option(monkeypatch):
    class StubCache:
        def __init__(self):
            pass

        def get_cache(self, question):
            return " 北京 "

        def add_cache(self, question, answer):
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
    class StubCache:
        saved = None

        def __init__(self):
            pass

        def get_cache(self, question):
            return None

        def add_cache(self, question, answer):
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
            return {"choices": [{"message": {"content": "答案是 B"}}]}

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
