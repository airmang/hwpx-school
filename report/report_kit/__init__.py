"""보고서·계획서 킷 — 자리표시를 적은 한/글 견본으로 문서를 만든다.

서식은 견본이 정한다. 이 패키지는 python-hwpx-automation 공개 API
(`office.authoring.design`)를 부르는 손일 뿐, 색·글꼴·위계를 알지 못한다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from hwpx import HwpxDocument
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


def make(plan: dict[str, Any], kit_dir: str | Path, output: str | Path) -> dict[str, Any]:
    """계획(블록 목록)을 킷 위에 조립해 *output* 에 저장하고 결과를 돌려준다.

    블록 = ``{"role": "1단계", "text": "추진 근거"}`` 또는
    ``{"role": "띠", "values": {"번호": "Ⅰ", "제목": "추진 배경"}}`` 또는 행이 늘어나는 표
    ``{"role": "예산표", "rows": [{"항목": "강사비", "금액": "300,000"}, …], "values": {"합계": "300,000"}}``.
    ``rows`` 는 견본 표에서 그 칸들의 자리표시가 든 행을 한 줄에 하나씩 복제해 채운다.
    """

    profile = Profile.load(kit_dir)
    slots: dict[str, list[str]] = profile.manifest.get("slots", {})
    blocks: list[dict[str, Any]] = []
    grow: dict[int, tuple[str, list[str], list[dict[str, Any]], dict[str, str]]] = {}
    for i, block in enumerate(plan["blocks"]):
        block = dict(block)
        rows = block.pop("rows", None)
        if rows is not None:
            role = block.get("role", "")
            rows = [{str(k): "" if v is None else str(v) for k, v in row.items()} for row in rows]
            values = {str(k): str(v) for k, v in (block.get("values") or {}).items()}
            # 행 칸 = 행에 적힌 칸 + values 로 주지 않은 칸(``합계`` 는 늘 표 밖 칸이다).
            row_slots = [s for s in slots.get(role, [])
                         if any(s in row for row in rows) or (s not in values and s != "합계")]
            row_slots += [k for row in rows for k in row if k not in row_slots]  # 모르는 칸 → 조립이 거절한다
            block["values"] = values | {s: f"{_MARK}{i}.{s}{_MARK}" for s in row_slots}
            grow[i] = (role, row_slots, rows, values)
        blocks.append({"type": "paragraph", **block})
    result = compose({"profile": profile.id, "blocks": blocks}, profile=profile, output_path=output)
    out = result.to_dict() | {"visualComplete": None}
    if grow and out.get("ok"):
        out["warnings"] = list(out.get("warnings") or []) + _grow_rows(Path(output), grow)
    return out


def _grow_rows(output: Path, grow: dict[int, tuple[str, list[str], list[dict[str, Any]], dict[str, str]]]) -> list[str]:
    """조립된 문서에서 표시된 행을 찾아 계획의 행 수만큼 늘리고 값을 넣는다. 경고 목록을 돌려준다."""

    warnings: list[str] = []
    with HwpxDocument.open(output) as doc:
        for i, (role, row_slots, rows, values) in grow.items():
            tag = f"{_MARK}{i}."
            hit = next(
                ((table, r) for table in doc.tables.with_nested for r, row in enumerate(table.cell_map)
                 if any(pos.is_anchor and tag in (pos.cell.text or "") for pos in row)),
                None,
            )
            if hit is None:
                warnings.append(f"ROWS_NOT_A_TABLE_ROW: role {role!r} 의 칸 {row_slots} 이 표의 한 행에 없음")
                continue
            table, r = hit
            _keep_caption_with(doc, table)
            # 줄이 늘어나는 표는 쪽 끝에서 나뉘어야 한다. '글자처럼 취급' 표는 한/글이 나누지 않아 통째로 다음 쪽으로
            # 밀리고(앞 쪽에 띠·머리 글만 남음) 쪽보다 길면 아래가 잘린다 — 셀 단위로 나뉘는 표로 둔다.
            if table.treat_as_char:
                table.treat_as_char = False
            if table.page_split != "CELL":
                table.page_split = "CELL"
            if not rows:
                table.delete_rows([r])
                continue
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
            warnings += _sum_check(role, row_slots, rows, values)
        # 남은 표시가 있으면(행이 아닌 곳에 둔 칸) 비워서 내보낸다 — 표시 글자가 문서에 남지 않게.
        doc.text.replace(re.compile(f"{_MARK}[^{_MARK}]*{_MARK}"), "", everywhere=True)
        # 줄이 늘어 쪽보다 길어진 표는 한/글이 아래를 잘라 그린다 — 쪽을 넘어 흐르게 고친다(필요한 표만).
        if doc.tables.fix_page_overflow():
            warnings.append("TABLE_FLOWS_OVER_PAGE: 쪽보다 긴 표를 쪽을 넘어 흐르게 고침")
        doc.save(output)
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
