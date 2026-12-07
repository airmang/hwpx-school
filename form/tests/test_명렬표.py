"""명렬표·이름표 — 합성 씨앗 킷(tests/fixtures/kits/명렬표)과 합성 명단으로 한컴 없이 검사한다."""

from __future__ import annotations

import runpy
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit import fill, merge

KIT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "kits" / "명렬표"
ROWS = [{"학년": "1", "반": "2", "번호": str(i + 1), "이름": f"학생{i:02d}"} for i in range(3)]
COMMON = {"학교명": "○○초등학교", "학년도": "2027학년도", "담임": "김교사"}


def _roster(path) -> list[list[str]]:
    doc = HwpxDocument.open(str(path))
    t = next(t for t in doc.tables.with_nested if t.cell_map[0][0].cell.text == "번호")
    return [[t.cell_map[r][c].cell.text if t.cell_map[r][c].is_anchor else "" for c in range(t.column_count)]
            for r in range(t.row_count)]


def test_name_cards_one_per_student_and_class_list(tmp_path):
    """명단 하나로 이름표는 한 사람 한 장, 명렬표는 한 장 — 이름·학년·반 열을 저절로 찾는다."""
    out = merge(ROWS, KIT, tmp_path, form="이름표", common=COMMON)
    assert out["ok"], out
    assert out["만든수"] == 3 and out["열짝"]["성명"] == "이름"
    first = Path(out["파일"][0])
    assert first.name == "001_1학년 2반_학생00.hwpx"
    text = HwpxDocument.open(str(first)).text.plain()
    assert "1학년 2반  1번" in text and "학생00" in text and "○○초등학교" in text and "{{" not in text
    assert out["모아찍기"]["장수"] == 3
    roster = out["명단문서"]
    assert roster["ok"], roster
    head = HwpxDocument.open(roster["파일"]).text.plain()
    assert "2027학년도 1학년 2반 명렬표" in head and "담임 김교사" in head
    rows = _roster(roster["파일"])
    assert rows[1][:2] == ["1", "학생00"] and rows[3][:2] == ["3", "학생02"]
    assert rows[1][2:] == [""] * (len(rows[1]) - 2)  # 점검 칸은 손으로 쓴다


def test_class_list_grows_past_thirty(tmp_path):
    people = [{"번호": str(i + 1), "성명": f"학생{i}"} for i in range(34)]
    out = fill({"서식": "명렬표", "값": {"학년도": "2027학년도", "학년반": "3학년 1반", "담임": "이교사"},
                "명단": {"학생": people}}, KIT, tmp_path / "o.hwpx")
    assert out["ok"] and out["명단"]["학생"] == {"ok": True, "사람": 34, "늘린행": 4}
    assert [r[1] for r in _roster(tmp_path / "o.hwpx")[1:]] == [f"학생{i}" for i in range(34)]
    doc = HwpxDocument.open(str(tmp_path / "o.hwpx"))
    t = next(t for t in doc.tables.with_nested if t.cell_map[0][0].cell.text == "번호")
    assert t.repeat_header and t.header_rows == 1  # 다음 쪽에도 머리 행


def test_unknown_stays_blank(tmp_path):
    rows = [{k: v for k, v in r.items() if k != "번호"} for r in ROWS]
    out = merge(rows, KIT, tmp_path, form="이름표", common={"학교명": "○○초등학교"}, print_all=False)
    assert not out["ok"] and out["모두빈자리"] == ["번호"]  # 번호를 지어 넣지 않는다


def test_seed_kit_is_reproducible(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "씨앗_명렬표.py"
    runpy.run_path(str(script), run_name="seed")["main"](str(tmp_path))
    for f in sorted(KIT.iterdir()):
        assert (tmp_path / f.name).read_bytes() == f.read_bytes(), f.name
