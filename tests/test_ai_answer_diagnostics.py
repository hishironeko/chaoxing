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


class _JsonResponse:
    def __init__(self, status_code, text, payload=None):
        self.status_code = status_code
        self.text = text
        self._payload = payload or {}

    def json(self):
        return self._payload


class _SequenceTransport:
    """按顺序返回预设响应，并记录最后一次请求体。"""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0
        self.last_payload = None

    def post(self, url, *, headers, json, timeout):
        self.last_payload = dict(json)
        index = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[index]


def _ok_response(answer="B"):
    return _JsonResponse(
        200,
        '{"choices":[{"message":{"content":"%s"}}]}' % answer,
        {"choices": [{"message": {"content": answer}}]},
    )


def test_unsupported_temperature_is_dropped_and_retried(monkeypatch):
    """kimi-k3 等模型拒绝 temperature 时，应去掉该参数重试而不是直接失败。"""
    monkeypatch.setattr("api.ai_answer.logger", type("L", (), {
        "warning": staticmethod(lambda m: None),
        "debug": staticmethod(lambda m: None),
    })())

    body = '{"error":{"code":"invalid_parameter_error","message":"Parameter \'temperature\'=0.3 is not supported for kimi-k3 model."}}'
    transport = _SequenceTransport([_JsonResponse(400, body), _ok_response("B")])

    config = AIConfig(
        enabled=True,
        api_base="https://primary.example/v1",
        api_key="primary-key",
        model="kimi-k3.1-pro",
        temperature=0.3,
        max_retries=2,
    )
    service = AIAnswerService(config, transport=transport, sleep=lambda _: None)

    result = service.answer(AnswerQuestion.from_parts("题目", "single", "A. 甲\nB. 乙"))

    assert transport.calls == 2, "应重试一次"
    assert "temperature" not in transport.last_payload, "重试时不应再发送 temperature"
    assert result == AnswerMatch("B", "乙")


def test_other_400_errors_are_not_retried(monkeypatch):
    """与 temperature 无关的 400 不应触发参数降级。"""
    monkeypatch.setattr("api.ai_answer.logger", type("L", (), {
        "warning": staticmethod(lambda m: None),
        "debug": staticmethod(lambda m: None),
    })())

    body = '{"error":{"code":"model_not_found","message":"Model not exist."}}'
    transport = _SequenceTransport([_JsonResponse(400, body), _ok_response("B")])

    config = AIConfig(
        enabled=True,
        api_base="https://primary.example/v1",
        api_key="primary-key",
        model="missing-model",
        temperature=0.3,
        max_retries=2,
    )
    service = AIAnswerService(config, transport=transport, sleep=lambda _: None)

    assert service.answer(AnswerQuestion.from_parts("题目", "single", "A. 甲\nB. 乙")) is None
    assert transport.calls == 1, "非 temperature 的 400 不应重试"


def test_temperature_is_omitted_for_subsequent_questions(monkeypatch):
    """降级结果要记住，后续题目不应每次都先吃一个 400。"""
    monkeypatch.setattr("api.ai_answer.logger", type("L", (), {
        "warning": staticmethod(lambda m: None),
        "debug": staticmethod(lambda m: None),
    })())

    body = '{"error":{"code":"invalid_parameter_error","message":"Parameter \'temperature\' is not supported for kimi-k3 model."}}'
    transport = _SequenceTransport([_JsonResponse(400, body), _ok_response("B"), _ok_response("B")])

    config = AIConfig(
        enabled=True,
        api_base="https://primary.example/v1",
        api_key="primary-key",
        model="kimi-k3.1-pro",
        temperature=0.3,
        max_retries=2,
    )
    service = AIAnswerService(config, transport=transport, sleep=lambda _: None)
    question = AnswerQuestion.from_parts("题目", "single", "A. 甲\nB. 乙")

    assert service.answer(question) == AnswerMatch("B", "乙")
    calls_after_first = transport.calls
    assert service.answer(question) == AnswerMatch("B", "乙")

    assert transport.calls == calls_after_first + 1, "第二题应一次成功，不再重试"
    assert "temperature" not in transport.last_payload
