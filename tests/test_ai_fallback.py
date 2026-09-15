from api.answer import Tiku


def test_cache_text_is_matched_to_current_option(monkeypatch):
    class StubCache:
        def __init__(self):
            pass

        def get_cache(self, question):
            return " 北京 "

        def add_cache(self, question, answer):
            raise AssertionError("cache hit must not rewrite the cache")

    monkeypatch.setattr("api.answer.CacheDAO", StubCache)

    tiku = Tiku()
    tiku.DISABLE = False
    question = {
        "title": "中国的首都是哪里？",
        "type": "single",
        "options": "A. 上海\nB. 北京\nC. 广州\nD. 深圳",
    }

    assert tiku.query(question) == "B"
