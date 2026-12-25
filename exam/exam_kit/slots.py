"""FrontMatter + 파생값 → 머리 값 채움. 두 방식이고 한 킷이 함께 쓸 수 있다(킷이 정한다).
- 누름틀: kit.slots(슬롯 이름 → 누름틀 id) + 출제교사 셀(kit.teacher_cell).
- 글자 자리: kit.text_slots — 결재 표 칸·유의 상자·꼬리말 문단의 글에서 정규식으로 찾아 바꾼다.
"""

from __future__ import annotations

import difflib
import re

from hwpx.document import HwpxDocument
from hwpx.errors import HwpxValueError

from .frontmatter import FrontMatter
from .kit import Kit, admin_paragraphs, admin_tables
from .read import nested_raw, t_text, table_paragraphs

_빨강 = "#FF0000"


def _set_para_text(p, text: str) -> None:
    """첫 run의 charPr를 지키고 본문을 text 하나로 바꾼다 — 공개 API: 둘째 run부터 지우고(run.remove) 첫 run의 글을
    run.text로. B13(결정 전): 옛 판(next7/all)은 첫 run의 hp:t를 모두 지우고 새 hp:t 하나를 붙였다 — 공개 run.text는
    첫 hp:t에 글을 쓰고 나머지 hp:t는 비워 남기며, 그 문단의 줄 캐시를 지운다."""
    runs = p.runs
    if not runs:
        p.add_run(text)
        return
    for extra in runs[1:]:
        extra.remove()
    runs[0].text = text


def _fmt_points(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}"


def _needs_black_twin(style, *, upright: bool) -> bool:
    if style.attributes.get("textColor") == _빨강:
        return True
    return upright and "italic" in style.child_attributes


def _black_twin(doc: HwpxDocument, charpr_id: str, *, upright: bool = False) -> str:
    """charpr_id가 빨강이면(upright=True면 기울임까지 있으면) 검정(+정자체) 쌍둥이의 id를 돌려준다 — 공개
    ``styles.ensure_run(base_char_pr_id_ref=, color="#000000", italic=False)``(같은 모양이 있으면 그것, 없으면 새 id).

    fill_form_field는 채운 값 run의 charPr을 그 값을 감싸는 run에 맞춘다 — 대개는 검정이라 자연히 정리되지만, 원본
    양식에서 감싸는 run 자체가 빨강인 슬롯(선택형_문항수·선택형_만점·총쪽수)은 채워도 빨강으로 남는다. upright=True(출제교사
    이름 run 전용)는 기울임도 끈다(정자체). B11(소유자 결정 전) — 옛 판은 요소 술어로 쌍둥이를 찾고 textColor·hh:italic만
    고쳤다(next7/all)."""
    src = doc.styles.char_property(charpr_id)
    if src is None or not _needs_black_twin(src, upright=upright):
        return charpr_id
    return doc.styles.ensure_run(base_char_pr_id_ref=charpr_id, color="#000000", italic=False if upright else None)


def _unred(doc: HwpxDocument, run, *, upright: bool = False) -> None:
    """공개 run의 글자 모양을 검정 쌍둥이로(누름틀 값 run·출제교사 이름 run)."""
    cpid = run.char_pr_id_ref
    black = _black_twin(doc, cpid, upright=upright)
    if black != cpid:
        run.char_pr_id_ref = black


def _field_value_runs(p0, field_id: str) -> list:
    """p0 하나 또는 문단 목록(관리 구역 전체 — 유의 상자의 선택형·총쪽수 누름틀은 문단 1에 있다)."""
    for top in (p0 if isinstance(p0, (list, tuple)) else [p0]):
        got = _field_value_runs_one(top, field_id)
        if got:
            return got
    return []


def _field_value_runs_one(p0, field_id: str) -> list:
    """p0(과 그 안 문단)에서 id가 field_id인 누름틀 시작(fieldBegin)을 찾아, 그 run 다음부터 다음 컨트롤(=fieldEnd) 전까지
    글자가 있는 run들 — 그 필드가 화면에 보여주는 값. 없으면 [].

    fieldBegin의 id는 옛 판처럼 id → fieldid → name 차례로 읽는다. fieldBegin 자신이 든 run(및 fieldEnd가 든 run)은
    화면에 보이지 않는 빈 칸(공백)뿐이라 글자 판정에서 자연히 빠진다. 글자 판정은 옛 판처럼 run의 hp:t마다 첫 글(조각
    앞)이 공백이 아닌가로 한다."""
    for para in [p0, *(place.paragraph for place in p0.iter_paragraphs())]:
        runs = para.runs
        for i, run in enumerate(runs):
            if not any(it.kind == "field_begin" and (it.attribute("id") or it.attribute("fieldid") or it.attribute("name"))
                       == field_id for it in run.content):
                continue
            값_run: list = []
            # python-hwpx 7.0의 fill은 값을 fieldBegin이 든 run 안(begin과 end 사이 hp:t)에 쓴다 — 그 run이 빨강
            # (선택형_문항수·선택형_만점·총쪽수)이면 값이 빨강으로 찍힌다(학교 검토 의견 '진하게, 검정색').
            if _값_든_시작_run(run, field_id):
                값_run.append(run)
            for nxt in runs[i + 1:]:
                if any(it.container == "ctrl" for it in nxt.content):
                    break  # 다음 컨트롤(=fieldEnd)에 도달
                if any(_t_첫_글(nxt, k).strip() for k in {it.child_index for it in nxt.content if it.container == "t"}):
                    값_run.append(nxt)
            return 값_run
    return []


