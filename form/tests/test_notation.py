"""표기 규칙(맞춤법·띄어쓰기·이중피동·공문 표기·쉬운 말) — 기안 본문 검사(gian-check)가 쓴다."""

from __future__ import annotations

import json

from form_kit.__main__ import main
from form_kit.notation import load_notation, notation


# ── 표기(맞춤법·띄어쓰기·이중피동·공문 표기·쉬운 말) ───────────────────────────

def _found(lines, official=True):
    return {d["글"]: d for d in notation(lines, load_notation(), official=official)}


def test_notation_catches_common_mistakes():
    got = _found(["참여할수있습니다.", "제출 할 수있음.", "확인이 됬습니다.", "몇일까지 내면 되요.", "자료가 없슴.",
                  "보여지는 결과", "학생을위한 안내", "규정에따라", "역활 분담", "도착할때 연락", "할것을 권함",
                  "13:00시까지", "검토 중에 있습니다.", "금번 행사"])
    assert {"할수있", "할 수있", "됬", "몇일", "되요", "없슴", "보여지", "을위한", "에따라", "역활", "할때",
            "할것", "13:00시", "중에 있습니다", "금번"} <= set(got)
    assert got["보여지"]["정도"] == "고쳐야 함" and got["금번"]["정도"] == "권함"
    assert got["13:00시"]["바르게"] == "예: 14:30"


def test_notation_leaves_correct_text_alone():
    ok = ["참여할 수 있습니다.", "점수 없이 통과", "그때 그것은 이것대로", "학생을 위한 안내", "규정에 따라",
          "이번 행사는 다음 날 열립니다.", "가. 일시: 2027. 3. 5.(금) 14:30", "확인이 됐습니다.", "며칠까지 내면 돼요.",
          "자료가 없음.", "보이는 결과", "갈수록 늘어남", "도착할 때 연락", "할 것을 권함", "교실에 있어 좋다"]
    assert _found(ok) == {}


def test_official_only_rules_skip_letters_to_parents():
    letter = ["상담은 오후 4시 30분까지입니다.", "2027년 3월 5일"]
    assert _found(letter, official=False) == {}
    assert set(_found(letter, official=True)) == {"오후 4시 30분", "2027년 3월 5일"}


def test_same_mistake_counted_once_with_places():
    got = notation(["몇일 뒤", "몇일 전"], load_notation())
    assert len(got) == 1 and got[0]["곳"] == 2


def test_cli_custom_notation_rules(tmp_path, capsys):
    rules = tmp_path / "표기.json"
    rules.write_text(json.dumps({"근거": {}, "규칙": [{"묶음": "학교 말", "정도": "권함", "찾기": "가상교육지원청",
                                                   "바르게": "○○교육지원청", "까닭": "본보기"}]}, ensure_ascii=False),
                     encoding="utf-8")
    body = tmp_path / "본문.txt"
    body.write_text("1. 가상교육지원청 안내입니다.  끝.\n", encoding="utf-8")
    assert main(["gian-check", str(body), "--notation", str(rules)]) in (0, 1)
    out = json.loads(capsys.readouterr().out)
    assert [d["묶음"] for d in out["표기"]] == ["학교 말"]


def test_notation_suggests_plainer_words_for_translated_phrases():
    got = _found(["추가 인력을 필요로 합니다.", "과제를 수행함에 있어 유의합니다.", "늦어질 수 있는 가능성",
                  "발생할 수 있는 가능성", "성공적이라고 할 수 있습니다.", "보다 더 나은 환경"])
    번역투 = [d for d in got.values() if d["묶음"] == "번역투"]
    assert len(번역투) == 5 and {d["정도"] for d in 번역투} == {"권함"} and all(d["근거"] for d in 번역투)
    assert _found(["추가 인력이 필요합니다.", "지난해보다 더 많은 학생", "늦을 가능성이 있습니다.", "참여할 수 있습니다."]) == {}
