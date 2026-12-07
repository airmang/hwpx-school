from __future__ import annotations

import io
import json
import os
import zipfile
from pathlib import Path

import pytest

import report_kit

ROOT = Path(__file__).resolve().parents[1]
STANDARD = ROOT / "kits" / "standard"
SAMPLE = ROOT / "kits" / "standard" / "예시_계획.json"


def _section(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        return archive.read("Contents/section0.xml").decode("utf-8")


def test_standard_kit_matches_its_template(tmp_path: Path) -> None:
    fresh = report_kit.register(STANDARD / "견본.hwpx", tmp_path / "standard")

    assert fresh["skeletonOpenSafe"] is True
    assert fresh["roles"] == report_kit.roles(STANDARD)
    assert set(fresh["roles"]) == {"표제", "날짜", "쪽나눔", "띠", "1단계", "2단계", "3단계", "참고",
                                   "일정표", "예산표", "실적표"}


def test_seed_template_is_byte_reproducible(tmp_path: Path) -> None:
    """씨앗 생성기를 다시 돌리면 저장소의 견본과 같은 바이트가 나온다."""
    import runpy

    script = ROOT / "scripts" / "씨앗_견본.py"
    runpy.run_path(str(script), run_name="seed")["main"](tmp_path)
    assert (tmp_path / "견본.hwpx").read_bytes() == (STANDARD / "견본.hwpx").read_bytes()


def _tables(path: Path) -> list[list[list[str]]]:
    from hwpx import HwpxDocument

    with HwpxDocument.open(path) as doc:
        return [[[p.cell.text if p.is_anchor else "" for p in row] for row in t.cell_map] for t in doc.tables.with_nested]


def _budget(rows: list[dict[str, str]], total: str = "") -> dict:
    return {"blocks": [{"role": "1단계", "text": "소요 예산"},
                       {"role": "예산표", "rows": rows, "values": {"합계": total}}]}


def test_rows_grow_the_marked_table_row(tmp_path: Path) -> None:
    rows = [{"항목": f"항목{i}", "산출근거": "○○원 × ○회", "금액": f"{i}00,000", "비고": ""} for i in range(1, 6)]
    out = tmp_path / "b.hwpx"
    result = report_kit.make(_budget(rows, "1,500,000"), STANDARD, out)

    assert result["ok"], result["errors"]
    assert not [w for w in result["warnings"] if w.startswith(("SUM_", "MARKED_ROW_EMPTY"))]
    table = _tables(out)[0]
    assert table[0][:3] == ["항목", "산출 근거", "금액(원)"]
    assert [r[0] for r in table[1:6]] == [f"항목{i}" for i in range(1, 6)]
    assert table[6][0] == "합계" and "1,500,000" in table[6]
    section = _section(out)
    assert "{{" not in section and "\ue000" not in section


def test_rows_report_blank_cells_and_wrong_total(tmp_path: Path) -> None:
    rows = [{"항목": "강사비", "금액": "300,000"}, {"항목": "인쇄비", "금액": ""}]
    result = report_kit.make(_budget(rows, "500,000"), STANDARD, tmp_path / "b.hwpx")
    assert any("2행" in w and "금액" in w for w in result["warnings"])  # 빈 금액은 알린다(비고는 알리지 않음)
    assert not any("비고" in w for w in result["warnings"])

    rows = [{"항목": "강사비", "금액": "300,000"}, {"항목": "인쇄비", "금액": "150,000원"}]
    result = report_kit.make(_budget(rows, "500,000"), STANDARD, tmp_path / "c.hwpx")
    assert any(w.startswith("SUM_MISMATCH") and "450,000" in w for w in result["warnings"])


def test_empty_rows_drop_the_marked_row(tmp_path: Path) -> None:
    out = tmp_path / "e.hwpx"
    result = report_kit.make({"blocks": [{"role": "일정표", "rows": []}]}, STANDARD, out)
    assert result["ok"]
    assert _tables(out) == [[["시기", "추진 내용", "담당"]]]


def test_result_report_sample_builds(tmp_path: Path) -> None:
    plan = json.loads((STANDARD / "예시_결과보고.json").read_text(encoding="utf-8"))
    out = tmp_path / "r.hwpx"
    result = report_kit.make(plan, STANDARD, out)
    assert result["ok"], result["errors"]
    실적 = next(t for t in _tables(out) if t[0][0] == "구분")
    assert len(실적) == 4 and 실적[3][0] == "사례 공유회"


def test_sample_plan_builds_without_leftover_placeholders(tmp_path: Path) -> None:
    plan = json.loads(SAMPLE.read_text(encoding="utf-8"))
    out = tmp_path / "out.hwpx"

    result = report_kit.make(plan, STANDARD, out)

    assert result["ok"], result["errors"]
    assert result["styleCoverage"]["missing"] == []
    section = _section(out)
    assert "{{" not in section
    assert ">Ⅰ<" in section and ">Ⅱ<" in section
    assert "□ 추진 근거" in section


def test_unknown_role_is_refused(tmp_path: Path) -> None:
    with pytest.raises(Exception, match="no role"):
        report_kit.make({"blocks": [{"role": "4단계", "text": "x"}]}, STANDARD, tmp_path / "x.hwpx")


@pytest.mark.hancom
def test_sample_renders_in_hancom(tmp_path: Path) -> None:
    from hwpx_automation.office.rendering.mac_session import MacHancomSession

    out = tmp_path / "out.hwpx"
    report_kit.make(json.loads(SAMPLE.read_text(encoding="utf-8")), STANDARD, out)
    session = MacHancomSession(timeout_seconds=150)
    try:
        assert session.render_pdf(out, out.with_suffix(".pdf")) is not None
    finally:
        session.close()


def test_rows_on_a_paragraph_role_warn_and_leave_no_marks(tmp_path: Path) -> None:
    out = tmp_path / "p.hwpx"
    result = report_kit.make({"blocks": [{"role": "1단계", "rows": [{"": "x"}]}]}, STANDARD, out)
    assert any(w.startswith("ROWS_NOT_A_TABLE_ROW") for w in result["warnings"])
    assert "\ue000" not in _section(out)


def test_caption_above_a_table_keeps_with_it(tmp_path: Path) -> None:
    """표 위 머리 글(□ …)이 쪽 끝에 혼자 남지 않게 '다음 문단과 함께'가 걸린다(실한컴에서 본 문제)."""
    from hwpx import HwpxDocument

    plan = {"blocks": [{"role": "2단계", "text": "본문"}, {"role": "2단계", "text": "<표 1> 추진 일정"},
                       {"role": "일정표", "rows": [{"시기": "11월", "내용": "안내", "담당": "교무"}]}]}
    out = tmp_path / "k.hwpx"
    report_kit.make(plan, STANDARD, out)
    with HwpxDocument.open(out) as doc:
        paras = list(doc.sections[0].paragraphs)
        at = next(i for i, p in enumerate(paras) if list(p.tables))
        caption = next(p for p in reversed(paras[:at]) if (p.text or "").strip())
        assert "추진 일정" in caption.text and caption.keep_with_next
        assert not next(p for p in paras if p.text and "본문" in p.text).keep_with_next


def test_row_tables_split_at_page_end(tmp_path: Path) -> None:
    """짧은 표도 '글자처럼 취급'이 아니고 셀 단위로 나뉜다 — 통째로 다음 쪽으로 밀려 띠만 남지 않게(실한컴에서 본 문제)."""
    from hwpx import HwpxDocument

    out = tmp_path / "s.hwpx"
    report_kit.make({"blocks": [{"role": "일정표", "rows": [{"시기": "11월", "내용": "안내", "담당": "교무"}]}]},
                    STANDARD, out)
    with HwpxDocument.open(out) as doc:
        table = next(iter(doc.tables.with_nested))
        assert not table.treat_as_char and table.page_split == "CELL"


def test_long_table_flows_over_the_page(tmp_path: Path) -> None:
    from hwpx import HwpxDocument

    rows = [{"시기": f"{i}주", "내용": "운영", "담당": "교무"} for i in range(80)]
    out = tmp_path / "long.hwpx"
    result = report_kit.make({"blocks": [{"role": "일정표", "rows": rows}]}, STANDARD, out)
    assert result["ok"]
    with HwpxDocument.open(out) as doc:
        table = next(iter(doc.tables.with_nested))
        assert table.row_count == 81 and not table.treat_as_char and table.page_split == "CELL"
