"""평가 계획서 — 합성 견본(tests/fixtures/kits/평가계획) 채우기와 점검(form_kit audit)을 한컴 없이 검사한다."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

from form_kit import fill, load_kit
from form_kit.__main__ import main
from form_kit.audit import ERROR, PASS, UNKNOWN, WARN, check, read_standards

KIT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "kits" / "평가계획"
RULES = load_kit(KIT)["서식"]["평가계획서"]["점검"]


def _plan(**over) -> dict:
    """합성 계획 값 — 지필 60(1회 30·2회 30) + 수행 40(실험 20·논술 20)."""
    data = {
        "서식": "평가계획서",
        "값": {"학년도": "2027", "학기": "1", "과목": "과학", "대상학년": "중학교 2학년", "주당시수": "4",
              "담당교사": "김교사", "평가방침": "성취기준에 근거하여 평가함.",
              "성취도산출": "원점수 합으로 성취율을 내어 성취도를 정함.", "미응시자처리": "학업성적관리규정에 따름.",
              "학적변동자처리": "학업성적관리규정에 따름.", "이의신청": "결과 공개 후 정해진 기간에 받음."},
        "명단": {
            "평가영역": [
                {"구분": "지필평가", "평가 영역": "1회고사", "반영 비율": "30", "만점": "100", "평가 시기": "2027. 4. 27.(화)"},
                {"구분": "지필평가", "평가 영역": "2회고사", "반영 비율": "30", "만점": "100", "평가 시기": "7월"},
                {"구분": "수행평가", "평가 영역": "실험 보고서", "반영 비율": "20%", "만점": "20", "평가 시기": "5월"},
                {"구분": "수행평가", "평가 영역": "논술", "반영 비율": "20%", "만점": "20", "평가 시기": "6월"},
            ],
            "성취기준": [
                {"성취기준": "[9과01-01] 성취기준 1", "평가 영역": "1회고사, 실험 보고서", "평가 방법": "선택형·관찰"},
                {"성취기준": "[9과01-02] 성취기준 2", "평가 영역": "2회고사", "평가 방법": "선택형"},
                {"성취기준": "[9과02-01] 성취기준 3", "평가 영역": "논술", "평가 방법": "논술"},
            ],
            "채점기준": [
                {"평가 영역": "실험 보고서", "평가 요소": "가설", "채점 기준": "…", "배점": "10"},
                {"평가 영역": "실험 보고서", "평가 요소": "분석", "채점 기준": "…", "배점": "10"},
                {"평가 영역": "논술", "평가 요소": "논증", "채점 기준": "…", "배점": "20"},
            ],
        },
    }
    for k, v in over.items():
        data[k] = v
    return data


def _verdicts(result: dict, rule: str) -> list[str]:
    return [r["판정"] for r in result["결과"] if r["규칙"] == rule]


def _messages(result: dict, verdict: str) -> str:
    return "\n".join(r["내용"] for r in result["결과"] if r["판정"] == verdict)


def test_every_kit_field_reaches_a_cell(tmp_path):
    spec = load_kit(KIT)["서식"]["평가계획서"]
    out = fill(_plan(), KIT, tmp_path / "out.hwpx")
    assert out["ok"], out["실패"]
    assert out["빈칸"] == []
    assert set(out["채움"]) >= set(spec["칸"])
    assert "{{" not in HwpxDocument.open(str(tmp_path / "out.hwpx")).text.plain()


def test_good_plan_passes(tmp_path):
    fill(_plan(), KIT, tmp_path / "p.hwpx")
    std = tmp_path / "목록.txt"
    std.write_text("[9과01-01] 가 …\n[9과01-02] 나 …\n[9과02-01] 다 …\n", encoding="utf-8")
    res = check(tmp_path / "p.hwpx", RULES, read_standards(std))
    assert res["통과"], res["결과"]
    assert res["요약"][ERROR] == 0 and res["요약"][WARN] == 0 and res["요약"][UNKNOWN] == 0
    total = next(r for r in res["결과"] if r["규칙"] == "반영 비율 합계")
    assert total["값"] == 100


def test_bad_plan_is_caught(tmp_path):
    plan = _plan()
    areas = plan["명단"]["평가영역"]
    areas[3]["반영 비율"] = "15"                       # 합 95
    areas[2]["평가 시기"] = ""                          # 빈 시기
    areas[0]["평가 시기"] = "2027. 4. 27.(수)"          # 실제로는 화요일
    plan["명단"]["성취기준"][1]["평가 영역"] = ""        # 이어지지 않은 성취기준
    plan["명단"]["성취기준"][2]["평가 영역"] = "논술형"  # 표에 없는 이름 → 논술은 외톨이
    plan["명단"]["채점기준"][2]["배점"] = "15"           # 논술 배점 합 15 ≠ 만점 20
    plan["값"]["이의신청"] = ""
    fill(plan, KIT, tmp_path / "p.hwpx")
    res = check(tmp_path / "p.hwpx", RULES, ["[9과01-01]", "[9과01-02]", "[9과02-01]", "[9과02-02]"])
    assert not res["통과"]
    assert _verdicts(res, "반영 비율 합계") == [ERROR]
    errors, warns = _messages(res, ERROR), _messages(res, WARN)
    assert "합이 95입니다" in errors
    assert "[9과01-02]: 어느 평가에도 이어지지 않았습니다" in errors
    assert "빠진 성취기준 1개: [9과02-02]" in errors
    assert "'논술': 더하면 15인데, 대조 표에는 20입니다" in errors
    assert "2027. 4. 27.(수) — 화요일입니다" in errors
    assert "'평가 시기'이(가) 빈 행: 실험 보고서" in warns
    assert "'논술형'은(는) 반영 비율 표에 없는 평가 이름" in warns
    assert "성취기준이 하나도 이어지지 않은 평가: 2회고사, 논술" in warns
    assert "비어 있는 항목: 성적 확인 및 이의 신청" in warns


def test_without_curriculum_list_coverage_is_unknown_not_pass(tmp_path):
    fill(_plan(), KIT, tmp_path / "p.hwpx")
    res = check(tmp_path / "p.hwpx", RULES)
    assert not res["통과"]
    assert "교육과정 성취기준 목록을 받지 않아" in _messages(res, UNKNOWN)


def test_merged_cells_and_stated_total(tmp_path):
    """학교 양식처럼 '구분'이 합친 칸이고 맨 아래 합계 행이 있어도 센다 — 합계 칸이 틀리면 잡는다."""
    doc = HwpxDocument.new()
    t = doc.add_table(5, 3)
    for c, h in enumerate(["구분", "평가 영역", "반영비율(%)"]):
        t.set_cell_text(0, c, h)
    rows = [("정기시험", "1차", "35"), ("", "2차", "35"), ("수행평가", "발표", "30"), ("합계", "", "90")]
    for r, row in enumerate(rows, start=1):
        for c, v in enumerate(row):
            if v:
                t.set_cell_text(r, c, v)
    t.merge_cells(1, 0, 2, 0)
    doc.save(tmp_path / "m.hwpx")
    res = check(tmp_path / "m.hwpx", RULES[:1])
    assert "표의 합계 칸은 90인데, 행을 더하면 100입니다" in _messages(res, ERROR)
    cond = {**RULES[0], "이름": "수행 비율", "조건": {"구분": "수행"}, "최소": 40}
    cond.pop("목표")
    res = check(tmp_path / "m.hwpx", [cond])
    assert "합이 30입니다. 40 이상이어야 합니다" in _messages(res, ERROR)
    cond["조건"] = {"구분": "정기"}
    cond["최소"] = 70
    assert _verdicts(check(tmp_path / "m.hwpx", [cond]), "수행 비율") == [PASS]  # 합친 칸 아래 행도 '정기시험'


def test_missing_table_is_unknown_not_pass(tmp_path):
    doc = HwpxDocument.new()
    doc.add_paragraph("표가 없는 문서")
    doc.save(tmp_path / "e.hwpx")
    res = check(tmp_path / "e.hwpx", RULES[:2] + [{"종류": "없는규칙"}])
    assert [r["판정"] for r in res["결과"]] == [UNKNOWN, UNKNOWN, UNKNOWN]
    assert not res["통과"]


def test_cli_check(tmp_path, capsys):
    fill(_plan(), KIT, tmp_path / "p.hwpx")
    std = tmp_path / "목록.txt"
    std.write_text("[9과01-01]\n[9과01-02]\n[9과02-01]\n", encoding="utf-8")
    assert main(["audit", str(tmp_path / "p.hwpx"), "--kit", str(KIT), "--standards", str(std)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["서식"] == "평가계획서" and out["통과"]
    assert main(["audit", str(tmp_path / "p.hwpx"), "--kit", str(KIT.parent / "학교폭력")]) == 1
    assert json.loads(capsys.readouterr().out)["까닭"] == "점검 규칙이 있는 서식을 모름"


@pytest.mark.parametrize("text,codes", [
    ("[9국01-01] 가\n[10공국1-01-01] 나 [12화작01-02]", ["[9국01-01]", "[10공국1-01-01]", "[12화작01-02]"]),
    ("[9국01-01] [9국01-01]", ["[9국01-01]"]),
])
def test_read_standards_pulls_codes_from_any_text(tmp_path, text, codes):
    p = tmp_path / "s.txt"
    p.write_text(text, encoding="utf-8")
    assert read_standards(p) == codes


def test_seed_kit_is_reproducible(tmp_path):
    import runpy

    script = Path(__file__).resolve().parents[1] / "scripts" / "씨앗_평가계획.py"
    runpy.run_path(str(script), run_name="seed")["main"](str(tmp_path))
    for f in sorted(KIT.iterdir()):
        assert (tmp_path / f.name).read_bytes() == f.read_bytes(), f.name
