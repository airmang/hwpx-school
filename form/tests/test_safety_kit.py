"""안전·중대재해 예방 엔진 시험용 합성 서식(tests/fixtures/kits/안전보건) — 칸마다 길이 닿고, 명단이 늘고, 생성기가 같은 바이트를 낸다."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

from form_kit import fill, load_kit, slots

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "tests" / "fixtures" / "kits" / "안전보건"  # 엔진 시험용 합성 서식


def _tables(path: Path) -> list[list[list[str]]]:
    doc = HwpxDocument.open(str(path))
    return [[[t.cell_map[r][c].cell.text if t.cell_map[r][c].is_anchor else "" for c in range(t.column_count)]
             for r in range(t.row_count)] for t in doc.tables.with_nested]


@pytest.mark.parametrize("form", list(load_kit(KIT)["서식"]))
def test_every_kit_field_reaches_a_cell(form, tmp_path):
    spec = load_kit(KIT)["서식"][form]
    holders = slots(KIT / spec["파일"])["자리표시"]
    values = {k: f"값-{k}" for k in [*spec["칸"], *holders]}
    people = {m: [{h: f"{h}1" for h in r["머리"]}] for m, r in spec.get("명단", {}).items()}
    out = fill({"서식": form, "값": values, "명단": people}, KIT, tmp_path / "out.hwpx")
    assert out["ok"], out["실패"]
    assert out["빈칸"] == []
    assert "{{" not in HwpxDocument.open(str(tmp_path / "out.hwpx")).text.plain()


def test_checklist_grows_and_unknown_stays_blank(tmp_path):
    items = [{"번호": str(i + 1), "점검 항목": f"항목{i + 1}", "점검 결과": "양호"} for i in range(13)]
    out = fill({"서식": "안전점검표", "값": {"점검일시": "2027. 3. 3.(수) 10:00", "점검자": ""},
                "명단": {"점검내용": items}}, KIT, tmp_path / "out.hwpx")
    assert out["ok"]
    assert out["명단"]["점검내용"] == {"ok": True, "사람": 13, "늘린행": 3}
    assert "점검자" in out["빈칸"] and "확인자" in out["빈칸"]
    tables = _tables(tmp_path / "out.hwpx")
    assert tables[0][1] == ["점검 일시", "2027. 3. 3.(수) 10:00"]
    check = next(t for t in tables if t[0][0] == "번호")
    assert [r[1] for r in check[1:]] == [f"항목{i + 1}" for i in range(13)]
    assert all(r[3] == "" for r in check[1:])  # 조치 사항은 말하지 않아 비어 있다


def test_risk_rows_keep_column_order(tmp_path):
    row = {"작업 내용": "외벽 도장", "유해·위험 요인": "고소 작업 중 떨어짐", "현재 안전조치": "안전대 착용",
           "가능성": "2", "중대성": "3", "위험성": "6", "감소 대책": "작업 발판 설치", "개선 예정일": "", "조치 담당": "업체"}
    out = fill({"서식": "위험성평가표", "명단": {"평가": [row]}}, KIT, tmp_path / "out.hwpx")
    assert out["ok"]
    risk = next(t for t in _tables(tmp_path / "out.hwpx") if t[0][0] == "작업 내용")
    assert risk[1] == [row[h] for h in risk[0]]


def test_seed_kit_is_reproducible(tmp_path):
    runpy.run_path(str(ROOT / "scripts" / "씨앗_안전보건.py"), run_name="seed")["main"](str(tmp_path))
    for f in sorted(KIT.iterdir()):
        assert (tmp_path / f.name).read_bytes() == f.read_bytes(), f.name
