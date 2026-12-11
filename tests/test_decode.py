from api.decode import decode_questions_info


def test_question_without_timu_keeps_question_for_fallback_answering():
    html = """
    <form>
      <div class="singleQuesId" data="q1">
        <div class="Zy_TItle">中国的首都是哪里？</div>
        <ul><li aria-label="A. 上海"></li><li aria-label="B. 北京"></li></ul>
      </div>
    </form>
    """

    result = decode_questions_info(html)

    assert result["questions"] == [
        {
            "id": "q1",
            "title": "中国的首都是哪里？",
            "options": "A. 上海\nB. 北京",
            "type": "unknown",
            "answerField": {"answerq1": "", "answertypeq1": ""},
        }
    ]
    assert result["answerwqbid"] == "q1,"
def test_question_with_timu_preserves_existing_question_type_parsing():
    html = """
    <form>
      <input name="workId" value="work-1">
      <div class="singleQuesId" data="q2">
        <div class="TiMu" data="0"></div>
        <div class="Zy_TItle">中国的首都是哪里？</div>
        <ul><li aria-label="A. 上海"></li><li aria-label="B. 北京"></li></ul>
      </div>
    </form>
    """

    result = decode_questions_info(html)

    assert result["workId"] == "work-1"
    assert result["questions"][0]["type"] == "single"
    assert result["questions"][0]["answerField"] == {
        "answerq2": "",
        "answertypeq2": "0",
    }


def test_response_without_form_returns_empty_question_structure():
    result = decode_questions_info("<html><body>登录已失效</body></html>")

    assert result["questions"] == []
    assert result["answerwqbid"] == ""
