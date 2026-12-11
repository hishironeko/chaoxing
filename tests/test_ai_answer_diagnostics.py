"""AI 兜底在题库缺省时的可用性，以及失败日志的可诊断性。"""

from api import ai_answer
from api.ai_answer import AIAnswerService, AIConfig, AnswerMatch, AnswerQuestion
from api.answer import Tiku


class _NoCache:
    """缓存层桩：不命中、不落盘，隔离数据库依赖。"""

    def __init__(self):
        pass

    def get_cache_entry(self, question):
        return None

    def add_cache(self, question, answer, verified=False):
        pass


def _question():
    return {
        "title": "中国的首都是哪里？",
        "type": "single",
        "options": "A. 上海\nB. 北京\nC. 广州\nD. 深圳",
    }


def test_provider_missing_keeps_ai_fallback_alive(monkeypatch):
    """provider 为空只应关闭题库查询，AI 兜底必须照常初始化。"""
    services = []

    class ServiceStub:
        def __init__(self, config):
            self.config = config
            services.append(self)

    monkeypatch.setattr("api.answer.AIAnswerService", ServiceStub)

    tiku = Tiku()
    tiku.config_set(
        {"provider": "", "submit": "true"},
        {
            "ai_enabled": "true",
            "ai_base": "https://primary.example/v1",
            "ai_key": "primary-key",
            "ai_model": "primary-model",
        },
    )
    # 走真实启动链路：先按 provider 载入题库，再做初始化
    tiku = tiku.get_tiku_from_config()
    tiku.init_tiku()

    assert tiku.DISABLE is True, "题库查询应保持禁用"
    assert tiku._ai_fallback is services[0], "AI 兜底不应因题库缺省而被跳过"
    assert tiku.answerable is True


def test_disabled_question_bank_still_answers_through_ai(monkeypatch):
    """题库禁用时，query 仍应通过 AI 兜底给出答案。"""
    monkeypatch.setattr("api.answer.CacheDAO", _NoCache)

    class StubAI:
        config = type("Config", (), {"verify_cache_answer": False})()

        def answer(self, question):
            return AnswerMatch("B", "北京")

    tiku = Tiku()
    tiku.DISABLE = True
    tiku._ai_fallback = StubAI()

    assert tiku.query(_question()) == "B"


def test_disabled_question_bank_without_ai_returns_none(monkeypatch):
    """既无题库也无 AI 时必须保持原有短路行为，不能去查库。"""
    monkeypatch.setattr("api.answer.CacheDAO", _NoCache)

    class BankTiku(Tiku):
        def _query(self, question):
            raise AssertionError("题库禁用且无 AI 时不应查询题库")

    tiku = BankTiku()
    tiku.DISABLE = True

    assert tiku.query(_question()) is None


def test_answerable_reflects_bank_or_ai_availability():
    tiku = Tiku()

    tiku.DISABLE = False
    assert tiku.answerable is True, "题库可用即可答题"

    tiku.DISABLE = True
    assert tiku.answerable is False, "题库禁用且无 AI 时不可答题"

    tiku._ai_fallback = object()
    assert tiku.answerable is True, "有 AI 兜底时仍可答题"


def _service_with_transport(transport, max_retries=1):
    config = AIConfig(
        enabled=True,
        api_base="https://primary.example/v1",
        api_key="primary-key",
        model="primary-model",
        max_retries=max_retries,
    )
    return AIAnswerService(config, transport=transport, sleep=lambda _: None)


class _Response:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text

    def json(self):
        return {}


class _Transport:
    def __init__(self, response):
        self._response = response

    def post(self, url, *, headers, json, timeout):
        return self._response


def test_retryable_failure_logs_response_body(monkeypatch):
    """502 必须把上游响应体写进日志，否则无法定位网关错误。"""
    captured = []

    class FakeLogger:
        def warning(self, message):
            captured.append(message)

        def info(self, message):
            captured.append(message)

    monkeypatch.setattr("api.ai_answer.logger", FakeLogger())

    body = '{"error":"upstream connect error or disconnect/reset before headers"}'
    service = _service_with_transport(_Transport(_Response(502, body)))

    assert service.answer(AnswerQuestion.from_parts("题目", "single", "A. 甲\nB. 乙")) is None
    assert any("502" in message and "upstream connect error" in message for message in captured), captured


def test_auth_failure_logs_response_body(monkeypatch):
    """403 同样需要响应体，便于区分是 key 失效还是网关拒绝。"""
    captured = []

    class FakeLogger:
        def warning(self, message):
            captured.append(message)

        def info(self, message):
            captured.append(message)

    monkeypatch.setattr("api.ai_answer.logger", FakeLogger())

    body = '{"error":{"code":"AccessDenied","message":"invalid api key"}}'
    service = _service_with_transport(_Transport(_Response(403, body)))

    assert service.answer(AnswerQuestion.from_parts("题目", "single", "A. 甲\nB. 乙")) is None
    assert any("403" in message and "AccessDenied" in message for message in captured), captured