def _값_든_시작_run(run, field_id: str) -> bool:
    """run 안에서 id가 field_id인 fieldBegin 뒤, fieldEnd 전에 공백 아닌 글이 있는가."""
    안 = False
    for it in run.content:
        if it.kind == "field_begin" and (it.attribute("id") or it.attribute("fieldid") or it.attribute("name")) == field_id:
            안 = True
        elif it.kind == "field_end":
            if 안:
                return False
        elif 안 and it.container == "t" and it.kind == "text" and it.text.strip():
            return True
    return False


def _t_첫_글(run, child_index: int) -> str:
    """run의 child_index번 hp:t의 첫 글 — 그 안 첫 조각이 글이면 그 글(옛 ``t.text``), 표시·글리프로 시작하면 ''."""
    first = next(it for it in run.content if it.container == "t" and it.child_index == child_index)
    return first.text if first.kind == "text" else ""


def slot_values(fm: FrontMatter, *, question_count: int, total_points: float, page_count: int | None) -> dict[str, str | None]:
    시행, 대상, 인쇄 = fm.시행_분해(), fm.대상_분해(), fm.인쇄_분해()
    return {
        "과목": fm.과목, "과목코드": fm.과목코드,
        "월": 시행["월"], "일": 시행["일"], "요일": 시행["요일"], "교시": 시행["교시"],
        "학년": 대상["학년"], "반_시작": 대상["반_시작"], "반_끝": 대상["반_끝"],
        "인쇄매수": 인쇄["인쇄매수"], "묶음": 인쇄["묶음"],
        "머리_학년": str(fm.학년), "머리_학기": str(fm.학기), "머리_차": str(fm.차), "머리_과목": fm.과목,
        "선택형_문항수": str(question_count), "선택형_만점": _fmt_points(total_points),
        "논술형_문항수": None, "논술형_만점": None,
        "총쪽수": None if page_count is None else str(page_count),
    }


def _fill_teacher(doc: HwpxDocument, kit: Kit, name: str) -> None:
    결재란 = next(t for t in admin_tables(doc, kit) if kit.teacher_cell["label"] in t_text(table_paragraphs(t)))
    cell = next(c for row in 결재란.rows for c in row.cells if kit.teacher_cell["label"] in t_text(c.paragraphs))
    ps = list(cell.paragraphs)
    if len(ps) < 2:
        raise ValueError("출제교사 셀 문단이 2개 미만")
    _set_para_text(ps[1], kit.teacher_cell["template"].format(name=name))
    if ps[1].runs:  # _set_para_text가 남긴 단 하나의 run — 자리표시 charPr(빨강·기울임)를 그대로 물려받는다
        _unred(doc, ps[1].runs[0], upright=True)  # 출제교사 이름은 정자체로(09-23 요청)
    for extra in ps[2:]:
        _set_para_text(extra, "")
    doc.sections[0].mark_dirty()


# ---- 글자 자리 슬롯 -------------------------------------------------------------

def _slot_paragraphs(doc: HwpxDocument, kit: Kit, where: dict) -> list:
    """슬롯 위치 → 문단(공개 Paragraph). admin_table_with+cell(+para) · notice · footer_with · header_with.
    표는 관리 구역(문단 0 ~ admin.paragraph)의 최상위 표에서 찾는다."""
    tables = admin_tables(doc, kit)
    if "admin_table_with" in where:
        tbl = next(t for t in tables if where["admin_table_with"] in t_text(table_paragraphs(t)))
        row, col = where["cell"]
        tc = next(c for r in tbl.rows for c in r.cells if c.address == (row, col))
        ps = list(tc.paragraphs)
        return [ps[where["para"]]] if "para" in where else ps
    if where.get("notice"):
        tbl = next(t for t in tables if kit.admin["notice_table_with"] in t_text(table_paragraphs(t)))
        return [p for tr in tbl.rows for tc in tr.cells for p in tc.paragraphs]
    if "footer_with" in where:
        # 한/글이 읽는 꼬리말(컨트롤 안 이야기)만 — 6.x가 구역 설정 안에 남긴 사본은 한/글이 읽지 않는다(본체 문서).
        return [p for f in doc.page.footers() if where["footer_with"] in "".join(x.text for x in f.paragraphs)
                for p in f.paragraphs]
    if "header_with" in where:
        # 머리말은 제목이 표 칸 안에 있기도 하다 — 표 칸 글까지 보고 고른다(바꾸는 곳은 머리말의 맨 위 문단)
        return [p for h in doc.page.headers() if where["header_with"] in nested_raw(h.paragraphs)
                for p in h.paragraphs]
    raise ValueError(f"글자 자리 슬롯 위치를 모른다: {where}")


