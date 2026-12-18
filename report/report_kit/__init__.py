"""보고서·계획서 킷 — 자리표시를 적은 한/글 견본으로 문서를 만든다.

서식은 견본이 정한다. 이 패키지는 python-hwpx-automation 공개 API
(`office.authoring.design`)를 부르는 손일 뿐, 색·글꼴·위계를 알지 못한다.
"""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path
from typing import Any

from hwpx import HwpxDocument
from hwpx.table_patch import apply_table_ops, table_summary
from hwpx_automation.office.authoring.design import Profile, compose
from hwpx_automation.office.authoring.design.marked import harvest_marked_profile


def register(template: str | Path, kit_dir: str | Path) -> dict[str, Any]:
    """견본을 수확해 *kit_dir* 에 킷(profile.json·template.hwpx·fragments.hwpx)을 쓴다."""

    kit_dir = Path(kit_dir)
    manifest = harvest_marked_profile(template, kit_dir.name, kit_dir.parent)
    return {
        "kit": str(kit_dir),
        "roles": manifest["slots"],
        "ignoredStaticParagraphs": manifest["ignored_static_paragraphs"],
        "skeletonOpenSafe": manifest["skeleton_open_safe"],
    }


def roles(kit_dir: str | Path) -> dict[str, list[str]]:
    """킷이 아는 역할과 각 역할의 칸 이름 (`""` = 이름 없는 칸)."""

    manifest = json.loads((Path(kit_dir) / "profile.json").read_text(encoding="utf-8"))
    return manifest["slots"]


# 행 칸 자리를 잠시 표시하는 글자(한/글 사용자 영역 문자) — 조립 뒤 행을 늘리며 값으로 바꾼다.
_MARK = "\ue000"
_AMOUNT = re.compile(r"^\s*(-?[\d,]+)\s*(원|천원)?\s*$")


def make(plan: dict[str, Any], kit_dir: str | Path, output: str | Path,
         base_dir: str | Path | None = None) -> dict[str, Any]:
    """계획(블록 목록)을 킷 위에 조립해 *output* 에 저장하고 결과를 돌려준다.

    블록 = ``{"role": "1단계", "text": "추진 근거"}`` 또는
    ``{"role": "띠", "values": {"번호": "Ⅰ", "제목": "추진 배경"}}`` 또는 행이 늘어나는 표
    ``{"role": "예산표", "rows": [{"항목": "강사비", "금액": "300,000"}, …], "values": {"합계": "300,000"}}``.
    ``rows`` 는 견본 표에서 그 칸들의 자리표시가 든 행을 한 줄에 하나씩 복제해 채운다.
    ``columns`` 는 같은 일을 열로 한다(조직도의 부서 칸). 자리표시가 없는 위 행은 늘어난 열에 걸쳐 합친다.
    ``pictures`` (또는 ``picture``) 는 표 칸의 ``{{역할.그림}}``·``{{역할.그림1}}`` 자리에 사진·로고를 넣는다 —
    칸 크기 안에 비율을 지켜 맞춘다. 그림 자리보다 사진이 많으면 같은 역할을 이어 붙인다.
    그림 파일의 상대 경로는 *base_dir* (주지 않으면 지금 폴더) 기준이다.
    """

    profile = Profile.load(kit_dir)
    slots: dict[str, list[str]] = profile.manifest.get("slots", {})
    base = Path(base_dir) if base_dir is not None else Path.cwd()
    blocks: list[dict[str, Any]] = []
    grow: dict[int, tuple[str, list[str], list[dict[str, Any]], dict[str, str]]] = {}
    spread: dict[int, tuple[str, list[str], list[dict[str, str]], list[str]]] = {}
    pics: dict[int, tuple[str, list[str], list[Path | None]]] = {}
    pre_warnings: list[str] = []
    for block in _split_pictures(plan["blocks"], slots, pre_warnings):
        i = len(blocks)
        block = dict(block)
        rows = block.pop("rows", None)
        columns = block.pop("columns", None)
        pictures = block.pop("pictures", None)
        role = block.get("role", "")
        if rows is not None:
            rows = [{str(k): "" if v is None else str(v) for k, v in row.items()} for row in rows]
            values = {str(k): str(v) for k, v in (block.get("values") or {}).items()}
            # 행 칸 = 행에 적힌 칸 + values 로 주지 않은 칸(``합계`` 는 늘 표 밖 칸이다).
            row_slots = [s for s in slots.get(role, [])
                         if any(s in row for row in rows) or (s not in values and s != "합계")]
            row_slots += [k for row in rows for k in row if k not in row_slots]  # 모르는 칸 → 조립이 거절한다
            block["values"] = values | {s: f"{_MARK}{i}.{s}{_MARK}" for s in row_slots}
            grow[i] = (role, row_slots, rows, values)
        if columns is not None:
            columns = [{str(k): "" if v is None else str(v) for k, v in col.items()} for col in columns]
            values = {str(k): str(v) for k, v in (block.get("values") or {}).items()}
            col_slots = [s for s in slots.get(role, []) if any(s in col for col in columns) or s not in values]
            col_slots += [k for col in columns for k in col if k not in col_slots]
            # 값을 주지 않은 위 칸(예: 조직도 '가운데')은 그 행을 지운다 — 표시해 두고 찾는다.
            unset = [s for s in col_slots if not any(s in col for col in columns)]
            col_slots = [s for s in col_slots if s not in unset]
            block["values"] = values | {s: f"{_MARK}{i}.{s}{_MARK}" for s in col_slots + unset}
            spread[i] = (role, col_slots, columns, unset)
        if pictures is not None:
            frames, files = pictures
            block["values"] = dict(block.get("values") or {}) | {s: f"{_MARK}{i}.{s}{_MARK}" for s in frames}
            pics[i] = (role, frames, [f if f is None or f is _UNUSED else (base / f).expanduser() for f in files])
        blocks.append({"type": "paragraph", **block})
    result = compose({"profile": profile.id, "blocks": blocks}, profile=profile, output_path=output)
    out = result.to_dict() | {"visualComplete": None}
    if out.get("ok"):
        post = _finish(Path(output), grow, spread, pics, fit=_kit_option(kit_dir, "표열맞춤")) if (grow or spread or pics) else []
        out["warnings"] = list(out.get("warnings") or []) + pre_warnings + post
    return out


