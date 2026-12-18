from __future__ import annotations

import json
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
                                   "일정표", "예산표", "실적표", "사진", "로고", "조직도"}


def test_seed_template_is_byte_reproducible(tmp_path: Path) -> None:
    """씨앗 생성기를 다시 돌리면 저장소의 견본과 같은 바이트가 나온다."""
    import runpy

    script = ROOT / "scripts" / "씨앗_견본.py"
    runpy.run_path(str(script), run_name="seed")["main"](tmp_path)
    assert (tmp_path / "견본.hwpx").read_bytes() == (STANDARD / "견본.hwpx").read_bytes()
    for png in (STANDARD / "예시그림").iterdir():
        assert (tmp_path / "예시그림" / png.name).read_bytes() == png.read_bytes()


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


def test_columns_follow_the_text_they_hold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """견본의 열 너비는 글이 들어오기 전 것이다 — 킷이 밝히면 긴 글이 든 열이 넓어지고, 표 폭은 그대로다."""
    import shutil

    from hwpx import HwpxDocument

    def widths(rows: list[dict[str, str]], kit: Path = STANDARD) -> tuple[int, tuple[int, ...]]:
        out = tmp_path / f"w{len(list(tmp_path.iterdir()))}.hwpx"
        assert report_kit.make({"blocks": [{"role": "일정표", "rows": rows}]}, kit, out)["ok"]
        with HwpxDocument.open(out) as doc:
            return doc.tables.all[0].width, doc.tables.all[0].column_widths

    width, seed = widths([])  # 줄이 없는 표는 견본 그대로(3:10:3)
    assert seed[1] > 3 * seed[0] and abs(seed[0] - seed[2]) <= 1
    long_who = [{"시기": "3월", "내용": "안내", "담당": "교무기획부 수업혁신 담당 교사와 각 교과 협의회장"}]
    fitted_width, fitted = widths(long_who)
    assert fitted[2] > fitted[1] and fitted[2] > seed[2]  # 긴 글이 든 담당 열이 가장 넓다
    assert fitted_width == width and sum(fitted) == sum(seed)

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("사본에서 난 오류")

    monkeypatch.setattr(report_kit, "apply_table_ops", broken)  # 맞추다 오류가 나도 문서는 견본 너비로 만들어진다
    assert widths(long_who) == (width, seed)
    monkeypatch.undo()

    plain = tmp_path / "학교견본"  # 밝히지 않은 킷(학교가 등록한 견본)은 열 너비를 지킨다
    shutil.copytree(STANDARD, plain)
    (plain / "options.json").unlink()
    assert widths(long_who, plain) == (width, seed)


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
    result = report_kit.make(plan, STANDARD, out, base_dir=STANDARD)
    assert result["ok"], result["errors"]
    assert not [w for w in result["warnings"] if w.startswith("PICTURE")]
    실적 = next(t for t in _tables(out) if t[0][0] == "구분")
    assert len(실적) == 4 and 실적[3][0] == "사례 공유회"


def test_sample_plan_builds_without_leftover_placeholders(tmp_path: Path) -> None:
    plan = json.loads(SAMPLE.read_text(encoding="utf-8"))
    out = tmp_path / "out.hwpx"

    result = report_kit.make(plan, STANDARD, out, base_dir=STANDARD)

    assert result["ok"], result["errors"]
    assert not [w for w in result["warnings"] if w.startswith("PICTURE")]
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


# ── 사진·로고·조직도 ─────────────────────────────────────────────

PICS = STANDARD / "예시그림"


def _pictures(path: Path) -> list[tuple[int, int]]:
    from hwpx import HwpxDocument

    with HwpxDocument.open(path) as doc:
        return [(p.width, p.height) for p in doc.media.pictures]


def test_photos_go_two_per_row_and_keep_their_shape(tmp_path: Path) -> None:
    """사진 셋 → 두 장 표 + 한 장 표(남는 열은 지워 넓게). 사진은 칸 안에 비율을 지켜 들어간다."""
    from hwpx import HwpxDocument

    plan = {"blocks": [{"role": "사진", "pictures": [
        {"file": "활동1.png", "caption": "공개 수업"}, {"file": "활동2.png", "caption": "협의회"}, "활동3.png"]}]}
    out = tmp_path / "p.hwpx"
    result = report_kit.make(plan, STANDARD, out, base_dir=PICS)
    assert result["ok"], result["errors"]
    assert not [w for w in result["warnings"] if w.startswith("PICTURE")]
    tables = _tables(out)
    assert [t[1] for t in tables] == [["공개 수업", "협의회"], [""]]
    sizes = _pictures(out)
    assert len(sizes) == 3
    assert abs(sizes[0][0] / sizes[0][1] - 4 / 3) < 0.01 and abs(sizes[1][0] / sizes[1][1] - 3 / 4) < 0.01
    with HwpxDocument.open(out) as doc:
        for table, (w, h) in zip(list(doc.tables.with_nested), [sizes[0], sizes[2]]):
            cell = table.cell_map[0][0].cell
            assert w <= cell.width and h <= cell.height  # 칸을 넘지 않는다 → 한/글이 칸을 키우지 않는다
        assert list(doc.tables.with_nested)[1].column_count == 1
    section = _section(out)
    assert "{{" not in section and "\ue000" not in section