def _run_at(p, at: int):
    """문단 글자 자리 at의 글자를 품은 런(at이 끝이면 마지막 글 런)."""
    pos, last = 0, None
    for r in p.runs:
        n = len(r.text)
        if n and pos <= at < pos + n:
            return r
        if n:
            last = r
        pos += n
    return last


#: 글자로 세는 조각 — 그 밖의 조각(누름틀 시작·끝, 컨트롤, 개체, 표시)은 글자 수 0으로 offset 자리에 선다.
_글자_조각 = frozenset({"text", "tab", "line_break", "nb_space", "fw_space", "hyphen"})
_변경_추적 = frozenset({"insert_begin", "insert_end", "delete_begin", "delete_end"})


def _거부(code: str, a: int, b: int, 무엇: str, 고칠_법: str, **더) -> HwpxValueError:
    return HwpxValueError(f"글자 자리 슬롯 {a}..{b}에 {무엇} — 문단을 바꾸지 않았다", code=code,
                          context={"start": a, "end": b, **더}, suggestion=고칠_법)


def _check_replaceable(p, a: int, b: int) -> None:
    """[a, b)를 지울 수 있는지 쓰기 전에 본다 — 본체 delete_range가 거부하는 자리를 같은 오류 코드로 미리 거부한다.

    replace_across는 넣기(insert_text)와 지우기(delete_range) 두 호출이라, 지우기가 거부되면 넣은 글이 문단에 남았다.
    넣은 글은 a 자리의 조각들 뒤에 들어가므로 넣은 뒤 [a+n, b+n)의 안쪽은 넣기 전 (a, b)의 안쪽과 같은 조각이다.
    거부: 안쪽(a < offset < b)의 누름틀 한쪽 끝(paragraph-range-splits-field), 그 밖의 컨트롤·개체
    (paragraph-range-holds-objects), 변경 추적 표시(paragraph-range-splits-mark), b 뒤에서 끝나 시작을 b의 탭(런
    바로 아래 hp:tab)으로 옮겨야 할 형광펜(paragraph-range-splits-mark), 경계에 걸친 나눌 수 없는 글 조각(paragraph-split-inside-element)."""
    조각 = [it for run in p.runs for it in run.content]
    시작: list[str] = []
    끝: list[str] = []
    for i, it in enumerate(조각):
        if it.kind in _글자_조각:
            continue
        if it.kind == "unknown" and it.container == "t" and it.text:
            lo, hi = it.offset, it.offset + len(it.text)
            if lo < a < hi or lo < b < hi:
                raise _거부("paragraph-split-inside-element", a, b, f"나눌 수 없는 글 조각({it.name})이 걸쳐 있다",
                            "찾을 글(find)이 그 조각을 통째로 담거나 비켜 가게 킷을 고친다.", element=it.name)
            continue
        if not a < it.offset < b or it.kind == "section_properties":
            continue
        if it.kind == "field_begin":
            시작.append(it.attribute("id") or "")
        elif it.kind == "field_end":
            끝.append(it.attribute("beginIDRef") or "")
        elif it.kind in _변경_추적:
            raise _거부("paragraph-range-splits-mark", a, b, "변경 추적 표시가 있다",
                        "변경 추적을 먼저 받아들이거나 되돌린다.", mark=it.kind)
        elif it.kind == "markpen_begin":
            # b 뒤에서 끝나는 형광펜은 시작이 b로 옮겨진다 — b 글자가 hp:t 밖(런 바로 아래)에 쓴 탭이면 본체가 거부한다
            짝 = next((x for x in 조각[i + 1:] if x.kind == "markpen_end"), None)
            런_탭 = any(x.kind == "tab" and x.container == "run" and x.offset == b for x in 조각)
            if 짝 is not None and 짝.offset > b and 런_탭:
                raise _거부("paragraph-range-splits-mark", a, b, "형광펜이 탭에서 시작해야 한다",
                            "형광펜을 먼저 지우거나 찾을 글이 형광펜을 통째로 담게 한다.", mark=it.kind)
        # 그 밖의 hp:t 안 표시(형광펜 끝·차례 표시)는 본체가 범위와 함께 옮기거나 지운다(거부 아님).
        # 컨트롤·개체는 아래에서 모아 본다.
    for fid in 시작:
        if fid not in 끝:
            raise _거부("paragraph-range-splits-field", a, b, f"누름틀(id {fid})의 한쪽 끝만 있다",
                        "찾을 글(find)이 누름틀을 통째로 담거나 비켜 가게 킷을 고친다.", field=fid)
    for fid in 끝:
        if fid not in 시작:
            raise _거부("paragraph-range-splits-field", a, b, f"누름틀(id {fid})의 한쪽 끝만 있다",
                        "찾을 글(find)이 누름틀을 통째로 담거나 비켜 가게 킷을 고친다.", field=fid)
    안쪽 = [it.kind for it in 조각
            if it.kind not in _글자_조각 and it.container != "t" and it.kind != "section_properties"
            and a < it.offset < b]
    if 안쪽:
        raise _거부("paragraph-range-holds-objects", a, b, f"컨트롤·개체가 있다({', '.join(안쪽)})",
                    "찾을 글(find)이 컨트롤·개체를 비켜 가게 킷을 고친다.", kinds=안쪽)


