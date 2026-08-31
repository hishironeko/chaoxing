import pytest

from api import decode as decode_mod
from api import vision_ocr as vo
from api.task_context import TASK_CONTEXT


@pytest.fixture(autouse=True)
def _reset_ocr_cache():
    vo.reset_vision_ocr_config()
    yield
    vo.reset_vision_ocr_config()


def test_context_ocr_config_used_without_env(monkeypatch):
    monkeypatch.delenv("CHAOXING_VISION_OCR_PROVIDER", raising=False)
    monkeypatch.delenv("CHAOXING_VISION_OCR_KEY", raising=False)
    ctx_config = {
        "provider": "openai_compatible",
        "endpoint": "http://example.invalid/v1",
        "api_key": "k",
        "model": "m",
        "prompt": "p",
    }

    token = TASK_CONTEXT.set({"ocr_config": ctx_config})
    try:
        assert vo.is_vision_ocr_enabled() is True
    finally:
        TASK_CONTEXT.reset(token)


def test_context_explicitly_disables_ocr_despite_env(monkeypatch):
    monkeypatch.setenv("CHAOXING_VISION_OCR_PROVIDER", "openai")
    monkeypatch.setenv("CHAOXING_VISION_OCR_KEY", "k")

    token = TASK_CONTEXT.set({"ocr_config": None})
    try:
        assert vo.is_vision_ocr_enabled() is False
    finally:
        TASK_CONTEXT.reset(token)


def test_env_fallback_without_context(monkeypatch):
    monkeypatch.setenv("CHAOXING_VISION_OCR_PROVIDER", "openai")
    monkeypatch.setenv("CHAOXING_VISION_OCR_KEY", "k")

    assert vo.is_vision_ocr_enabled() is True


class _FakeImageResponse:
    status_code = 200
    content = b"\x89PNG\r\n\x1a\nfake-image-bytes"


class _FakeSession:
    def __init__(self):
        self.urls = []
        self.headers = {}
        self.cookies = {}

    def get(self, url, headers=None, timeout=None):
        self.urls.append(url)
        return _FakeImageResponse()


def test_decode_image_download_uses_context_session(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr(decode_mod, "is_vision_ocr_enabled", lambda: True)
    monkeypatch.setattr(decode_mod, "vision_ocr", lambda image_bytes: "识别结果")

    token = TASK_CONTEXT.set({"session": fake})
    try:
        result = decode_mod._ocr_image_to_text("https://p.ananas.chaoxing.com/img.png")
    finally:
        TASK_CONTEXT.reset(token)

    assert result == "识别结果"
    assert fake.urls == ["https://p.ananas.chaoxing.com/img.png"]


def test_decode_image_download_falls_back_without_context(monkeypatch):
    created = []
    real_session_cls = decode_mod.requests.Session

    class _RecorderSession(real_session_cls):
        def __init__(self):
            super().__init__()
            created.append(self)
            self.urls = []

        def get(self, url, headers=None, timeout=None, **kwargs):
            self.urls.append(url)
            return _FakeImageResponse()

    monkeypatch.setattr(decode_mod.requests, "Session", _RecorderSession)
    monkeypatch.setattr(decode_mod, "use_cookies", lambda: {})
    monkeypatch.setattr(decode_mod, "is_vision_ocr_enabled", lambda: True)
    monkeypatch.setattr(decode_mod, "vision_ocr", lambda image_bytes: "ok")

    result = decode_mod._ocr_image_to_text("https://example.invalid/img.png")

    assert result == "ok"
    assert len(created) == 1
    assert created[0].urls == ["https://example.invalid/img.png"]
