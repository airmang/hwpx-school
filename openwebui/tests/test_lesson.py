"""수업 원고의 항목·배점 확인. 네트워크와 조판 엔진 없이 돈다."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lesson import LessonRequest  # noqa: E402


def as_json(data):
    return json.dumps(data, ensure_ascii=False)


def worksheet():
    return {
        "제목": "물의 상태",
        "학년": "4학년",
        "활동": [
            {"유형": name, "문구": text}
            for name, text in [
                ("소제목", "어떻게 다를까?"),
                ("설명", "경험을 떠올려 봅시다."),
                ("빈칸", "얼음은 ___이고 물은 ___이다."),
                ("비교표", "얼음|물"),
                ("답칸", "예를 적어 보세요."),
            ]
        ],
    }


def quiz():
    return {
        "제목": "단위",
        "문항": [
            {"발문": "1시간은 몇 분입니까?", "배점": 3, "정답": "60분"},
            {"발문": "1분은 몇 초입니까?", "배점": 2, "정답": "60초"},
        ],
    }


def test_teacher_supplied_counts_are_checked():
    req = LessonRequest("학습지")
    data = as_json(worksheet())
    result = req.markdown(data, activity_counts=(2, 1, 1))
    assert result == req.markdown(data)
    assert result.count("[[10]]") == 2 and ":::답칸" in result and ":::비교표" in result
    assert "grade: 4학년" in result
    assert "실험" in req.prompt("실험으로 시작")
    for altered in [(3, 1, 1), (2, 0, 1), (2, 1, 0), (2, 1, True), (2, -1, 1), (2, 1)]:
        with pytest.raises(ValueError):
            req.markdown(data, activity_counts=altered)
    with pytest.raises(ValueError):
        req.markdown(data, points=(3, 2))


def test_check_order_not_just_total():
    req = LessonRequest("수행평가_문제지")
    reply = as_json(quiz())
    md = req.markdown(reply, points=(3, 2))
    assert md == req.markdown(reply)
    assert "total: 5" in md and "score: 5점" in md and md.count(":::정답") == 2
    assert ":::정답\n60분\n:::" in md
    for altered in [(2, 3), (5,), (3, 2, 1), (), (True, 2), (3, 2.0)]:
        with pytest.raises(ValueError):
            req.markdown(reply, points=altered)
    with pytest.raises(ValueError):
        req.markdown(reply, activity_counts=(1, 0, 2))


@pytest.mark.parametrize(
    "value",
    [
        "# 제목",
        "---",
        ":::정답",
        "둘\n로",
        "![](a.png)",
        "https://a",
        "[[20]]",
        "\x00",
        "\ud800",
        "",
        "{총 3점}",
    ],
)
def test_plain_text_only(value):
    data = quiz()
    data["문항"][0]["발문"] = value
    with pytest.raises(ValueError):
        LessonRequest("수행평가_문제지").markdown(as_json(data))


@pytest.mark.parametrize("value", [True, "4", -1, 0, 2.5, None])
def test_bad_scores(value):
    data = quiz()
    data["문항"][0]["배점"] = value
    with pytest.raises(ValueError):
        LessonRequest("수행평가_문제지").markdown(as_json(data))


@pytest.mark.parametrize(
    "value", ["[]", "{}", '{"제목":"a","제목":"b","문항":[]}', "not json"]
)
def test_reject_malformed_data(value):
    with pytest.raises(ValueError):
        LessonRequest("수행평가_문제지").markdown(value)


@pytest.mark.parametrize(
    "kind, text",
    [
        ("빈칸", "답 없음"),
        ("비교표", "물"),
        ("비교표", "물|물"),
        ("답칸", '"제목"'),
        ("실행", "도구"),
    ],
)
def test_activity_constraints(kind, text):
    data = worksheet()
    data["활동"] = [{"유형": kind, "문구": text}]
    with pytest.raises(ValueError):
        LessonRequest("학습지").markdown(as_json(data))


@pytest.mark.parametrize(
    "kind,text",
    [
        ("설명", "낱말 ___"),
        ("빈칸", "예시 ___ 과 __"),
        ("설명", "교과서: 32쪽"),
    ],
)
def test_implicit_worksheet_fields(kind, text):
    payload = worksheet()
    payload["활동"][1] = {"유형": kind, "문구": text}
    with pytest.raises(ValueError):
        LessonRequest("학습지").markdown(as_json(payload), activity_counts=(2, 1, 1))