def _kit_option(kit_dir: str | Path, name: str) -> bool:
    """킷 폴더의 ``options.json``(없어도 된다)에 적은 선택. 견본을 수확해 만드는 profile.json과 따로 둔다."""
    try:
        return json.loads((Path(kit_dir) / "options.json").read_text(encoding="utf-8")).get(name) is True
    except (OSError, ValueError, AttributeError):
        return False


_UNUSED = object()  # 사진이 그림 자리보다 적은 마지막 묶음의 남는 자리
_FRAME = re.compile(r"^그림(\d*)$")


def _frames(role_slots: list[str]) -> list[str]:
    """역할의 그림 자리(``그림``·``그림1``·``그림2``…) — 번호 순."""

    found = [s for s in role_slots if _FRAME.match(s)]
    return sorted(found, key=lambda s: int(_FRAME.match(s).group(1) or 0))


def _caption_slot(frame: str, role_slots: list[str]) -> str | None:
    n = _FRAME.match(frame).group(1)
    for cand in (f"설명{n}", "설명") if n else ("설명",):
        if cand in role_slots:
            return cand
    return None


def _split_pictures(plan_blocks: list[dict[str, Any]], slots: dict[str, list[str]],
                    warnings: list[str]) -> list[dict[str, Any]]:
    """``pictures`` 블록을 그림 자리 수만큼씩 잘라 같은 역할 블록 여럿으로 편다.
    블록의 ``pictures`` 는 (그림 자리 이름 목록, 파일 목록) 으로 바뀐다."""

    out: list[dict[str, Any]] = []
    for block in plan_blocks:
        block = dict(block)
        items = block.pop("pictures", None)
        if "picture" in block:
            one = block.pop("picture")
            items = ([] if items is None else list(items)) + ([one] if one is not None else [])
        if items is None:
            out.append(block)
            continue
        role = block.get("role", "")
        role_slots = slots.get(role, [])
        frames = _frames(role_slots)
        if not frames:
            warnings.append(f"PICTURE_NO_FRAME: role {role!r} 에 그림 자리({{{{{role}.그림}}}})가 없어 사진을 넣지 못함")
            out.append(block)
            continue
        items = [{"file": x} if isinstance(x, str) else dict(x) for x in items] or [{}]
        for start in range(0, len(items), len(frames)):
            chunk = items[start:start + len(frames)]
            piece = dict(block)
            values = dict(block.get("values") or {})
            files: list[str | None] = []
            for frame, item in zip(frames, chunk):
                files.append(item.get("file") or None)
                cap = _caption_slot(frame, role_slots)
                if cap is not None and cap not in values:
                    values[cap] = str(item.get("caption", item.get("설명", "")) or "")
            for frame in frames[len(chunk):]:  # 남는 그림 자리: 그 열을 지운다(설명 칸도 같이 간다)
                cap = _caption_slot(frame, role_slots)
                if cap is not None and cap not in values:
                    values[cap] = ""
            piece["values"] = values
            piece["pictures"] = (frames, files + [_UNUSED] * (len(frames) - len(chunk)))
            out.append(piece)
    return out


