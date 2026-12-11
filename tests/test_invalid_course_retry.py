import api.base as base_module
from api.answer import Tiku
from api.base import Chaoxing, StudyResult


class InvalidCourseResponse:
    status_code = 200
    text = "<form></form>"

    def json(self):
        return {"status": False, "msg": "无效的课程！"}


class InvalidCourseSession:
    def __init__(self):
        self.get_calls = 0
        self.get_params = []
        self.post_calls = 0

    def get(self, *args, **kwargs):
        self.get_calls += 1
        self.get_params.append(kwargs.get("params", {}))
        return InvalidCourseResponse()

    def post(self, *args, **kwargs):
        self.post_calls += 1
        return InvalidCourseResponse()


def test_invalid_course_refreshes_retries_once_then_skips(monkeypatch):
    monkeypatch.setattr(
        base_module,
        "decode_questions_info",
        lambda _: {
            "questions": [
                {
                    "id": "q1",
                    "title": "题目",
                    "type": "single",
                    "options": "A. 是\nB. 否",
                    "answerField": {"answerq1": "", "answertypeq1": "0"},
                }
            ],
            "pyFlag": "",
        },
    )
    tiku = Tiku()
    tiku.DISABLE = False
    tiku.SUBMIT = True
    tiku.COVER_RATE = 1
    tiku.query = lambda _: "A"
    session = InvalidCourseSession()
    chaoxing = Chaoxing(tiku=tiku, session=session)
    refreshes = []

    def refresh_courses():
        refreshes.append(True)
        return [{"courseId": "1", "clazzId": "new-class", "cpi": "new-cpi"}]

    chaoxing.get_course_list = refresh_courses

    retry_flags = []
    original_study_work = Chaoxing.study_work

    def track_retry(self, *args, **kwargs):
        retry_flags.append(kwargs.get("_invalid_course_retry", False))
        return original_study_work(self, *args, **kwargs)

    monkeypatch.setattr(Chaoxing, "study_work", track_retry)

    job_info = {"knowledgeid": "3", "ktoken": "token", "cpi": "old-cpi"}
    result = chaoxing.study_work(
        {"courseId": "1", "clazzId": "2", "cpi": "old-cpi"},
        {"jobid": "work-1", "enc": "enc"},
        job_info,
    )

    assert result is StudyResult.SKIPPED
    assert session.post_calls == 2
    assert session.get_calls == 2
    assert session.get_params[0]["cpi"] == "old-cpi"
    assert session.get_params[1]["cpi"] == "new-cpi"
    assert session.get_params[1]["clazzId"] == "new-class"
    assert len(refreshes) == 1
    assert retry_flags == [False, True]
    assert "_invalid_course_retry" not in job_info


def test_invalid_course_retry_does_not_swallow_unexpected_errors(monkeypatch):
    monkeypatch.setattr(
        base_module,
        "decode_questions_info",
        lambda _: {
            "questions": [
                {
                    "id": "q1",
                    "title": "题目",
                    "type": "single",
                    "options": "A. 是\nB. 否",
                    "answerField": {"answerq1": "", "answertypeq1": "0"},
                }
            ],
            "pyFlag": "",
        },
    )

    class ExplodingRetrySession(InvalidCourseSession):
        def post(self, *args, **kwargs):
            self.post_calls += 1
            if self.post_calls == 1:
                return InvalidCourseResponse()
            raise RuntimeError("unexpected retry failure")

    tiku = Tiku()
    tiku.DISABLE = False
    tiku.SUBMIT = True
    tiku.COVER_RATE = 1
    tiku.query = lambda _: "A"
    chaoxing = Chaoxing(tiku=tiku, session=ExplodingRetrySession())
    chaoxing.get_course_list = lambda: [
        {"courseId": "1", "clazzId": "new-class", "cpi": "new-cpi"}
    ]

    import pytest

    with pytest.raises(RuntimeError, match="unexpected retry failure"):
        chaoxing.study_work(
            {"courseId": "1", "clazzId": "2", "cpi": "old-cpi"},
            {"jobid": "work-1", "enc": "enc"},
            {"knowledgeid": "3", "ktoken": "token", "cpi": "old-cpi"},
        )


def test_process_chapter_continues_after_skipped_task_without_marking_complete(monkeypatch):
    import main

    processed = []
    completed = []
    skipped = []

    class RateLimiter:
        def limit_rate(self, **kwargs):
            pass

    class FakeChaoxing:
        rate_limiter = RateLimiter()

        def get_job_list(self, course, point):
            return [{"jobid": "skipped"}, {"jobid": "next"}], {}

    def process_job(_chaoxing, _course, job, _job_info, _speed, **kwargs):
        processed.append(job["jobid"])
        return (
            StudyResult.SKIPPED
            if job["jobid"] == "skipped"
            else StudyResult.SUCCESS
        )

    monkeypatch.setattr(main, "process_job", process_job)

    result = main.process_chapter(
        FakeChaoxing(),
        {"title": "课程"},
        {"title": "章节", "id": "chapter-1", "has_finished": False},
        1.0,
        {
            "chapter_done_callback": lambda *_: completed.append(True),
            "task_skipped_callback": lambda *_: skipped.append(True),
        },
    )

    assert result is main.ChapterResult.SUCCESS
    assert sorted(processed) == ["next", "skipped"]
    assert completed == []
    assert skipped == [True]
