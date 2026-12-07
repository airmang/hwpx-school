"""교권 보호·상담 기록·방과후 합성 견본 킷 — 한컴 없이 검사한다."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

from form_kit import fill, load_kit, slots

KITS = Path(__file__).resolve().parent / "fixtures" / "kits"
NAMES = ["교권보호", "상담기록", "방과후"]
CASES = [(k, f) for k in NAMES for f in load_kit(KITS / k)["서식"]]


def _tables(path: Path) -> list[list[list[str]]]:
    doc = HwpxDocument.open(str(path))
    return [[[t.cell_map[r][c].cell.text if t.cell_map[r][c].is_anchor else "" for c in range(t.column_count)]
             for r in range(t.row_count)] for t in doc.tables.with_nested]


@pytest.mark.parametrize(("kit", "form"), CASES)
def test_every_field_reaches_a_cell(kit, form, tmp_path):
    """칸 이름마다 길이 서식의 칸에 닿고, 자리표시·명단까지 모두 채우면 빈칸도 실패도 없다."""
    spec = load_kit(KITS / kit)["서식"][form]
    holders = slots(KITS / kit / spec["파일"])["자리표시"]
    values = {k: f"값-{k}" for k in [*spec["칸"], *holders]}
    people = {m: [{h: f"{h}1" for h in r["머리"]}] for m, r in spec.get("명단", {}).items()}
    out = fill({"서식": form, "값": values, "명단": people}, KITS / kit, tmp_path / "out.hwpx")
    assert out["ok"], out["실패"]
    assert out["빈칸"] == []
    text = HwpxDocument.open(str(tmp_path / "out.hwpx")).text.plain()
    assert "{{" not in text
    for k in spec["칸"]:
        assert f"값-{k}" in text, k


def test_attendance_roster_grows(tmp_path):
    """출석부는 수강생 수만큼 행이 는다 — 빈 행 10개를 넘으면 늘린다."""
    people = [{"번호": str(i + 1), "학년반": "3-1", "성명": f"학생{i}", "1회": "○"} for i in range(14)]
    out = fill({"서식": "출석부", "값": {"강좌명": "로봇 코딩"}, "명단": {"수강생": people}},
               KITS / "방과후", tmp_path / "o.hwpx")
    assert out["명단"]["수강생"] == {"ok": True, "사람": 14, "늘린행": 4}
    roster = next(t for t in _tables(tmp_path / "o.hwpx") if t[0][0] == "번호")
    assert [r[2] for r in roster[1:]] == [f"학생{i}" for i in range(14)]
    assert roster[1][3] == "○" and roster[1][4] == ""


def test_counsel_log_keeps_unknowns_blank(tmp_path):
    """모르는 값은 비우고 알린다 — 상담 일지에 지어 넣지 않는다."""
    out = fill({"서식": "상담일지", "값": {"상담일자": "2026. 5. 5.(화)", "상담내용": "첫째 줄.\n둘째 줄.", "상담시간": ""}},
               KITS / "상담기록", tmp_path / "o.hwpx")
    assert out["ok"]
    assert "상담시간" in out["빈칸"] and "상담장소" in out["빈칸"]
    box = next(t for t in _tables(tmp_path / "o.hwpx") if t[0] == ["상담 내용"])
    assert box[1] == ["첫째 줄.\n둘째 줄."]


def test_seed_kits_are_reproducible(tmp_path):
    """씨앗 생성기를 다시 돌리면 저장소의 세 킷과 같은 바이트가 나온다."""
    script = Path(__file__).resolve().parents[1] / "scripts" / "씨앗_교권상담방과후.py"
    runpy.run_path(str(script), run_name="seed")["main"](str(tmp_path))
    for name in NAMES:
        for f in sorted((KITS / name).iterdir()):
            assert (tmp_path / name / f.name).read_bytes() == f.read_bytes(), f"{name}/{f.name}"


@pytest.mark.parametrize(("kit", "form", "roster", "n"), [
    ("상담기록", "상담누가기록", "상담기록", 12),
    ("방과후", "출석부", "수강생", 40),
])
def test_long_roster_flows_to_next_page(kit, form, roster, n, tmp_path):
    """명단이 길어 쪽을 넘는 표는 쪽을 넘어 흐르게 고친다 — 한/글에서 뒷사람이 잘려 인쇄되지 않게."""
    head = load_kit(KITS / kit)["서식"][form]["명단"][roster]["머리"]
    people = [{h: f"{h}-{i}-" + "긴 요지 문장입니다. " * 6 for h in head} for i in range(n)]
    out = fill({"서식": form, "값": {}, "명단": {roster: people}}, KITS / kit, tmp_path / "o.hwpx")
    assert out["명단"][roster]["사람"] == n
    assert out["쪽넘김표"] >= 1
    doc = HwpxDocument.open(str(tmp_path / "o.hwpx"))
    table = next(t for t in doc.tables.with_nested if t.cell_map[0][0].cell.text == head[0])
    assert table.repeat_header and table.header_rows == 1  # 다음 쪽에도 머리 행
