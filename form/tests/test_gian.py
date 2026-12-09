"""에듀파인 기안 공문 — 기안기에 붙여 넣을 글(항목 기호·2칸 들여쓰기·붙임·끝 표시·날짜·시각·금액), 검사, 작년 공문 읽기."""

from __future__ import annotations

import io
import json
import sys
import zipfile

from hwpx.document import HwpxDocument

from form_kit.__main__ import main
from form_kit.gian import check, compose, label, parse, read, won_words
from form_kit.notation import load_notation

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

GOOD = [
    "1. 관련: ○○중학교-1234(2027. 3. 2.)",
    "2. 2학년 현장체험학습을 다음과 같이 실시하고자 합니다.",
    "  가. 일시: 2027. 4. 15.(목) 09:00~16:30",
    "  나. 장소: ○○과학관",
    "  다. 경비: 1인당 금12,500원(금일만이천오백원)",
    "    1) 교통비: 금8,000원(금팔천원)",
    "    2) 입장료: 금4,500원(금사천오백원)",
    "붙임  1. 현장체험학습 운영 계획서 1부.",
    "      2. 가정통신문 1부.  끝.",
]


def test_items_indent_attachments_and_end_mark():
    lines, notes = compose(DATA)
    assert lines == GOOD
    assert any("○○" in n for n in notes)


def test_single_item_has_no_number_and_end_mark_follows_text():
    lines, _ = compose({"본문": ["교직원 연수를 붙임과 같이 실시하고자 합니다."], "붙임": ["연수 계획 1부"]})
    assert lines == ["교직원 연수를 붙임과 같이 실시하고자 합니다.", "붙임  연수 계획 1부.  끝."]
    lines, _ = compose({"본문": ["a", "b"]})
    assert lines[-1] == "2. b  끝."


def test_hangul_labels_go_on_after_ha():
    assert [label(1, i) for i in range(13, 17)] == ["하.", "거.", "너.", "더."]
    assert label(3, 14) == "거)" and label(5, 0) == "(가)" and label(6, 1) == "②" and label(7, 0) == "㉮"


def test_wrong_weekday_and_missing_count_are_flagged_not_changed():
    lines, notes = compose({"본문": ["일시: 2027. 4. 15.(금)"], "붙임": ["계획서"]})
    assert lines[0] == "일시: 2027. 4. 15.(금)"
    assert any("목요일" in n for n in notes) and any("수량" in n for n in notes)


def test_weekdays_fixed_when_renewing_last_years_letter():
    lines, notes = compose({"요일": "맞춤", "본문": ["기간: 2027. 1. 4.(일)~1. 29.(목)"]})
    assert lines[0] == "기간: 2027. 1. 4.(월)~1. 29.(금)  끝."
    assert sum("요일 고침" in n for n in notes) == 2


def test_won_words():
    assert won_words(113560) == "일십일만삼천오백육십"
    assert won_words(1_000_000) == "일백만"
    assert won_words(250_000_000) == "이억오천만"


def test_check_passes_composed_text():
    r = check("\n".join(GOOD), load_notation())
    assert r["ok"] and r["형식"] == []
    assert check("교직원 연수를 실시하고자 합니다.\n붙임  연수 계획 1부.  끝.")["ok"]


def test_check_finds_every_planted_mistake():
    bad = "\n".join([
        "1. 관련: 2026-12-01",                                   # 날짜 꼴
        "3. 방과후를 운영하고자 합니다.",                             # 번호 건너뜀
        "   가. 일시 : 2026년 12월 8일(수) 오후 2시 ~ 4시",          # 3칸·날짜·시각·쌍점·물결표
        "  다. 예산: 113560원",                                  # 가나다 차례·금액 한글
        "  라.예산: 금113,560원(금일십일만삼천원)",                  # 기호 뒤 공백·한글 금액 틀림
        "  마. 기간: 2026. 12. 8.(수)",                          # 요일
        "",                                                     # 빈 줄
        "붙임 계획서 1부.",                                       # 붙임 뒤 공백
        "끝.",                                                  # 끝 표시
    ])
    msgs = " ".join(p["까닭"] for p in check(bad)["형식"])
    for want in ["마침표 뒤를 한 칸", "'2.'여야", "3칸", "마침표로 씁니다", "24시각제", "쌍점", "물결표",
                 "'나.'여야", "한글을 함께", "공백 1칸", "금액 한글이 틀렸습니다", "(화)입니다", "빈 줄",
                 "붙임 뒤 공백 2칸", "공백 2칸과 '끝.'"]:
        assert want in msgs, want


def test_check_reports_notation_rules():
    r = check("회의를 하였슴.  끝.", load_notation())
    assert any(w["바르게"].startswith("있음") or "하였음" in w["바르게"] for w in r["표기"])