def _cut_indices(data: Path | bytes) -> set[int]:
    """본문 표 순서는 행·열 편집으로 바뀌지 않는다. 복사본에서만 전체 수리를 시험한다."""
    with HwpxDocument.open(data) as probe:
        cut = [t.element for t in probe.tables.fix_page_overflow()]
        return {i for i, t in enumerate(probe.tables.all) if any(t.element is e for e in cut)}


def _flow_new_tables(doc: HwpxDocument, original: set[int] | None) -> tuple[int, bool]:
    """보정한 표 수와 구버전 저장 영수증에서 빠질 수 있는 기존 넘침 여부를 준다."""
    fix = doc.tables.fix_page_overflow
    if original is None:
        return len(fix(scope="edited")), False
    tables = doc.tables.all
    if not original:
        return len(fix()), False
    current = _cut_indices(doc.to_bytes())
    added = current - original
    for index in added:
        table = tables[index]
        if table.treat_as_char:
            table.treat_as_char = False
        if table.page_split != "CELL":
            table.page_split = "CELL"
    return len(added), bool(current & original)


def _fit_columns(doc: HwpxDocument, grown: list[Any]) -> None:
    """줄을 채운 표의 열 너비를 칸에 든 글 길이에 맞춘다. 표 폭은 그대로 두고 열끼리 나눠 갖는다.

    견본의 열 너비는 글이 들어오기 전에 정한 것이라, 긴 글이 든 열이 좁으면 그 열만 줄이 많이 바뀐다.
    킷이 ``options.json`` 에 ``"표열맞춤": true`` 로 밝힐 때만 한다 — 학교가 견본에서 정한 열 너비는 그대로 둔다.
    나누는 셈은 python-hwpx의 ``autofit_columns``(가장 긴 칸 글의 폭, 한 열이 다 차지하지 않게 누그러뜨림)에
    맡긴다 — 사본에서 셈한 너비를 읽어 이 문서의 표에 옮긴다.

    보기 좋게 하는 손질일 뿐이라, 확실하지 않으면 하지 않고 견본 너비로 둔다(선생님이 할 일이 없어 알리지 않는다):
    사본에서 옮겨 보아 표 폭이나 열 너비 합이 달라지는 표(좁은 표, 줄마다 열 경계가 다른 표), 상류가 맞추지
    못하는 표(가로로 합친 칸뿐인 표), 사본의 표 번호가 본문 표 순서와 같다고 볼 수 없는 문서(머리말 안의 표,
    표 안의 표, 표가 여러 구역에 나뉜 문서), 사본을 만들다 오류가 난 문서."""

    body = doc.tables.all
    spots = [i for i, t in enumerate(body) if t in grown]
    if not spots:
        return
    try:
        data = doc.to_bytes()
        found = table_summary(data)
        if not found or [(s["sectionPath"], s["tableIndex"]) for s in found] != [(found[0]["sectionPath"], i) for i in range(len(body))]:
            return
        ops = [{"op": "autofit_columns", "section_path": found[0]["sectionPath"], "table_index": i} for i in spots]
        plan: list[tuple[Any, tuple[int, ...]]] = []
        with HwpxDocument.open(apply_table_ops(data, ops, partial=True).data) as fitted:
            for i in spots:
                table, probe = body[i], fitted.tables.all[i]
                old, new = table.column_widths, probe.column_widths
                if len(new) != len(old) or new == old or sum(new) != sum(old):
                    continue
                probe.set_column_widths(new)  # 같은 일을 사본에서 먼저 해 본다 — 열이 너무 좁으면 표 폭이 늘어난다
                if probe.width == table.width and probe.column_widths == new:
                    plan.append((table, new))
    except Exception:  # 사본에서 난 오류로 문서 만들기를 멈추지 않는다 — 이 문서는 아직 건드리지 않았다
        return
    for table, new in plan:
        table.set_column_widths(new)


