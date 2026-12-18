"""두 문서 맞춰 보기·공문 읽기 — 합성 견본(kits/문서대조)으로 한컴 없이 검사한다."""

from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit.__main__ import main
from form_kit.compare import compare, load_rules, read_facts

KIT = Path(__file__).resolve().parents[1] / "kits" / "문서대조"
PLAN, RESULT, LETTER = KIT / "견본_계획서.hwpx", KIT / "견본_결과보고서.hwpx", KIT / "견본_공문.hwpx"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_seed_samples_are_reproducible(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "씨앗_문서대조.py"
    runpy.run_path(str(script), run_name="seed")["main"](str(tmp_path))
    for f in (PLAN, RESULT, LETTER):
        assert (tmp_path / f.name).read_bytes() == f.read_bytes()


def test_plan_vs_result_finds_planted_mismatches():
    before = (_sha(PLAN), _sha(RESULT))
    out = compare(PLAN, RESULT)
    assert (_sha(PLAN), _sha(RESULT)) == before  # 읽기만 한다
    assert out["센것"] == {"어긋남": 5, "한쪽에만": 1, "이름": 1, "맞음": 2}
    by = {(m["종류"], m["이름표"]): m for m in out["어긋남"]}
    assert by[("날짜", "기간 / 운영 기간")]["나"] == ["2027. 7. 22.(목)", "2027. 7. 24.(토)"]
    assert "30명" in by[("인원", "대상 / 참가 인원")]["가"] and "28명" in by[("인원", "대상 / 참가 인원")]["나"]
    assert by[("금액", "소요 예산 / 집행액")]["나"] == ["1,450,000원"]
    assert ("금액", "재료비 · 금액 / 재료비 · 집행액") in by and ("금액", "계 · 금액 / 계 · 집행액") in by
    assert out["한쪽에만"] == [{"종류": "날짜", "값": "2027. 7. 30.(금)", "있는쪽": "나", "이름표": "작성일",
                            "앞뒤": "본문: 작성일: 2027. 7. 30."}]
    assert out["이름"][0]["까닭"].startswith("3번째 글자만 다름")
    assert "박마바" not in json.dumps(out, ensure_ascii=False)  # 이름은 가려서만
    assert compare(PLAN, RESULT, show_names=True)["이름"][0]["나"] == "박마버"


def test_same_document_has_nothing():
    out = compare(PLAN, PLAN)
    assert out["어긋남"] == [] and out["한쪽에만"] == [] and out["이름"] == []
    assert out["센것"]["맞음"] >= 5


def test_money_forms_and_thousand_unit_table():
    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph("1. 예산: 150만 원")
    doc.add_paragraph("2. 사업비: 1억 2,000만원")
    doc.add_paragraph("(단위: 천원)")
    t = doc.add_table(2, 2)
    for c, v in enumerate(["항목", "금액"]):
        t.set_cell_text(0, c, v)
    t.set_cell_text(1, 0, "강사료")
    t.set_cell_text(1, 1, "1,500")
    facts, _ = read_facts(doc, load_rules())
    got = {(f.label, f.value) for f in facts if f.kind == "금액"}
    assert got == {("금액", 1_500_000), ("금액", 120_000_000), ("강사료 · 금액", 1_500_000)}


def test_short_dates_take_preceding_year_and_item_markers_are_not_dates():
    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph("1. 2. 기간: 2027년 3월 2일 ~ 3월 5일")
    doc.add_paragraph("3. 일시: 4. 1.(목)")
    facts, _ = read_facts(doc, load_rules())
    assert [f.value for f in facts if f.kind == "날짜"] == [(2027, 3, 2), (2027, 3, 5), (2027, 4, 1)]


def test_cli(capsys):
    assert main(["compare", str(PLAN), str(RESULT)]) == 0
    assert json.loads(capsys.readouterr().out)["센것"]["어긋남"] == 5
    assert main(["compare", "없는.hwpx", str(RESULT)]) == 1


def _people(path, names, teacher, fee):
    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph(f"인솔: {teacher} 교사")
    t = doc.add_table(len(names) + 1, 2)
    for c, v in enumerate(["성명", "금액"]):
        t.set_cell_text(0, c, v)
    for r, n in enumerate(names, 1):
        t.set_cell_text(r, 0, n)
        t.set_cell_text(r, 1, fee.get(n, "5,000"))
    doc.save(path)
    return path


def test_aliases_are_read_as_names(tmp_path):
    """가명([학생1]·학생A)도 이름으로 맞춰 본다 — 가리지 않고 그대로 보이고, 번호만 다른 것을 오타로 보지 않는다."""
    a = _people(tmp_path / "가.hwpx", ["[학생1]", "[학생2]", "학생A", "학생O", "[홍길동1]"], "[교사1]", {})
    b = _people(tmp_path / "나.hwpx", ["[학생1]", "[학생3]", "학생A", "학생O", "[홍길동1]"], "[교사2]", {"[학생1]": "7,000"})
    out = compare(a, b)
    assert "홍길동" not in json.dumps(out, ensure_ascii=False)  # 역할 말로 시작하지 않는 대괄호 글은 가명이 아니다
    assert {(n.get("가"), n.get("나"), n["까닭"]) for n in out["이름"]} == {
        ("[학생2]", None, "다른 문서에 없는 이름"), (None, "[학생3]", "다른 문서에 없는 이름"),
        ("[교사1]", None, "다른 문서에 없는 이름"), (None, "[교사2]", "다른 문서에 없는 이름")}
    # 가명이 행 이름표로 남아 누구의 금액이 다른지 짚는다. 가명의 번호는 숫자로 세지 않는다.
    assert [(m["이름표"], m["가"], m["나"]) for m in out["어긋남"]] == [("[학생1] · 금액", ["5,000원"], ["7,000원"])]
    assert out["한쪽에만"] == []
    # 직함이 앞에 와도('교사 홍길동'을 가명으로 바꾼 꼴) 가명을 읽는다
    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph("인솔: 교사 교사A, 교사 [교사2]가 맡는다.")
    assert [n["이름"] for n in read_facts(doc, load_rules())[1]] == ["교사A", "[교사2]"]
