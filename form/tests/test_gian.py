"""에듀파인 기안 본문 — 공문서 작성 규칙(항목 기호·2타 들여쓰기·붙임·끝 표시·날짜·시각·금액)."""

from __future__ import annotations

import json

from hwpx.document import HwpxDocument

from form_kit.__main__ import main
from form_kit.gian import compose, won_words

DATA = {
    "제목": "2학년 현장체험학습 실시 계획",
    "본문": [
        "관련: ○○중학교-1234(2027. 3. 2.)",
        {"글": "2학년 현장체험학습을 다음과 같이 실시하고자 합니다.", "아래": [
            "일시: 2027년 4월 15일(목) 오전 9시 ~ 오후 4시 30분",
            "장소: ○○과학관",
            {"글": "경비: 1인당 12500원", "아래": ["교통비: 8000원", "입장료: 4500원"]},
        ]},
    ],
    "붙임": ["현장체험학습 운영 계획서 1부", "가정통신문 1부"],
}


def test_items_indent_attachments_and_end_mark():
    lines, notes = compose(DATA)
    assert lines == [
        "1. 관련: ○○중학교-1234(2027. 3. 2.)",
        "2. 2학년 현장체험학습을 다음과 같이 실시하고자 합니다.",
        "  가. 일시: 2027. 4. 15.(목) 09:00 ~ 16:30",
        "  나. 장소: ○○과학관",
        "  다. 경비: 1인당 금12,500원(금일만이천오백원)",
        "    1) 교통비: 금8,000원(금팔천원)",
        "    2) 입장료: 금4,500원(금사천오백원)",
        "붙임  1. 현장체험학습 운영 계획서 1부.",
        "      2. 가정통신문 1부.  끝.",
    ]
    assert any("○○" in n for n in notes)


def test_single_item_has_no_number_and_end_mark_follows_text():
    lines, _ = compose({"본문": ["교직원 연수를 붙임과 같이 실시하고자 합니다."], "붙임": ["연수 계획 1부"]})
    assert lines == ["교직원 연수를 붙임과 같이 실시하고자 합니다.", "붙임  연수 계획 1부.  끝."]
    lines, _ = compose({"본문": ["a", "b"]})
    assert lines[-1] == "2. b  끝."


def test_wrong_weekday_and_missing_count_are_flagged_not_changed():
    lines, notes = compose({"본문": ["일시: 2027. 4. 15.(금)"], "붙임": ["계획서"]})
    assert lines[0] == "일시: 2027. 4. 15.(금)"
    assert any("목요일" in n for n in notes) and any("수량" in n for n in notes)


def test_won_words():
    assert won_words(113560) == "일십일만삼천오백육십"
    assert won_words(1_000_000) == "일백만"
    assert won_words(250_000_000) == "이억오천만"


def test_cli_writes_text_and_hwpx(tmp_path, capsys):
    data = tmp_path / "기안.json"
    data.write_text(json.dumps(DATA, ensure_ascii=False), encoding="utf-8")
    assert main(["gian", str(data), "-o", str(tmp_path / "out")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["글파일"].endswith("기안_2학년_현장체험학습_실시_계획.txt")
    text = (tmp_path / "out" / "기안_2학년_현장체험학습_실시_계획.txt").read_text(encoding="utf-8")
    assert text.endswith("가정통신문 1부.  끝.\n")
    doc = HwpxDocument.open(out["한글파일"])
    assert [p.text for p in doc.paragraphs if p.text][-1] == "      2. 가정통신문 1부.  끝."