PASTED = """수신  수신자 참조
(경유)
제목  2026학년도 겨울방학 방과후학교 운영 계획
1. 관련: ○○교육지원청 ○○과-1234(2026. 12. 1.)
2. 2026학년도 겨울방학 방과후학교를 다음과
같이 운영하고자 합니다.
　가. 기간: 2027. 1. 4.(월)~1. 29.(금)
\t나. 예산: 금1,200,000원(금일백이십만원)
\t\t1) 강사비: 금1,000,000원(금일백만원)
붙임  1. 운영 계획서 1부.
      2. 학생 명단 1부.  끝.
○○중학교장
기안자 교사 ○○○ 교감 ○○○
시행 ○○중학교-123 (2026. 12. 5.)"""


def test_parse_pasted_screen_text_by_marker_not_indent():
    d = parse(PASTED)
    assert d["제목"] == "2026학년도 겨울방학 방과후학교 운영 계획"
    assert d["붙임"] == ["운영 계획서 1부", "학생 명단 1부"]
    assert d["본문"][1]["글"] == "2026학년도 겨울방학 방과후학교를 다음과 같이 운영하고자 합니다."
    assert d["본문"][1]["아래"][1]["아래"] == [{"글": "강사비: 금1,000,000원(금일백만원)"}]
    lines, _ = compose(d)
    assert lines[-1] == "      2. 학생 명단 1부.  끝." and check("\n".join(lines))["ok"]


def test_read_finds_what_to_change():
    d = read(text=PASTED)
    assert d["ok"] and d["바꿀거리"]["해"] == {"2026": 3, "2027": 1}
    assert "2027. 1. 4.(월)" in d["바꿀거리"]["날짜"] and "금1,200,000원" in d["바꿀거리"]["금액"]


def test_read_saved_files(tmp_path):
    body = PASTED.split("\n")
    doc = HwpxDocument.new()
    for ln in body:
        doc.add_paragraph(ln)
    doc.save(str(tmp_path / "작년.hwpx"))
    (tmp_path / "작년.txt").write_bytes(PASTED.encode("cp949", "ignore"))
    ns = 'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" ' \
         'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
    paras = "".join(f"<text:p>{ln.replace('  ', '<text:s text:c=\"2\"/>')}</text:p>" for ln in body)
    with zipfile.ZipFile(tmp_path / "작년.odt", "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        z.writestr("content.xml", f'<office:document-content {ns}><office:body><office:text>{paras}'
                                  "</office:text></office:body></office:document-content>")
    (tmp_path / "작년.html").write_text("<html><meta charset=utf-8><body>" + "".join(f"<p>{ln}</p>" for ln in body)
                                       + "</body></html>", encoding="utf-8")
    for name in ["작년.hwpx", "작년.txt", "작년.odt", "작년.html"]:
        d = read(tmp_path / name)
        assert d["ok"] and d["붙임"] == ["운영 계획서 1부", "학생 명단 1부"], name
        assert len(d["본문"]) == 2, name


def test_cli_writes_text_only_and_lists_changes(tmp_path, capsys):
    data = tmp_path / "기안.json"
    data.write_text(json.dumps(DATA, ensure_ascii=False), encoding="utf-8")
    old = tmp_path / "작년.json"
    old.write_text(json.dumps({**DATA, "본문": DATA["본문"][:1] + ["작년 글"]}, ensure_ascii=False), encoding="utf-8")
    assert main(["gian", str(data), "-o", str(tmp_path / "out"), "--before", str(old)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["글파일"].endswith("기안_2학년_현장체험학습_실시_계획.txt") and "한글파일" not in out
    assert out["본문"].split("\n") == GOOD and out["검사"]["ok"]
    assert any(c["곳"] == "본문" and "작년 글" in c["전"] for c in out["바뀐곳"])
    assert not list((tmp_path / "out").glob("*.hwpx"))
    txt = tmp_path / "out" / "a.txt"
    txt.write_text("1. a\n3. b  끝.\n", encoding="utf-8")
    assert main(["gian-check", str(txt)]) == 1
    assert "'2.'여야" in capsys.readouterr().out


def test_cli_reads_pasted_text_from_stdin(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(PASTED.encode("utf-8")), encoding="utf-8"))
    assert main(["gian-read", "-"]) == 0
    assert json.loads(capsys.readouterr().out)["제목"].startswith("2026학년도")


def test_skill_examples_pass_the_checker():
    """skills/gian의 보기 본문과 공문 뼈대가 검사를 통과한다 — 스킬 문서와 엔진이 같은 규칙을 말한다."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "skills" / "gian"
    blocks = []
    for md in root.glob("*.md"):
        for b in md.read_text(encoding="utf-8").split("```")[1::2]:
            b = b.removeprefix("json").strip("\n") if b.startswith("json") else b.strip("\n")
            if b and not b.lstrip().startswith("{") and "끝." in b:
                blocks.append((md.name, b))
    assert len(blocks) >= 6
    for name, b in blocks:
        r = check(b)
        assert r["ok"], (name, b, r["형식"])