def replace_across(p, rx: re.Pattern, new: str, *, unmark: bool = False) -> bool:
    """문단의 실제 글(`paragraph.text` — 탭·줄 바꿈 포함)에서 rx를 한 번 찾아 new로 바꾼다. 바뀐 글은 찾은 자리가
    시작하는 런의 글자 모양으로 그 자리에 들어가고, 찾은 글은 지운다(본체 insert_text·delete_range). 못 찾으면 False.

    찾은 자리 안쪽에 누름틀의 한쪽 끝·컨트롤·개체·변경 추적 표시가 있으면 쓰기 전에 본체와 같은 코드의
    HwpxValueError로 거부하고 문단을 조금도 바꾸지 않는다(_check_replaceable)."""
    m = rx.search(p.text)
    if m is None:
        return False
    a, b = m.span()
    _check_replaceable(p, a, b)
    run = _run_at(p, a)
    pr = {"char_pr_id_ref": run.char_pr_id_ref} if run is not None else {}
    if unmark and b > a:
        # 지우고 넣는다 — 찾은 글만 덮던 형광펜(서식의 '고칠 자리' 표시)은 지우기와 함께 비어 사라진다(본체 delete_range)
        p.delete_range(a, b)
        if new:
            p.insert_text(a, new, **pr)
        return True
    if new:
        p.insert_text(a, new, **pr)
    if b > a:
        p.delete_range(a + len(new), b + len(new))
    return True


def _fill_names(slot: dict) -> list[str]:
    """글자 자리 슬롯의 fill 틀이 쓰는 값 이름들."""
    return re.findall(r"{([^{}]*)}", slot["fill"])


def slot_value(slot: dict, values: dict[str, str | None], fm: FrontMatter) -> str | None:
    """슬롯 fill 틀을 values로 채운다 — 쓰인 값 가운데 None(미확정)이 있으면 None(그 슬롯은 건드리지 않는다)."""
    vals = dict(values)
    if "each" in slot:  # 여러 명(출제교사): 이름마다 each 틀, join으로 잇는다
        vals[slot["name"]] = slot.get("join", ", ").join(slot["each"].format(name=n) for n in fm.teachers())
    keys = _fill_names(slot)
    if any(vals.get(k) is None for k in keys):
        return None
    return slot["fill"].format(**{k: vals[k] for k in keys})


def fill_text_slots(doc: HwpxDocument, kit: Kit, fm: FrontMatter, values: dict[str, str | None]) -> dict[str, str | None]:
    """kit.text_slots를 차례로 채운다 — 슬롯 이름 → 채운 글(미확정이면 None). 찾을 글이 위치에 없으면 '양식이 바뀌었다'.
    찾은 글이 누름틀의 한쪽 끝·컨트롤·개체와 겹치면 replace_across가 그 문단을 바꾸기 전에 HwpxValueError로 거부하고
    조판 전체가 멈춘다(앞서 채운 슬롯은 이 문서에 남는다 — build·patch는 그 문서를 저장하지 않는다)."""
    out: dict[str, str | None] = {}
    for slot in kit.text_slots:
        new = slot_value(slot, values, fm)
        out[slot["name"]] = new
        if new is None:
            continue
        rx = re.compile(slot["find"])
        # 위치 안에서 맞는 문단은 모두 바꾼다 — 같은 꼬리말이 두 벌(secPr 안·컨트롤 안) 적힌 서식도 있다
        hits = [replace_across(p, rx, new, unmark=kit.admin.get("unmark", False))
                for p in _slot_paragraphs(doc, kit, slot["where"])]
        if not any(hits):
            raise ValueError(f"양식이 바뀌었다: 글자 자리 슬롯 {slot['name']!r}의 {slot['find']!r}가 {slot['where']}에 없다")
    doc.sections[0].mark_dirty()
    return out


