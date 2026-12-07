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