def _finish(output: Path, grow: dict, spread: dict, pics: dict, *, fit: bool = False) -> list[str]:
    """조립된 문서를 다시 열어 줄·열을 늘리고 그림을 넣는다. 경고 목록을 돌려준다."""

    warnings: list[str] = []
    with HwpxDocument.open(output) as doc:
        legacy = "scope" not in inspect.signature(doc.tables.fix_page_overflow).parameters
        tables = doc.tables.all
        original = _cut_indices(output) if (grow or legacy) and tables else set()
        protected = [tables[i].element for i in original]
        grown: list[Any] = []
        for i, job in grow.items():
            warnings += _grow_rows(doc, i, *job, protected=protected, grown=grown)
        for i, job in spread.items():
            warnings += _spread_columns(doc, i, *job)
        for i, job in pics.items():
            warnings += _place_pictures(doc, i, *job)
        # 남은 표시가 있으면(행이 아닌 곳에 둔 칸) 비워서 내보낸다 — 표시 글자가 문서에 남지 않게.
        doc.text.replace(re.compile(f"{_MARK}[^{_MARK}]*{_MARK}"), "", everywhere=True)
        if fit:
            _fit_columns(doc, grown)  # 쪽 넘침을 보기 전에 맞춘다 — 열 너비가 줄 수를 바꾼다
        # 줄이 늘어 쪽보다 길어진 표는 한/글이 아래를 잘라 그린다 — 쪽을 넘어 흐르게 고친다(필요한 표만).
        flowed, still_cut = _flow_new_tables(doc, original if legacy else None)
        if flowed:
            warnings.append("TABLE_FLOWS_OVER_PAGE: 쪽보다 긴 표를 쪽을 넘어 흐르게 고침")
        receipt = doc.save(output)
        if still_cut or any("table-taller-than-page" in note for note in receipt.notices):
            warnings.append("다시 열기 전에 이미 넘치던 표는 유지했습니다. 마지막 행을 확인해 주세요.")
    return warnings


def _find(doc: HwpxDocument, tag: str) -> tuple[Any, int, int] | None:
    """*tag* 가 든 칸의 (표, 행, 열) — 첫 번째."""

    for table in doc.tables.with_nested:
        for r, row in enumerate(table.cell_map):
            for c, pos in enumerate(row):
                if pos.is_anchor and tag in (pos.cell.text or ""):
                    return table, r, c
    return None


def _grow_rows(doc: HwpxDocument, i: int, role: str, row_slots: list[str], rows: list[dict[str, Any]],
               values: dict[str, str], *, protected: list[Any], grown: list[Any]) -> list[str]:
    """표시된 행을 찾아 계획의 행 수만큼 늘리고 값을 넣는다. 경고 목록을 돌려준다. 값을 넣은 표는 *grown* 에 적는다."""

    tag = f"{_MARK}{i}."
    hit = _find(doc, tag)
    if hit is None:
        return [f"ROWS_NOT_A_TABLE_ROW: role {role!r} 의 칸 {row_slots} 이 표의 한 행에 없음"]
    table, r, _ = hit
    warnings: list[str] = []
    _keep_caption_with(doc, table)
    # 줄이 늘어나는 표는 쪽 끝에서 나뉘어야 한다. '글자처럼 취급' 표는 한/글이 나누지 않아 통째로 다음 쪽으로
    # 밀리고(앞 쪽에 띠·머리 글만 남음) 쪽보다 길면 아래가 잘린다 — 셀 단위로 나뉘는 표로 둔다.
    if not any(table.element is e for e in protected):
        if table.treat_as_char:
            table.treat_as_char = False
        if table.page_split != "CELL":
            table.page_split = "CELL"
    if not rows:
        table.delete_rows([r])
        return warnings
    grown.append(table)
    if len(rows) > 1:
        table.insert_rows(r, len(rows) - 1, copy_content=True)
    for k, row in enumerate(rows):
        for pos in table.cell_map[r + k]:
            if not pos.is_anchor:
                continue
            # 값은 자리표시가 있던 글토막(run)에 넣는다 — 그 칸의 글자 모양을 지킨다.
            for paragraph in pos.cell.paragraphs:
                for run in paragraph.runs:
                    text = run.text or ""
                    if tag in text:
                        for s in row_slots:
                            text = text.replace(f"{_MARK}{i}.{s}{_MARK}", row.get(s, ""))
                        run.text = text
        empty = [s for s in row_slots if s != "비고" and not row.get(s, "").strip()]  # 비고는 비어도 된다
        if empty:
            warnings.append(f"MARKED_ROW_EMPTY: {role} {k + 1}행 {empty} 빈칸")
    return warnings + _sum_check(role, row_slots, rows, values)


