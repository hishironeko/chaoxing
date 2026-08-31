import requests

from api.base import Account, Chaoxing


class _FakeResp:
    def json(self):
        return {"status": True}


class _FakeLoginSession(requests.Session):
    """登录请求打桩：不访问网络，直接成功并给自己带上登录 cookie"""

    def post(self, url, headers=None, data=None, **kwargs):
        self.cookies.set("_uid", "42")
        self.cookies.set("fid", "77")
        return _FakeResp()


def test_each_chaoxing_instance_owns_independent_session():
    a = Chaoxing(account=Account("13800000001", "x"))
    b = Chaoxing(account=Account("13800000002", "x"))

    assert a.session is not b.session
    a.session.cookies.set("_uid", "1")
    assert b.session.cookies.get("_uid") is None


def test_login_injects_cookies_into_instance_session(monkeypatch):
    monkeypatch.setattr("api.base.requests.Session", _FakeLoginSession)
    saved = []
    monkeypatch.setattr("api.base.save_cookies", lambda s: saved.append(s))

    cx = Chaoxing(account=Account("13800000003", "x"), persist_cookies=False)
    result = cx.login(login_with_cookies=False)

    assert result["status"] is True
    assert cx.session.cookies.get("_uid") == "42"
    assert cx.session.cookies.get("fid") == "77"


def test_login_skips_cookie_file_when_persist_disabled(monkeypatch):
    monkeypatch.setattr("api.base.requests.Session", _FakeLoginSession)
    saved = []
    monkeypatch.setattr("api.base.save_cookies", lambda s: saved.append(s))

    cx = Chaoxing(account=Account("13800000004", "x"), persist_cookies=False)
    cx.login(login_with_cookies=False)

    assert saved == []


def test_login_writes_cookie_file_by_default(monkeypatch):
    monkeypatch.setattr("api.base.requests.Session", _FakeLoginSession)
    saved = []
    monkeypatch.setattr("api.base.save_cookies", lambda s: saved.append(s))

    cx = Chaoxing(account=Account("13800000005", "x"))
    cx.login(login_with_cookies=False)

    assert len(saved) == 1


def test_live_uses_injected_session():
    from api.live import Live

    class _FakeSession:
        def __init__(self):
            self.urls = []

        def get(self, url, headers=None, timeout=None):
            self.urls.append(url)

            class _R:
                text = "@success"

                def raise_for_status(self):
                    pass

            return _R()

    fake = _FakeSession()
    live = Live(
        attachment={"property": {"streamName": "sn", "vdoid": "v"}},
        defaults={"userid": "1"},
        course_id="c1",
        session=fake,
    )

    assert live.do_finish() is True
    assert len(fake.urls) == 1
    assert "saveTimePc" in fake.urls[0]