def _fill_regex(fill: str) -> re.Pattern:
    """슬롯 fill 틀 → 값을 되읽는 정규식 — `{이름}` 자리는 이름 붙은 묶음, 나머지 글은 그대로. 같은 이름이 두 번이면 둘째는 되참조."""
    seen: set[str] = set()
    out, pos = [], 0
    for m in re.finditer(r"{(\w+)}", fill):
        out.append(re.escape(fill[pos:m.start()]))
        name = m.group(1)
        out.append(f"(?P={name})" if name in seen else f"(?P<{name}>.+?)")
        seen.add(name)
        pos = m.end()
    out.append(re.escape(fill[pos:]))
    return re.compile("".join(out) + "$")


def read_text_slots(doc: HwpxDocument, kit: Kit) -> dict[str, str]:
    """fill_text_slots의 거꾸로 — 위치의 글에서 find로 찾은 글을 fill 틀로 되읽어 값 이름 → 값. 못 찾은 슬롯은 넘어간다
    (역변환이 그 머리 값을 '읽지 못함'으로 다룬다). 같은 값을 두 슬롯이 가지면 먼저 읽은 것."""
    out: dict[str, str] = {}
    for slot in kit.text_slots:
        rx = re.compile(slot["find"])
        try:
            paras = _slot_paragraphs(doc, kit, slot["where"])
        except (StopIteration, ValueError, IndexError):
            continue
        for p in paras:
            m = rx.search(p.text)
            if not m:
                continue
            got = _fill_regex(slot["fill"]).match(m.group(0))
            if got:
                for k, v in got.groupdict().items():
                    out.setdefault(k, v.strip())
            break
    return out