def _spread_columns(doc: HwpxDocument, i: int, role: str, col_slots: list[str], columns: list[dict[str, str]],
                    unset: list[str]) -> list[str]:
    """표시된 열을 계획의 열 수만큼 늘려 값을 넣는다. 자리표시 없는 행은 늘어난 열에 걸쳐 합치고,
    값을 주지 않은 칸의 행은 지운다. 표 폭은 그대로 두고 열을 고르게 나눈다."""

    tag = f"{_MARK}{i}."
    marks = {s: _find(doc, f"{_MARK}{i}.{s}{_MARK}") for s in col_slots}
    hit = next((h for h in marks.values() if h is not None), None)
    if hit is None:
        return [f"COLUMNS_NOT_A_TABLE_COLUMN: role {role!r} 의 칸 {col_slots} 이 표의 한 열에 없음"]
    table, _, c = hit
    _keep_caption_with(doc, table)
    width = table.width
    slot_rows = {s: h[1] for s, h in marks.items() if h is not None}
    # 칸마다 글자·문단 모양(자리표시가 있던 글토막의 것)을 먼저 잡아 둔다.
    shapes: dict[str, tuple[Any, Any]] = {}
    for s, r in slot_rows.items():
        cell = table.cell_map[r][c].cell
        para = next(p for p in cell.paragraphs if f"{_MARK}{i}.{s}{_MARK}" in (p.text or ""))
        run = next((x for x in para.runs if tag in (x.text or "")), None)
        shapes[s] = (para.para_pr_id_ref, run.char_pr_id_ref if run is not None else None)
    n = max(len(columns), 1)
    if n > 1:
        table.insert_columns(c, n - 1)
        for r, row in enumerate(table.cell_map):
            if r in slot_rows.values():
                continue
            anchors = {id(p.cell.element) for p in row[c:c + n]}
            if len(anchors) == n:  # 자리표시 없는 행: 새 열에 걸쳐 하나로
                table.merge_cells(r, c, r, c + n - 1)
        table.set_width(width)
        weights = list(table.column_widths)
        span = sum(weights[c:c + n])
        table.set_column_widths(weights[:c] + [span / n] * n + weights[c + n:])
    for k in range(n):
        col = columns[k] if columns else {}
        for s, r in slot_rows.items():
            _set_cell_lines(table.cell_map[r][c + k].cell, col.get(s, ""), *shapes[s])
    # 값을 주지 않은 위 칸의 행 → 지운다(아래에서부터).
    gone = sorted({h[1] for s in unset if (h := _find(doc, f"{_MARK}{i}.{s}{_MARK}")) is not None
                   and h[0].element is table.element}, reverse=True)
    if gone:
        table.delete_rows(gone)
    warnings: list[str] = []
    if not columns:
        warnings.append(f"MARKED_ROW_EMPTY: {role} 1열 {col_slots} 빈칸")
    for k, col in enumerate(columns):
        empty = [s for s in col_slots if not col.get(s, "").strip()]
        if empty:
            warnings.append(f"MARKED_ROW_EMPTY: {role} {k + 1}열 {empty} 빈칸")
    return warnings


def _set_cell_lines(cell: Any, text: str, para_pr: Any, char_pr: Any) -> None:
    """칸의 글을 *text* 로 바꾼다. 줄바꿈마다 같은 모양의 문단 하나."""

    lines = text.split("\n") if text else [""]
    cell.text = lines[0]
    for line in lines[1:]:
        cell.add_paragraph(line)
    for paragraph in cell.paragraphs:
        if para_pr is not None:
            paragraph.para_pr_id_ref = para_pr
        for run in paragraph.runs:
            if char_pr is not None:
                run.char_pr_id_ref = char_pr