def test_missing_photo_keeps_the_frame_and_says_so(tmp_path: Path) -> None:
    plan = {"blocks": [{"role": "사진", "pictures": [{"caption": "나중에 넣을 사진"}, "없는사진.jpg"]}]}
    out = tmp_path / "m.hwpx"
    result = report_kit.make(plan, STANDARD, out, base_dir=PICS)
    assert result["ok"]
    assert any(w.startswith("PICTURE_MISSING") for w in result["warnings"])
    assert any(w.startswith("PICTURE_NOT_FOUND") and "없는사진.jpg" in w for w in result["warnings"])
    assert _pictures(out) == [] and _tables(out)[0][1] == ["나중에 넣을 사진", ""]


def test_not_a_picture_is_reported(tmp_path: Path) -> None:
    (tmp_path / "사진.heic").write_bytes(b"\0\0\0\x18ftypheic")
    result = report_kit.make({"blocks": [{"role": "로고", "picture": "사진.heic"}]}, STANDARD, tmp_path / "x.hwpx",
                             base_dir=tmp_path)
    assert any(w.startswith("PICTURE_FORMAT") for w in result["warnings"])


def test_text_only_report_has_no_table_warning(tmp_path: Path) -> None:
    out = tmp_path / "text.hwpx"
    result = report_kit.make({"blocks": [{"role": "1단계", "text": "본문"}]}, STANDARD, out)
    assert result["ok"] and _tables(out) == []
    assert result["warnings"] == []


def test_logo_fits_its_box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import inspect

    from hwpx import HwpxDocument

    # 조립 단계의 경고를 따로 기록한다. 사진 배치와 재저장 중 생긴 경고는 허용하지 않는다.
    compose = report_kit.compose
    observed: list[list[str]] = []

    def record(*args, **kwargs):
        result = compose(*args, **kwargs)
        observed.append(list(result.warnings))
        return result

    monkeypatch.setattr(report_kit, "compose", record)
    out = tmp_path / "l.hwpx"
    result = report_kit.make({"blocks": [{"role": "로고", "picture": "로고.png"}]}, STANDARD, out, base_dir=PICS)
    assert result["ok"]
    assert observed == [result["warnings"]]
    with HwpxDocument.open(out) as doc:
        (table,) = doc.tables.all
        assert (table.row_count, table.column_count) == (1, 1)
        if "scope" in inspect.signature(doc.tables.fix_page_overflow).parameters:
            assert not result["warnings"]
        else:
            # 잠금 버전의 조립기는 경고를 내지 않는다. 이후 버전의 이 경고만 예외로 둔다.
            assert result["warnings"] in ([], ["Scoped table correction unavailable (table-page-overflow-unchecked)"])
    (w, h), = _pictures(out)
    assert w == h and h <= round(20 * 7200 / 25.4)


def test_picture_on_a_role_without_a_frame_warns(tmp_path: Path) -> None:
    result = report_kit.make({"blocks": [{"role": "1단계", "text": "x", "picture": "로고.png"}]}, STANDARD,
                             tmp_path / "n.hwpx", base_dir=PICS)
    assert result["ok"] and any(w.startswith("PICTURE_NO_FRAME") for w in result["warnings"])


def test_org_chart_spreads_departments_under_merged_top(tmp_path: Path) -> None:
    from hwpx import HwpxDocument

    plan = {"blocks": [{"role": "조직도", "values": {"위": "위원장 교장 ○○○"}, "columns": [
        {"부서": "교무기획부", "사람": "부장 ○○○\n담당 ○○○"}, {"부서": "교육연구부", "사람": "부장 ○○○"},
        {"부서": "학년부", "사람": "1~3학년 부장"}, {"부서": "행정실", "사람": ""}]}]}
    out = tmp_path / "o.hwpx"
    result = report_kit.make(plan, STANDARD, out)
    assert result["ok"]
    assert [w for w in result["warnings"] if "MARKED" in w] == ["MARKED_ROW_EMPTY: 조직도 4열 ['사람'] 빈칸"]
    table = _tables(out)[0]
    # 가운데를 주지 않았으니 그 행은 지워지고, 위 칸은 네 열에 걸친 한 칸이다.
    assert table == [["위원장 교장 ○○○", "", "", ""], ["교무기획부", "교육연구부", "학년부", "행정실"],
                     ["부장 ○○○\n담당 ○○○", "부장 ○○○", "1~3학년 부장", ""]]
    with HwpxDocument.open(out) as doc:
        t = next(iter(doc.tables.with_nested))
        assert t.width == round(150 * 7200 / 25.4) and t.cell_map[0][0].cell.span[1] == 4
        assert len(set(t.column_widths)) <= 2  # 고르게(나머지 1 차이)
        assert len(t.cell_map[2][0].cell.paragraphs) == 2  # 줄바꿈 = 문단


