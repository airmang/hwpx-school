"""현장체험학습 합성 견본 킷(tests/fixtures/kits/현장체험학습) — 한컴 없이 검사한다."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

from form_kit import fill, load_kit, slots

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "tests" / "fixtures" / "kits" / "현장체험학습"


def _tables(path: Path) -> list[list[list[str]]]:
    doc = HwpxDocument.open(str(path))
    return [[[t.cell_map[r][c].cell.text if t.cell_map[r][c].is_anchor else "" for c in range(t.column_count)]
             for r in range(t.row_count)] for t in doc.tables.with_nested]


def test_kit_has_all_trip_documents():
    assert set(load_kit(KIT)["서식"]) == {"운영계획서", "가정통신문및동의서", "안전점검표", "결과보고서",
                                        "교외체험학습신청서", "교외체험학습결과보고서"}


@pytest.mark.parametrize("form", list(load_kit(KIT)["서식"]))
def test_every_kit_field_reaches_a_cell(form, tmp_path):
    """킷의 칸 이름·자리표시·명단마다 서식에 자리가 있다 — 모두 넣으면 실패도 빈칸도 없다."""
    spec = load_kit(KIT)["서식"][form]
    holders = slots(KIT / spec["파일"])["자리표시"]
    values = {k: f"값-{k}" for k in [*spec["칸"], *holders]}
    people = {m: [{h: f"{h}1" for h in r["머리"]}] for m, r in spec.get("명단", {}).items()}
    out = fill({"서식": form, "값": values, "명단": people}, KIT, tmp_path / "out.hwpx")
    assert out["ok"], out["실패"]
    assert out["빈칸"] == []
    assert "{{" not in HwpxDocument.open(str(tmp_path / "out.hwpx")).text.plain()


def test_plan_schedule_grows_and_unknowns_stay_blank(tmp_path):
    schedule = [{"일자": "", "시간": f"{9 + i}:00", "활동 내용": f"활동{i}"} for i in range(6)]
    out = fill({"서식": "운영계획서", "값": {"체험학습명": "2학년 진로 체험", "일시": ""},
                "명단": {"세부일정": schedule}}, KIT, tmp_path / "plan.hwpx")
    assert out["ok"]
    assert out["명단"]["세부일정"] == {"ok": True, "사람": 6, "늘린행": 2}
    assert "일시" in out["빈칸"] and "소요예산" in out["빈칸"]
    tables = _tables(tmp_path / "plan.hwpx")
    assert tables[0][0] == ["체험학습명", "2학년 진로 체험"]
    assert tables[0][2] == ["일시", ""]
    plan = next(t for t in tables if t[0][0] == "일자")
    assert [row[2] for row in plan[1:]] == [f"활동{i}" for i in range(6)]


def test_letter_keeps_parent_part_for_handwriting(tmp_path):
    """동의서 쪽 학생·보호자 칸은 보호자가 손으로 쓴다 — 채울 칸이 아니고, 고르는 칸은 그대로 남는다."""
    spec = load_kit(KIT)["서식"]["가정통신문및동의서"]
    assert not {"학생성명칸", "보호자성명칸"} & set(spec["칸"])
    fill({"서식": "가정통신문및동의서", "값": {"일시": "값"}}, KIT, tmp_path / "l.hwpx")
    text = HwpxDocument.open(str(tmp_path / "l.hwpx")).text.plain()
    assert "□ 참가함" in text and "□ 동의함" in text


def test_checklist_marks_and_notes(tmp_path):
    out = fill({"서식": "안전점검표", "값": {"점검_사전답사": "○", "점검_사전답사_비고": "답사 1회", "점검_숙박": ""}},
               KIT, tmp_path / "c.hwpx")
    assert out["ok"] and "점검_숙박" in out["빈칸"]
    check = next(t for t in _tables(tmp_path / "c.hwpx") if t[0][0] == "점검 항목")
    assert check[1] == ["사전 답사를 하였다", "○", "답사 1회"]


def test_seed_kit_is_reproducible(tmp_path):
    """씨앗 생성기를 다시 돌리면 저장소의 킷과 같은 바이트가 나온다."""
    runpy.run_path(str(ROOT / "scripts" / "씨앗_현장체험학습.py"), run_name="seed")["main"](str(tmp_path))
    for f in sorted(KIT.iterdir()):
        assert (tmp_path / f.name).read_bytes() == f.read_bytes(), f.name
