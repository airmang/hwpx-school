"""전년도 문서 갱신 — 합성 문서로 한컴 없이 검사한다."""

from __future__ import annotations

import json

from hwpx.document import HwpxDocument

from form_kit.__main__ import main
from form_kit.renew import renew, survey, weekday_mismatches


def _old(path):
    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph("2026학년도 1학기 학부모 상담 주간 운영 계획")
    doc.add_paragraph("기간: 2026. 3. 23.(월) ~ 2026. 3. 27.(금)")
    t = doc.add_table(2, 2)
    t.set_cell_text(0, 0, "담당")
    t.set_cell_text(0, 1, "교무부 김○○")
    t.set_cell_text(1, 0, "작성일")
    t.set_cell_text(1, 1, "2026. 3. 2.(월)")
    doc.save(path)
    return path


def test_weekday_check():
    assert weekday_mismatches("2027. 3. 15.(월)") == []
    bad = weekday_mismatches("가. 2027. 3. 23.(월) 시작")
    assert bad[0]["맞는요일"] == "화"
    assert weekday_mismatches("2027. 2. 30.(화)")[0]["까닭"] == "없는 날짜"


def test_renew_replaces_everywhere_and_reports(tmp_path):
    src = _old(tmp_path / "작년.hwpx")
    assert survey(src)["해"] == {"2026": 4}
    rules = {"바꾸기": [{"찾기": "2026학년도", "바꿀글": "2027학년도"},
                     {"찾기": r"2026\.(\s*)3\.", "바꿀글": r"2027.\g<1>3.", "정규식": True},
                     {"찾기": "없는 말", "바꿀글": "x"}],
             "옛값": ["2026", "김○○"]}
    out = renew(src, rules, tmp_path / "올해.hwpx")
    assert [d["개수"] for d in out["바꿈"]] == [1, 3, 0]
    assert out["못찾음"] == ["없는 말"]
    assert [x["글"] for x in out["남은옛값"]] == ["김○○"]  # 해는 다 바뀌고 담당 이름이 남았다
    # 해만 바꾸면 요일이 밀린다 — 2027. 3. 23.은 화요일.
    assert {m["맞는요일"] for m in out["요일확인"]} == {"화", "토"}


def test_bad_regex_fails_only_that_rule(tmp_path):
    src = _old(tmp_path / "작년.hwpx")
    out = renew(src, {"바꾸기": [{"찾기": "(", "바꿀글": "", "정규식": True},
                               {"찾기": "2026학년도", "바꿀글": "2027학년도"}]}, tmp_path / "o.hwpx")
    assert not out["ok"] and out["바꿈"][0]["개수"] == 1


def test_cli(tmp_path, capsys):
    src = _old(tmp_path / "작년.hwpx")
    rules = tmp_path / "r.json"
    rules.write_text(json.dumps({"바꾸기": [{"찾기": "2026", "바꿀글": "2027"}]}), encoding="utf-8")
    assert main(["renew", str(src), str(rules), "-o", str(tmp_path / "o.hwpx")]) == 0
    assert json.loads(capsys.readouterr().out)["바꿈"][0]["개수"] == 4
    assert main(["survey", str(src)]) == 0


def test_weekday_check_dates_without_year():
    """일정표처럼 해 없이 적은 날짜도 앞 날짜의 해로 요일을 본다."""
    text = "기간: 2027. 3. 22.(월)\n- 3. 25.(목) 상담\n- 3. 26.(목) 마감\n- 12. 31.(금)\n- 1. 3.(월) 개학"
    bad = weekday_mismatches(text)
    assert [b["글"] for b in bad] == ["3. 26.(목)"]  # 2027. 3. 26.은 금요일, 2028. 1. 3.은 월요일
    assert bad[0]["맞는요일"] == "금" and "짐작" in bad[0]["해"]
    assert weekday_mismatches("3월 25일(수)", year=2027)[0]["맞는요일"] == "목"
    assert weekday_mismatches("2027년 3월 25일(목요일)") == []
    assert weekday_mismatches("3. 25.(목)") == []  # 해를 알 수 없으면 판단하지 않는다


# ── 작년 계획서 → 올해 계획서 ────────────────────────────────────────────