def test_org_chart_with_middle_tier(tmp_path: Path) -> None:
    plan = {"blocks": [{"role": "조직도", "values": {"위": "교장", "가운데": "교감"},
                        "columns": [{"부서": "교무", "사람": "○○○"}]}]}
    out = tmp_path / "o.hwpx"
    assert report_kit.make(plan, STANDARD, out)["ok"]
    assert _tables(out)[0] == [["교장"], ["교감"], ["교무"], ["○○○"]]


def test_jpeg_size_follows_exif_orientation() -> None:
    import struct

    from report_kit._pictures import _sniff

    def jpeg(orientation: int | None) -> bytes:
        app1 = b""
        if orientation is not None:
            tiff = b"II*\0" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<HHIHH", 0x0112, 3, 1, orientation, 0)
            body = b"Exif\0\0" + tiff + struct.pack("<I", 0)
            app1 = b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body
        sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, 300, 400, 1) + b"\x01\x11\x00"
        return b"\xff\xd8" + app1 + sof + b"\xff\xd9"

    assert _sniff(jpeg(None)) == ("jpg", (400, 300))
    assert _sniff(jpeg(1)) == ("jpg", (400, 300))
    assert _sniff(jpeg(6)) == ("jpg", (300, 400))  # 휴대전화로 세워 찍은 사진


def test_finish_keeps_a_preexisting_cut_table(tmp_path: Path) -> None:
    from hwpx import HwpxDocument

    output = tmp_path / "intermediate.hwpx"
    with HwpxDocument.new() as doc:
        table = doc.add_table(1, 1, treat_as_char=True)
        table.set_row_height(0, 140000)
        output.write_bytes(doc.to_bytes())
    report_kit._finish(output, {}, {}, {})
    with HwpxDocument.open(output) as reopened:
        assert reopened.tables[0].treat_as_char


def test_only_new_overflow_changes_in_a_mixed_document(tmp_path: Path):
    from report_kit import _cut_indices, _flow_new_tables
    from hwpx import HwpxDocument

    source = tmp_path / "mixed.hwpx"
    with HwpxDocument.new() as doc:
        old = doc.add_table(1, 1, treat_as_char=True)
        old.page_split = "NONE"
        old.cell(0, 0).add_table(1, 1).cell(0, 0).text = "안쪽 표"
        old.set_row_height(0, 140000)
        doc.add_table(1, 1, treat_as_char=True)
        doc.add_table(1, 1, treat_as_char=True)
        source.write_bytes(doc.to_bytes())
    with HwpxDocument.open(source) as doc:
        doc.tables[0].insert_rows(0, 1, copy_content=True)
        assert len(doc.tables.all) == 3 and len(doc.tables.with_nested) == 5
        doc.tables[0].set_row_height(0, 150000)
        doc.tables[1].set_row_height(0, 140000)
        assert _flow_new_tables(doc, _cut_indices(source)) == (1, True)
        data = doc.to_bytes()
    with HwpxDocument.open(data) as doc:
        old, new, short = doc.tables.all
        assert old.treat_as_char and old.page_split == "NONE"
        assert not new.treat_as_char and new.page_split == "CELL"
        assert short.treat_as_char


def test_filling_a_row_keeps_an_already_oversized_table(tmp_path: Path):
    from hwpx import HwpxDocument

    output = tmp_path / "rows.hwpx"
    with HwpxDocument.new() as doc:
        old = doc.add_table(1, 1, treat_as_char=True)
        old.set_row_height(0, 140000)
        old.page_split = "NONE"
        old.cell(0, 0).text = "\ue0001.값\ue000"
        output.write_bytes(doc.to_bytes())
    notices = report_kit._finish(output, {1: ("명단", ["값"], [{"값": "확인"}], {})}, {}, {})
    assert any("마지막 행" in note for note in notices)
    with HwpxDocument.open(output) as doc:
        assert doc.tables[0].cell(0, 0).text == "확인"
        assert doc.tables[0].treat_as_char and doc.tables[0].page_split == "NONE"


def test_logo_preserves_the_composers_warning_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 조립기 버전과 무관하게 경고가 한 번 주어지면 사진 배치 후에도 한 번 전달해야 한다.
    warning = "Scoped table correction unavailable (table-page-overflow-unchecked)"
    compose = report_kit.compose

    def compose_with_warning(*args, **kwargs):
        result = compose(*args, **kwargs)
        result.warnings[:] = [warning]
        return result

    monkeypatch.setattr(report_kit, "compose", compose_with_warning)
    result = report_kit.make(
        {"blocks": [{"role": "로고", "picture": "로고.png"}]}, STANDARD, tmp_path / "logo.hwpx", base_dir=PICS
    )
    assert result["ok"]
    assert result["warnings"] == [warning]