def _place_pictures(doc: HwpxDocument, i: int, role: str, frames: list[str], files: list[Any]) -> list[str]:
    """그림 자리 칸마다 사진을 칸 크기 안에 비율을 지켜 넣는다. 파일이 없으면 칸을 비워 둔다(한/글에서 넣으시게)."""

    from ._pictures import PictureError, fit, read_picture

    def take(frame: str) -> tuple[Any, Any] | None:
        """그림 자리 표시를 지우고 (표, 그 칸의 문단)을 돌려준다."""
        mark = f"{_MARK}{i}.{frame}{_MARK}"
        hit = _find(doc, mark)
        if hit is None:
            return None
        table, r, c = hit
        paragraph = next(p for p in table.cell_map[r][c].cell.paragraphs if mark in (p.text or ""))
        for run in paragraph.runs:
            if mark in (run.text or ""):
                run.text = (run.text or "").replace(mark, "")
        return table, (r, c)

    warnings: list[str] = []
    # 사진이 그림 자리보다 적은 마지막 묶음: 남는 자리의 열을 먼저 지운다(남은 열이 표 폭을 나눠 갖는다).
    for frame, file in reversed(list(zip(frames, files))):
        if file is _UNUSED and (got := take(frame)) is not None and got[0].column_count > 1:
            got[0].delete_columns(got[1][1])
    for frame, file in zip(frames, files):
        if file is _UNUSED:
            continue
        got = take(frame)
        if got is None:
            warnings.append(f"PICTURE_NO_FRAME: role {role!r} 의 그림 자리 {frame!r} 가 표 칸에 없음")
            continue
        table, (r, c) = got
        if file is None:
            warnings.append(f"PICTURE_MISSING: {role} {frame} 사진을 받지 않아 자리를 비워 둠")
            continue
        try:
            data, fmt, w, h = read_picture(file)
        except PictureError as e:
            warnings.append(f"PICTURE_{e}: {role} {frame} {file.name}")
            continue
        cell = table.cell_map[r][c].cell
        m = cell.margins
        # 칸 안쪽(여백을 뺀 곳)에 조금 작게 — 한/글이 칸을 키우지 않게.
        pw, ph = fit(w, h, cell.width - m.left - m.right - 60, cell.height - m.top - m.bottom - 60)
        paragraph = cell.paragraphs[0]
        paragraph.add_picture(doc.media.add_image(data, fmt), width=pw, height=ph)
        _keep_caption_with(doc, table)
    return warnings


def _keep_caption_with(doc: HwpxDocument, table: Any) -> None:
    """표 바로 위의 빈 줄과 머리 글(□ 계획 대비 실적 같은)에 '다음 문단과 함께'를 건다 —
    머리 글만 쪽 끝에 남고 표가 다음 쪽으로 넘어가지 않게."""

    host = table.paragraph.element
    for section in doc.sections:
        paragraphs = list(section.paragraphs)
        idx = next((k for k, paragraph in enumerate(paragraphs) if paragraph.element is host), None)
        if idx is None:
            continue
        for paragraph in reversed(paragraphs[:idx]):
            paragraph.keep_with_next = True
            if (paragraph.text or "").strip() or list(paragraph.tables):
                break
        return


def _amount(text: str) -> int | None:
    m = _AMOUNT.match(text or "")
    return int(m.group(1).replace(",", "")) if m and m.group(1).strip(",-") else None


def _sum_check(role: str, row_slots: list[str], rows: list[dict[str, Any]], values: dict[str, str]) -> list[str]:
    """``합계`` 칸이 있으면, 모든 행이 금액(숫자)인 열의 합과 맞는지 본다 — 고치지 않고 알리기만."""

    total = _amount(values.get("합계", ""))
    if total is None:
        return []
    for s in row_slots:
        amounts = [_amount(row.get(s, "")) for row in rows]
        if rows and all(a is not None for a in amounts):
            got = sum(a for a in amounts if a is not None)
            if got != total:
                return [f"SUM_MISMATCH: {role} {s} 열을 더하면 {got:,}인데 합계 칸은 {total:,}"]
            return []
    return []


__all__ = ["register", "roles", "make"]