def _plan(path):
    """일정표·예산표·관련 공문·전년도 결과가 든 작년 계획서(합성)."""
    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph("2026학년도 학부모 상담 주간 운영 계획")
    doc.add_paragraph("근거: 2026학년도 학교교육계획(교무기획부-1234, 2026. 2. 20.), 2025. 12. 개정 지침")
    doc.add_paragraph("2025학년도 운영 결과: 참여 412명")
    doc.add_paragraph("기간: 2026. 3. 23.(월) ~ 3. 27.(금), 담당 이은지")
    doc.add_paragraph("예산: 2026년 예산 중 집행")
    s = doc.add_table(3, 2)
    s.set_cell_text(0, 0, "시기")
    s.set_cell_text(0, 1, "내용")
    s.set_cell_text(1, 0, "2026. 3. 6.(금)")
    s.set_cell_text(1, 1, "안내")
    s.set_cell_text(2, 0, "5. 25.(월)")
    s.set_cell_text(2, 1, "만족도 조사")
    b = doc.add_table(4, 3)
    for c, h in enumerate(["항목", "산출 근거", "금액(원)"]):
        b.set_cell_text(0, c, h)
    b.set_cell_text(1, 0, "인쇄비")
    b.set_cell_text(1, 1, "100원 × 600부")
    b.set_cell_text(1, 2, "60,000")
    b.set_cell_text(2, 0, "다과비")
    b.set_cell_text(2, 1, "3,000원 × 150명")
    b.set_cell_text(2, 2, "450,000")
    b.set_cell_text(3, 0, "합계")
    b.set_cell_text(3, 2, "510,000")
    doc.save(path)
    return path


def test_shift_keeps_week_and_weekday():
    import datetime as dt

    from form_kit.renew import _shift
    assert _shift(dt.date(2026, 3, 23), 1) == dt.date(2027, 3, 22)
    assert _shift(dt.date(2026, 1, 2), 1) == dt.date(2027, 1, 1)
    assert _shift(dt.date(2026, 1, 1), 1).year == 2027  # 364일이면 2026. 12. 31. — 한 주 더 간다


def test_propose_draft(tmp_path):
    from form_kit.renew import propose
    d = propose(_plan(tmp_path / "작년.hwpx"))
    assert (d["작년"], d["올해"]) == (2026, 2027)
    rows = {r["찾기"]: r for r in d["바꿀목록"]}
    assert rows["2026학년도"]["바꿀글"] == "2027학년도" and rows["2026학년도"]["곳"] == 2
    assert rows["2025학년도"]["종류"] == "전년도"
    assert rows["2026. 3. 23.(월)"]["바꿀글"] == "2027. 3. 22.(월)"
    assert rows["3. 27.(금)"]["바꿀글"] == "3. 26.(금)"
    assert rows["2026. 3. 6.(금)"]["바꿀글"] == "2027. 3. 5.(금)"
    assert rows["교무기획부-1234"]["바꿀글"] == "교무기획부-○○○○"
    assert rows["2026. 2. 20."]["바꿀글"] == "2027. ○. ○."
    assert rows["2026년"]["바꿀글"] == "2027년"
    # 2026. 5. 25.(월)을 같은 주로 옮기면 2027. 5. 24.(월) — 공휴일이 아니다. 쉬는 날로 알려 주면 표시한다.
    assert "확인" not in rows["5. 25.(월)"]
    d2 = propose(tmp_path / "작년.hwpx", off_days={"2027-05-24": "재량휴업일"})
    held = {r["찾기"]: r for r in d2["바꿀목록"]}["5. 25.(월)"]
    assert "재량휴업일" in held["확인"] and "5. 24.(월)" in held["확인"] and held["바꿀글"] == "5. ○.(○)"
    assert any(k["글"] == "2025. 12." for k in d["그대로둠"])
    assert any(a["무엇"] == "사람" and "담당 이은지" in a["글"] for a in d["물어볼것"])


def test_propose_flags_public_holiday(tmp_path):
    from form_kit.renew import propose
    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph("2026학년도 행사: 2026. 2. 10.(화)")  # 같은 주로 옮기면 2027. 2. 9.(화) = 설날 대체 휴일
    doc.save(tmp_path / "a.hwpx")
    row = propose(tmp_path / "a.hwpx")["바꿀목록"][-1]
    assert row["바꿀글"] == "2027. 2. ○.(○)" and "설날" in row["확인"] and "2027. 2. 9.(화)" in row["확인"]