def _text_values(fm: FrontMatter, *, question_count: int, total_points: float, page_count: int | None) -> dict:
    시행, 대상, 인쇄 = fm.시행_분해(), fm.대상_분해(), fm.인쇄_분해()
    return {"학년도": str(fm.학년도), "학년": str(fm.학년), "학기": str(fm.학기), "차": str(fm.차), "과목": fm.과목,
            # 미정(초안)은 자리표시를 그대로 찍는다 — 양식의 예시 값이 진짜 값처럼 남지 않게
            "월": 시행["월"] or "__", "일": 시행["일"] or "__", "요일": 시행["요일"] or "_", "교시": 시행["교시"] or "_",
            "만점": _fmt_points(fm.만점), "선택형_만점": _fmt_points(total_points), "문항수": str(question_count),
            "출제교사": ", ".join(fm.teachers()),
            "총쪽수": None if page_count is None else str(page_count),
            # 양면 인쇄 장 수 = ⌈면 수 ÷ 2⌉ (유의 상자 '시험지 - ○장 ○면')
            "양면장수": None if page_count is None else str((page_count + 1) // 2),
            # 결재란·제목 칸의 선택 머리 값(원고에 그 키가 없으면 미확정 — 그 슬롯은 건드리지 않는다)
            "과목코드": fm.과목코드, "반_시작": 대상["반_시작"] or "_", "반_끝": 대상["반_끝"] or "_",
            "인쇄매수": 인쇄["인쇄매수"] or "__", "묶음": 인쇄["묶음"] or "_",
            "인쇄합계": (str(int(인쇄["인쇄매수"]) * int(인쇄["묶음"])) if 인쇄["인쇄매수"] and 인쇄["묶음"] else "__")}


def read_total_pages(doc: HwpxDocument, kit: Kit) -> str | None:
    """문서에 적힌 총쪽수 — 누름틀(kit.slots) 또는 글자 자리 슬롯 '총쪽수'의 read 정규식. 킷에 총쪽수 자리가 없으면
    None(꼬리말이 한/글 자동 쪽 번호 '전체 쪽'을 쓰는 양식 — 채울 것도 견줄 것도 없다)."""
    if "총쪽수" in kit.slots:
        return {f.field_id: f.value for f in doc.fields.all}.get(kit.slots["총쪽수"], "")
    slot = next((s for s in kit.text_slots if s["name"] == "총쪽수"), None)
    if slot is None:
        return None
    rx = re.compile(slot["read"])
    paras = _slot_paragraphs(doc, kit, slot["where"])
    for p in paras:
        m = rx.search(p.text)
        if m:
            return m.group(1)
    if any(_holds_total_page(p) for p in paras):  # auto_total_pages가 한/글 자동 '전체 쪽 수'로 바꿨다 — 견줄 숫자가 없다
        return None
    return ""


def _holds_total_page(p) -> bool:
    """문단에 한/글 자동 번호 '전체 쪽 수'(hp:autoNum numType=TOTAL_PAGE)가 있나."""
    return any(it.kind == "auto_number" and getattr(it.object, "kind", None) == "TOTAL_PAGE"
               for run in p.runs for it in run.content)


def auto_total_pages(doc: HwpxDocument, kit: Kit) -> list[str]:
    """렌더 없이 조판할 때(브라우저 등) — 글자 자리 슬롯 '총쪽수'의 숫자를 한/글 자동 번호 '전체 쪽 수'(TOTAL_PAGE)로
    바꾼다. 한/글이 열 때 스스로 세므로 '(1쪽 중 2쪽)'처럼 양식 숫자가 남지 않는다. 숫자를 지운 자리에 넣어 그 글자 모양을
    따른다(python-hwpx `paragraph.add_auto_number`). 렌더 루프(layout.settle)가 숫자를 채우는 길에서는 부르지 않는다.

    바꾸지 못한 것을 선생님께 알릴 말로 돌려준다(빈 목록 = 다 바꿨다): 앞쪽(kit.front_pages)이 쪽 번호에 들지 않는 양식
    (자동 번호는 모든 쪽을 센다), 총쪽수가 누름틀인 양식, 쪽 수에 기대는 다른 글자 자리(유의 상자 '○장 ○면' 등)."""
    notes: list[str] = []
    slot = next((s for s in kit.text_slots if s["name"] == "총쪽수"), None)
    if "총쪽수" in kit.slots:
        notes.append("총쪽수가 누름틀인 양식이라 자동 번호로 바꾸지 않았다 — 한/글에서 쪽수를 확인해 채워야 한다")
    elif slot is not None and kit.front_pages:
        notes.append(f"앞쪽 {kit.front_pages}쪽이 쪽 번호에 들지 않는 양식이라 자동 '전체 쪽 수'를 쓸 수 없다"
                     " — 한/글에서 쪽수를 확인해 채워야 한다")
    elif slot is not None:
        rx = re.compile(slot["read"])
        바꿈 = 0
        for p in _slot_paragraphs(doc, kit, slot["where"]):
            m = rx.search(p.text)
            if m is None:
                continue
            a, b = m.span(1)
            _check_replaceable(p, a, b)
            p.delete_range(a, b)
            p.add_auto_number("TOTAL_PAGE", offset=a)
            바꿈 += 1
        if not 바꿈 and not any(_holds_total_page(p) for p in _slot_paragraphs(doc, kit, slot["where"])):
            raise ValueError(f"양식이 바뀌었다: 글자 자리 슬롯 '총쪽수'의 {slot['read']!r}가 {slot['where']}에 없다")
        doc.sections[0].mark_dirty()
    notes += [f"'{s['name']}' 자리는 쪽수에 기대어 한/글에서 쪽수를 확인해 채워야 한다" for s in _page_slots(kit)]
    return notes


def _all_values(fm: FrontMatter, **counts) -> tuple[dict[str, str | None], dict[str, str | None]]:
    """(누름틀 값, 글자 자리 값) — 두 방식이 같은 이름을 모두 안다. 한쪽에만 있는 이름은 다른 쪽 값을 쓰고, 둘 다 있으면
    제 방식의 값이다(미정이면 누름틀은 None으로 자리표시를 남기고, 글자 자리는 `__`를 찍는다)."""
    필드, 글자 = slot_values(fm, **counts), _text_values(fm, **counts)
    return {**글자, **필드}, {**필드, **글자}


# 원고 머리 키 이름을 그대로 쓴 틀 — 값은 나뉘어 있으므로 나눈 이름으로 쓰는 틀을 알려 준다
_머리_키_틀 = {"시행": "{월}월 {일}일 ({요일}) {교시}교시", "대상": "{학년}학년 {반_시작}반~{반_끝}반",
             "인쇄": "{인쇄매수}매 * {묶음}묶음"}
_빈_머리 = FrontMatter(양식="", 학년도=0, 학년=0, 학기=0, 차=0, 과목="", 과목코드=None, 시행="__월 __일 (_) _교시",
                    대상=None, 인쇄=None, 출제교사="")


def value_names() -> list[str]:
    """누름틀 `slots`의 이름과 글자 자리 `fill` 틀의 `{이름}`으로 쓸 수 있는 값 이름 전부."""
    return sorted(_all_values(_빈_머리, question_count=0, total_points=0.0, page_count=None)[0])


def unknown_slot_names(kit: Kit) -> list[str]:
    """킷이 엔진이 모르는 값 이름을 쓴 자리 → 고칠 말. 그 자리는 채워지지 않아 양식의 예시 값이 남는다(등록·조판 때 알린다)."""
    아는 = value_names()

    def 안내(name: str, 틀: bool) -> str:
        if name in _머리_키_틀:
            쓸 = _머리_키_틀[name]
            return f"나눈 이름으로 쓴다: {쓸 if 틀 else ', '.join(re.findall(r'{(.+?)}', 쓸))}"
        비슷 = difflib.get_close_matches(name, 아는, n=3)
        return (f"비슷한 이름: {', '.join(비슷)} · " if 비슷 else "") + f"쓸 수 있는 이름: {', '.join(아는)}"

    out = [f"누름틀 {name!r}: 모르는 칸 이름이라 채우지 못한다 — {안내(name, False)}"
           for name in kit.slot_ids() if name not in 아는]
    for slot in kit.text_slots:
        더 = {slot["name"]} if "each" in slot else set()
        out += [f"글자 자리 {slot['name']!r}: 모르는 칸 이름 {{{name}}}이라 채우지 못하고 양식 글이 남는다 — {안내(name, True)}"
                for name in dict.fromkeys(_fill_names(slot)) if name not in 아는 and name not in 더]
        쓴 = set(_fill_names(slot))
        if 쓴 & _쪽_이름 and 쓴 - _쪽_이름:  # 쪽 수는 렌더 뒤에 따로 채워 다른 값과 한 틀에 두지 못한다
            out.append(f"글자 자리 {slot['name']!r}: {{총쪽수}}·{{양면장수}}를 다른 값과 한 틀에 써서 채우지 못하고 양식 글이 남는다"
                       " — 쪽 수 자리를 따로 나눈다")
    return out


def unfilled_slots(kit: Kit, fm: FrontMatter) -> list[str]:
    """이번 원고로는 채우지 못하는 자리 → 알릴 말. 원고 머리에 그 값의 키가 아예 없는 것만이다 — `__`로 적은 미정은 초안
    표시(verify M7c)가, 모르는 이름은 unknown_slot_names가, 쪽 수는 렌더 루프가 맡는다."""
    없는 = {}
    if fm.과목코드 is None:
        없는["과목코드"] = "과목코드"
    if fm.대상 is None:
        없는 |= dict.fromkeys(("반_시작", "반_끝"), "대상")
    if fm.인쇄 is None:
        없는 |= dict.fromkeys(("인쇄매수", "묶음", "인쇄합계"), "인쇄")
    누름틀_없는 = 없는 | ({"학년": "대상"} if fm.대상 is None else {})
    자리 = [(name, [누름틀_없는[name]]) for name in kit.slot_ids() if name in 누름틀_없는]
    자리 += [(slot["name"], [없는[n] for n in _fill_names(slot) if n in 없는]) for slot in kit.text_slots]
    return [f"'{name}' 자리를 채우지 못했다 — 원고 머리에 {', '.join(dict.fromkeys(키))} 줄이 없다"
            for name, 키 in 자리 if 키]


def fill_slots(doc: HwpxDocument, kit: Kit, fm: FrontMatter, *, question_count: int,
               total_points: float, page_count: int | None = None) -> dict[str, str]:
    """글자 자리(kit.text_slots)를 먼저 — 찾을 글(find)은 채우기 전 양식 글 기준이다 — 그다음 누름틀(kit.slots)·출제교사 칸."""
    values, tv = _all_values(fm, question_count=question_count, total_points=total_points, page_count=page_count)
    채움: dict[str, str] = {}
    if kit.text_slots:
        채움 = {k: v for k, v in fill_text_slots(doc, kit, fm, tv).items() if v is not None}
    for slot, fid in kit.slot_ids().items():
        v = values.get(slot)
        if v is None:
            continue
        doc.fields.fill(v, field_id=fid)
        채움[slot] = v
        # fill_form_field는 값 run의 charPr을 감싸는 run에 맞추는데, 원본 양식에서 감싸는
        # run 자체가 빨강인 슬롯(선택형_문항수·선택형_만점·총쪽수)은 채워도 빨강으로 남는다.
        # 방금 채운 슬롯만 손보고, 아직 안 채운(초안) 자리표시는 건드리지 않는다 — 빨강은
        # verify.py의 초안 경고가 쓰는 신호다.
        for run in _field_value_runs(admin_paragraphs(doc, kit), fid):
            _unred(doc, run)
    if fm.대상_목록 and "반_시작" in 채움 and "반_끝" in 채움:
        _반_사이_쉼표(doc, kit, kit.slot_ids()["반_시작"])
    if kit.teacher_cell is not None:
        _fill_teacher(doc, kit, fm.출제교사)
    doc.sections[0].mark_dirty()
    return 채움


_반_사이 = re.compile(r"^반\s*[~∼]")


def _반_사이_쉼표(doc: HwpxDocument, kit: Kit, fid: str) -> None:
    """반 목록 대상 — 반_시작 누름틀 끝 바로 뒤 양식 글 '반~'을 ','로('1,2,…,9' + ',' + '10' + '반').
    못 찾으면 멈춘다(양식이 '[시작]반~[끝]반' 꼴이 아니면 목록을 쓸 수 없다). run의 XML 자식 차례로 본다
    (hp:ctrl/hp:fieldEnd 다음 형제 hp:t)."""
    def local(el) -> str:
        return el.tag.rsplit("}", 1)[-1]

    for top in admin_paragraphs(doc, kit):
        for para in [top, *(place.paragraph for place in top.iter_paragraphs())]:
            for run in para.runs:
                kids = list(run.element)
                for i, el in enumerate(kids):
                    if local(el) == "ctrl" and any(local(c) == "fieldEnd" and c.get("beginIDRef") == fid for c in el):
                        nxt = next((x for x in kids[i + 1:] if local(x) == "t"), None)
                        if nxt is None or not _반_사이.match(nxt.text or ""):
                            raise ValueError("대상 반 목록: 반_시작 누름틀 뒤에 양식 글 '반~'이 없다")
                        nxt.text = _반_사이.sub(",", nxt.text, count=1)
                        return
    raise ValueError("대상 반 목록: 반_시작 누름틀 끝을 찾지 못했다")


_쪽_이름 = frozenset({"총쪽수", "양면장수"})


def _page_slots(kit: Kit) -> list[dict]:
    """'총쪽수' 말고 쪽 수에만 기대는 글자 자리 — 틀에 {총쪽수}·{양면장수}만 쓴 슬롯."""
    out = []
    for slot in kit.text_slots:
        keys = set(_fill_names(slot))
        if slot["name"] != "총쪽수" and keys and keys <= _쪽_이름:
            out.append(slot)
    return out


def pages_filled(doc: HwpxDocument, kit: Kit, pages: int) -> bool:
    """쪽 수 자리가 모두 pages로 채워져 있나 — 총쪽수(누름틀·글자 자리)와 쪽 수에 기대는 다른 글자 자리."""
    total = read_total_pages(doc, kit)
    if total is not None and total != str(pages):
        return False
    쪽값 = {"총쪽수": str(pages), "양면장수": str((pages + 1) // 2)}
    if "양면장수" in kit.slot_ids():
        if {f.field_id: f.value for f in doc.fields.all}.get(kit.slots["양면장수"]) != 쪽값["양면장수"]:
            return False
    for slot in _page_slots(kit):
        want = slot["fill"].format(**쪽값)
        rx = re.compile(slot["find"])
        if not any((m := rx.search(p.text)) and m.group(0) == want for p in _slot_paragraphs(doc, kit, slot["where"])):
            return False
    return True


def fill_total_pages(doc: HwpxDocument, kit: Kit, pages: int) -> None:
    """쪽 수 자리만 다시 채운다 — 렌더로 쪽수가 확정된 뒤(layout.settle). 글자 자리와 누름틀을 모두 채운다."""
    쪽값 = {"총쪽수": str(pages), "양면장수": str((pages + 1) // 2)}
    # 쪽 수에 기대는 글자 자리 전부 — '총쪽수' 슬롯과, 틀에 {총쪽수}·{양면장수}를 쓴 슬롯(유의 상자 '○장 ○면' 등)
    # auto_total_pages로 한/글 자동 번호가 된 총쪽수는 채울 숫자가 없다(누름틀이면 자동으로 바꾸지 않는다)
    자동 = "총쪽수" not in kit.slots and read_total_pages(doc, kit) is None
    for slot in [s for s in kit.text_slots if s["name"] == "총쪽수" and not 자동] + _page_slots(kit):
        rx = re.compile(slot["find"])
        new = slot["fill"].format(**{k: 쪽값[k] for k in _fill_names(slot)})
        if not any([replace_across(p, rx, new, unmark=kit.admin.get("unmark", False))
                    for p in _slot_paragraphs(doc, kit, slot["where"])]):
            raise ValueError(f"{slot['name']} 글자 자리 {slot['find']!r}가 {slot['where']}에 없다")
    for name, fid in kit.slot_ids().items():
        if name in 쪽값:
            doc.fields.fill(쪽값[name], field_id=fid)
            for run in _field_value_runs(admin_paragraphs(doc, kit), fid):
                _unred(doc, run)
    doc.sections[0].mark_dirty()
