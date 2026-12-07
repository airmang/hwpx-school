"""출장 서류 합성 견본(tests/fixtures/kits/출장) — 칸이 서식에 닿는지, 명단이 늘어나는지, 생성기가 같은 바이트를 내는지."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

from form_kit import fill, load_kit, slots

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "tests" / "fixtures" / "kits" / "출장"


def _tables(path: Path) -> list[list[list[str]]]:
    doc = HwpxDocument.open(str(path))
    return [[[t.cell_map[r][c].cell.text if t.cell_map[r][c].is_anchor else "" for c in range(t.column_count)]
             for r in range(t.row_count)] for t in doc.tables.with_nested]


@pytest.mark.parametrize("form", list(load_kit(KIT)["서식"]))
def test_every_field_reaches_a_cell(form, tmp_path):
    spec = load_kit(KIT)["서식"][form]
    holders = slots(KIT / spec["파일"])["자리표시"]
    values = {k: f"값-{k}" for k in [*spec["칸"], *holders]}
    people = {m: [{h: f"{h}1" for h in r["머리"]}] for m, r in spec.get("명단", {}).items()}
    out = fill({"서식": form, "값": values, "명단": people}, KIT, tmp_path / "out.hwpx")
    assert out["ok"], out["실패"]
    assert out["빈칸"] == []
    assert "{{" not in HwpxDocument.open(str(tmp_path / "out.hwpx")).text.plain()


def test_report_blanks_and_travelers(tmp_path):
    """함께 간 선생님이 많으면 출장자 행이 늘고, 말하지 않은 칸은 비워 두고 알린다."""
    people = [{"소속": "○○중학교", "직위": "교사", "성명": f"교사{i}"} for i in range(4)]
    out = fill({"서식": "출장복명서",
                "값": {"출장지": "○○교육지원청", "출장기간": "2026. 5. 12.(화) 14:00~17:00", "출장근거": ""},
                "명단": {"출장자": people}}, KIT, tmp_path / "out.hwpx")
    assert out["ok"]
    assert out["명단"]["출장자"] == {"ok": True, "사람": 4, "늘린행": 2}
    assert {"출장근거", "복명내용", "작성일", "복명자"} <= set(out["빈칸"])
    tables = _tables(tmp_path / "out.hwpx")
    roster = next(t for t in tables if t[0][0] == "소속")
    assert [row[2] for row in roster[1:]] == [f"교사{i}" for i in range(4)]
    pairs = next(t for t in tables if t[0][0] == "출장 근거")
    assert pairs[0] == ["출장 근거", ""] and pairs[2] == ["출장지", "○○교육지원청"]


def test_expense_rows_grow(tmp_path):
    rows = [{"일자": f"5. {d}.", "구간": "학교 → ○○", "운임": "4,800", "계": "4,800"} for d in range(11, 16)]
    out = fill({"서식": "여비명세서", "값": {"합계": "24,000"}, "명단": {"여비": rows}}, KIT, tmp_path / "out.hwpx")
    assert out["명단"]["여비"] == {"ok": True, "사람": 5, "늘린행": 2}
    table = next(t for t in _tables(tmp_path / "out.hwpx") if t[0][0] == "일자")
    assert [r[0] for r in table[1:]] == [f"5. {d}." for d in range(11, 16)]
    assert all(r[4] == "" for r in table[1:])  # 말하지 않은 일비는 비운다


def test_seed_kit_is_reproducible(tmp_path):
    runpy.run_path(str(ROOT / "scripts" / "씨앗_출장.py"), run_name="seed")["main"](str(tmp_path))
    for f in sorted(KIT.iterdir()):
        assert (tmp_path / f.name).read_bytes() == f.read_bytes(), f.name


def test_unknown_roster_column_fails_plainly(tmp_path):
    """옛 열 이름(출발지·도착지)으로 넘기면 버리지 않고 실패로 알린다."""
    rows = [{"일자": "5. 12.", "출발지": "학교", "도착지": "○○"}]
    out = fill({"서식": "여비명세서", "명단": {"여비": rows}}, KIT, tmp_path / "out.hwpx")
    assert not out["ok"]
    assert [f["칸"] for f in out["실패"]] == ["여비의 '도착지'", "여비의 '출발지'"]
    assert "구간" in out["실패"][0]["까닭"]