def test_renew_plan_end_to_end(tmp_path):
    from form_kit import open_form
    from form_kit.renew import propose
    src = _plan(tmp_path / "작년.hwpx")
    rules = propose(src)["규칙"]
    rules["바꾸기"] += [{"찾기": "3,000원 × 150명", "바꿀글": "4,000원 × 150명"},
                      {"찾기": "이은지", "바꿀글": "김하늘"},
                      {"찾기": "안내", "바꿀글": "상담 주간 안내 가정통신문 발송 및 온라인 신청 링크 안내와 신청서 회신"}]
    out = renew(src, rules, tmp_path / "올해.hwpx")
    text = open_form(tmp_path / "올해.hwpx").text.plain(include_tables=True)
    assert "2027학년도 학부모" in text and "2026학년도 운영 결과" in text  # 한꺼번에 — 2025→2026이 다시 2027로 가지 않는다
    assert "2027. 3. 22.(월) ~ 3. 26.(금)" in text and "2025. 12. 개정" in text
    assert out["요일확인"] == [] and out["남은작년해"] == [], out["남은작년해"]
    money = {m["항목"]: m for m in out["예산확인"]}
    assert money["다과비"]["계산금액"] == "600,000" and money["합계"]["계산금액"] == "660,000"
    assert all(m["고침"] for m in out["예산확인"]) and "660,000" in text and "450,000" not in text
    assert out["줄늘어난칸"] and "온라인" in out["줄늘어난칸"][0]["글"]
    check = tmp_path / "올해_확인본.hwpx"
    assert out["확인본"] == str(check) and out["칠한곳"] > 5 and out["못칠한곳"] == 0
    assert open_form(check).text.highlights and not open_form(tmp_path / "올해.hwpx").text.highlights


def test_renew_fixes_weekdays_when_asked(tmp_path):
    src = _old(tmp_path / "작년.hwpx")
    out = renew(src, {"바꾸기": [{"찾기": "2026", "바꿀글": "2027"}], "요일": "맞춤", "기준해": 2027, "확인본": False},
                tmp_path / "o.hwpx")
    assert {d["고친글"] for d in out["요일고침"]} == {"2027. 3. 23.(화)", "2027. 3. 27.(토)", "2027. 3. 2.(화)"}
    assert out["요일확인"] == [] and "확인본" not in out


def test_calc_basis():
    from form_kit.renew import _calc
    assert _calc("4,000원 × 150명") == 600000
    assert _calc("3,000원 × 20명 × 2회") == 120000
    assert _calc("10,000원×5명 + 20,000원") == 70000
    assert _calc("○○원 × ○○회") is None and _calc("일시불 50,000원") is None


def test_aliases_survive_renewal(tmp_path):
    """가명([교사1])도 사람으로 묻고, 숫자를 바꿀 때 가명의 번호는 건드리지 않는다."""
    from form_kit.renew import _calc

    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph("2026학년도 동아리 운영 계획")
    doc.add_paragraph("담임 [교사1]은 [학생1], [학생12], 학생A와 1회 모인다. 담당 홍길동")
    doc.add_paragraph("[첨부 서식12] [학번12] 교사A와 교사AA")
    src = tmp_path / "작년.hwpx"
    doc.save(src)
    ask = {a["무엇"]: a for a in survey(src)["초안"]["물어볼것"]}
    assert ask["사람"]["글"] == ["담당 홍길동", "담임 [교사1]"]
    out = renew(src, {"바꾸기": [{"찾기": "1", "바꿀글": "2"}, {"찾기": "12", "바꿀글": "13"},
                                {"찾기": "교사A", "바꿀글": "교사B"}], "확인본": False},
                tmp_path / "올해.hwpx")
    text = HwpxDocument.open(out["output"]).text.plain()
    assert "담임 [교사1]은 [학생1], [학생12], 학생A와 2회 모인다." in text
    assert "[첨부 서식13] [학번12] 교사B와 교사AA" in text
    assert _calc("[학생1] 4,000원 × 2회") == 8000 and _calc("4,000원 × 2회([학생1])") == 8000
    assert _calc("학생X 4,000원") is None
