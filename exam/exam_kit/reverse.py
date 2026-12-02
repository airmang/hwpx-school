"""원안지(.hwp·.hwpx) → md v2. 교사가 한/글에서 만든 원안지를 원고로 되돌린다. 실문항 출력은 미추적 폴더에만.

읽는 구조(설계 §1): 자동번호 머리 문단(문항) · 〈보기〉 4×5 · 자료 3×3 · 격자표 · 탭으로 이은 답지 ·
노랑 형광펜 정답(흰색은 손편집 잔재라 무시) · 밑줄 run → `__…__` · 공백으로 열을 맞춘 짝짓기 답지 → `:::답항표`.
그림은 BinData를 md 옆 PNG 파일로 꺼내고(BMP·JPG 등도 PNG로 — 회색조는 조판이 한다) 문서의 폭(cm)으로 참조한다.
규칙 밖 구조는 조용히 버리지 않고 멈춘다(ReverseStop — 문항·쪽 어림·문단·까닭).

양식에서 알아야 하는 것(본문 범위·박스·머리 값)은 FormProfile이 준다. 지금은 학교 킷 프로필(kit_profile)뿐이고,
킷 없는 양식의 일반 규칙 프로필은 같은 틀로 더한다(이슈 #8). 입력 열기는 source.open_source.
"""

from __future__ import annotations

import io
import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hwpx.document import HwpxDocument
from hwpx.equation import EquationConversionError, eqedit_to_latex
from hwpx.errors import HwpxError
from hwpx.model import Equation, Paragraph, Picture as PictureObject, Run, Shape, Table, TableCell
from PIL import Image, UnidentifiedImageError

from . import equation, preserve
from .kit import Kit
from .scan import Overlay, overlay_line
from .slots import read_text_slots
from .source import Source, SourceError, open_source
from .read import has_text, nested_raw, table_paragraphs
from .verify import _tail_index, question_heads

원문자 = "①②③④⑤"
노랑 = "#FFFF00"
CM = 72000 / 25.4  # 1 cm = 2834.6 HWPUNIT (compose.CM과 같은 값)
_배점 = re.compile(r"\s*[\[(]\s*(\d+(?:\.\d+)?)\s*점\s*[\])]\s*$")  # [3.5점] · (4점) · [ 3.5 점 ]
_세트 = re.compile(r"^\[(\d+)\s*[∼~]\s*(\d+)\]\s*")
_머리기호 = re.compile(r"^(?:[ㄱㄴㄷㄹㅁ]|[㉠㉡㉢㉣㉤]|\((?:[가나다라마]|[ㄱㄴㄷㄹㅁ]|[A-E])\)|[A-E])$")
_보기_항목 = re.compile(r"^(?:[ㄱㄴㄷㄹㅁ]\.|∘)\s")
_답지_시작 = re.compile(r"(?:^|\s{2,})(\*?)([①②③④⑤])")
_열맞춤_답지 = re.compile(r"^\*?[①②③④⑤]\s{3,}")  # 원문자 뒤 공백 3칸+ = 열을 맞춘 짝짓기 행

Picture = Callable[..., str]  # 그림 객체(, 자리) → md 그림 줄


class ReverseStop(ValueError):
    """역변환이 모르는 구조를 만나 멈췄다 — 어디서(문항·쪽 어림·문단)와 까닭. 조용히 넘기지 않는다."""

    def __init__(self, reason: str, *, question: int | None = None, page: int | None = None,
                 paragraph: int | None = None, snippet: str = ""):
        self.reason, self.question, self.page, self.paragraph, self.snippet = reason, question, page, paragraph, snippet
        where = [x for x in (f"약 {page}쪽" if page else "", f"{question}번 문항" if question else "문항 앞",
                             f"문단 {paragraph}" if paragraph is not None else "") if x]
        super().__init__(f"{' · '.join(where)}: {reason}" + (f" — 글 {snippet!r}" if snippet else ""))


def mono_char_prs(doc: HwpxDocument) -> set[str]:
    """고정폭 글꼴 charPr — 한글 글꼴의 typeInfo proportion 9(고정폭) 또는 이름이 '…체'(굴림체·돋움체·바탕체·궁서체).
    이 글꼴로만 된 문단은 코드 블록으로 되돌린다(Task 30)."""
    mono = {str(fid) for fid, f in doc.styles.fonts("HANGUL").items()
            if (f.face or "").endswith("체")
            or (f.type_info is not None and f.type_info.attributes.get("proportion") == "9")}
    return {cid for cid, style in doc.styles.char_properties.items()
            if style.child_attributes.get("fontRef", {}).get("hangul") in mono}


def is_code(p: Paragraph, mono: set[str]) -> bool:
    """고정폭 글꼴 run뿐인 문단(표·그림·그림 위 얹기 없음) — 빈 줄도 코드 줄이 될 수 있다."""
    runs = p.runs
    return bool(mono) and bool(runs) and all(r.char_pr_id_ref in mono for r in runs) \
        and not p.tables and not p.pictures and not floats_in(p)


def code_text(p: Paragraph) -> str:
    """코드 줄 글 — 앞 공백 그대로(끝 공백만 뺀다)."""
    return "".join(_run_text(r) for r in p.runs).rstrip()


def underlined_char_prs(doc: HwpxDocument) -> set[str]:
    return {cid for cid, style in doc.styles.char_properties.items()
            if (style.child_attributes.get("underline", {}).get("type") or "NONE") != "NONE"}


#: run 바로 아래에 둘 수 있는 것(run.content 조각의 요소 이름) — 표·그림은 부르는 쪽이 따로 옮긴다.
#: 떠 있는 작은 원 = 그림 위 점(●) — reverse_body가 그림에 붙인다(아니면 멈춘다).
_run_자식 = frozenset({"tbl", "pic", "equation", "ellipse"})
# 글을 싣지 않는 컨트롤(누름틀 경계·책갈피·단 설정·쪽 번호·감추기) — 건너뛴다. 각주·미주·새 번호 등은 글이 있어 오류.
_그리기 = frozenset({"line", "rect", "polygon", "curve", "arc", "container", "connectLine"})  # :::도형 역변환은 다음 단계
_무해_컨트롤 = frozenset({"fieldBegin", "fieldEnd", "bookmark", "colPr", "pageNum", "pageHiding"})
_공백_자식 = frozenset({"lineBreak", "nbSpace", "fwSpace"})
_t_자식 = frozenset({"tab", "markpenBegin", "markpenEnd"}) | _공백_자식
_펜 = "\x00"  # 노랑 형광펜 자리 — 문단 글을 다 이은 뒤 다음 원문자 앞 `*`로 바꾼다(run을 건너 걸친 형광펜)
_펜_답 = re.compile(_펜 + r"\s*(__)?\s*([①②③④⑤])")


def _check_run(run: Run) -> None:
    """run 바로 아래의 것을 본다 — 글을 싣는 컨트롤·그리기 개체·모르는 요소는 조용히 버리지 않고 오류(처음 것)."""
    items = run.content
    for item in items:
        if item.container == "ctrl":
            if item.name not in _무해_컨트롤:  # 옛 판처럼 그 hp:ctrl 하나의 나쁜 자식을 모두 든다
                bad = [x.name for x in items if x.container == "ctrl" and x.child_index == item.child_index
                       and x.name not in _무해_컨트롤]
                raise ValueError(f"run 안의 컨트롤 hp:{', hp:'.join(bad)} — 역변환하지 않는다")
        elif item.container == "run":
            if item.name in _그리기:
                raise ValueError(f"그리기 개체 hp:{item.name}(선·면·곡선·틀 — 원고 :::도형으로 그린 그림이나 한/글에서 그린 도형)는 "
                                 "아직 원고로 되돌리지 않는다 — 원고의 :::도형을 고쳐 다시 조판한다")
            if item.name not in _run_자식:
                raise ValueError(f"run 안의 모르는 요소 hp:{item.name} — 역변환하지 않는다")


_글_인자 = re.compile(r"\\text\{([^{}]*)\}")


def _수식_원고(eq) -> str:
    """수식 객체(model.Equation) → 원고 수식 `$LaTeX$`(hwpx.equation.eqedit_to_latex). 되돌린 LaTeX가 다시 한/글 수식으로
    바뀌지 않으면(조판할 수 없는 원고가 되면) 오류."""
    script = equation.spaced(eq.script.strip())  # `rmA` → `rm A` → `\\mathrm{A}`(equation.spaced)
    script = script.rstrip(" " + equation.뒤_띄움).rstrip() or script  # 끝의 1/4 칸(`)은 조판 관례 — 원고에 쓰지 않는다
    script = equation.comma_unspaced(script)  # 쉼표 뒤 1/2 칸(``)도 조판 관례
    if not script:
        raise ValueError("빈 수식(hp:script 없음) — 역변환하지 않는다")
    try:
        # 한/글 `{rm "A" it}`는 python-hwpx 6.10.0이 `\\text{A}`로 되돌린다 — `\\mathrm{A}`와 한/글 수식이 같다(둘 다
        # `{rm "A" it}`). 교사 원안지의 `rm A`는 `\\mathrm{A}`로 오니 원고 표기를 하나로 맞춘다(왕복 고정점).
        latex = _글_인자.sub(r"\\mathrm{\1}", eqedit_to_latex(script))
        equation.to_script(latex)
    except (EquationConversionError, equation.MathError) as e:
        raise ValueError(f"수식 {script!r}을 원고 LaTeX로 되돌릴 수 없다 — {e}") from e
    return f"${latex}$"


def _run_text(run: Run, *, escape: bool = False, br: bool = False) -> str:
    """run 글. 모르는 자식(도형·각주 등)은 조용히 버리지 않고 오류. 노랑 형광펜은 자리표(_펜)로 남긴다.
    수식은 원고 표기 `$LaTeX$`로. escape면 글의 달러 글자를 `\\$`로 쓴다(수식 표기와 겹치지 않게 — 코드 줄은 그대로)."""
    _check_run(run)
    buf: list[str] = []
    for item in run.content:
        if item.container == "run":
            if is_floating(item.object):  # 그림 위에 얹은 글자·점 — 문단 글이 아니다(reverse_body가 그림에 붙인다)
                continue
            if item.kind == "equation":
                buf.append(_수식_원고(item.object))
            continue
        if item.container != "t":
            continue
        if item.kind == "text":
            buf.append(item.text.replace("$", "\\$") if escape else item.text)
        elif item.name not in _t_자식:
            raise ValueError(f"글 안의 모르는 요소 hp:{item.name} — 역변환하지 않는다")
        elif item.name == "tab":
            buf.append("\t")
        elif item.name == "markpenBegin" and (item.attribute("color") or "").upper() == 노랑:
            buf.append(_펜)
        elif br and item.name == "lineBreak":  # md 표 칸 안 줄바꿈 — 원고 `<br>`(compose.칸_토막)
            buf.append("<br>")
        elif item.name in _공백_자식:
            buf.append(" ")
    return "".join(buf)


def _resolve_pens(s: str) -> str:
    """형광펜 자리표 → 바로 뒤(공백·run 경계 건너) 원문자 앞 `*`. 원문자가 아닌 글에 걸린 형광펜은 모호해 오류."""
    s = _펜_답.sub(lambda m: f"{m.group(1) or ''}*{m.group(2)}", s)
    if _펜 in s:
        i = s.index(_펜)
        raise ValueError(f"노랑 형광펜이 원문자가 아닌 글에 있다 {s[i + 1:i + 11]!r} — 정답 표시가 모호하다")
    return s


def paragraph_text(p: Paragraph, underlined: set[str], *, floating_ok: bool = False, br: bool = False) -> str:
    """문단 글: 탭 → `\\t`, 밑줄 run → `__…__`(앞뒤 공백은 밑줄 밖), 노랑 형광펜 → 원문자 앞 `*`.
    떠 있는 수식·점(그림 위 얹기)은 글이 아니다 — floating_ok(문항·세트 본문 문단)가 아니면 조용히 버리지 않고 멈춘다."""
    if not floating_ok and floats_in(p):
        raise ValueError("떠 있는 수식·점(그림 위 얹기)이 박스·표 안에 있다 — 문항 블록의 그림 위 얹기만 되돌린다")
    groups: list[list] = []  # [글, 밑줄?] — 이웃한 밑줄 run은 한 덩어리로
    for run in p.runs:
        s = _run_text(run, escape=True, br=br)
        ul = run.char_pr_id_ref in underlined and bool(s.replace(_펜, "").strip())
        if groups and groups[-1][1] == ul:
            groups[-1][0] += s
        else:
            groups.append([s, ul])
    parts = []
    for s, ul in groups:
        if ul:
            m = re.match(r"^(\s*)(.*?)(\s*)$", s, re.S)
            s = f"{m.group(1)}__{m.group(2)}__{m.group(3)}"
        parts.append(s)
    return _resolve_pens("".join(parts)).strip()


def split_choices(text: str) -> list[str]:
    """한 문단에 이은 답지 → 답지 하나씩. 탭으로 가르고, 탭 없이 이었으면 두 칸 이상 공백 + 다음 차례 원문자에서만.

    답지 본문 속 원문자(`③ ④번 과정이…`, `② ③과 같다`)는 한 칸 공백 뒤라 자르지 않는다.
    """
    out: list[str] = []
    for chunk in text.split("\t"):
        chunk = chunk.strip()
        if not chunk:
            continue
        cuts = [0]
        last = None
        for m in _답지_시작.finditer(chunk):
            mark = m.group(2)
            if last is None:
                last = mark
            elif 원문자.index(mark) == 원문자.index(last) + 1:
                cuts.append(m.start(1))
                last = mark
        out += [chunk[a:b].strip() for a, b in zip(cuts, cuts[1:] + [len(chunk)]) if chunk[a:b].strip()]
    return out


def _row_cells(line: str) -> list[str]:
    cells = [c for c in re.split(r"\s{2,}|\t", line.strip()) if c]
    m = re.match(r"^(\*?[①②③④⑤])\s+(.+)$", cells[0]) if cells else None
    if m:  # 원문자와 첫 값 사이가 한 칸뿐인 줄
        cells[:1] = [m.group(1), m.group(2)]
    return cells


def _head_cells(line: str) -> list[str]:
    # 머리 기호에는 공백이 없다 — 한 칸 띄운 `ㄱ ㄴ ㄷ`도 머리. 조판기 탭 줄 답항표(킷 answer_table_style "tabs")의 머리
    # 기호는 밑줄이라 `__(가)__`로 읽힌다 — 밑줄 표기를 걷는다
    return [re.sub(r"^__(.*)__$", r"\1", c) for c in line.split()]


def _is_matching_head(line: str) -> bool:
    head = _head_cells(line)
    return len(head) >= 2 and all(_머리기호.match(h) for h in head)


def detect_matching(lines: list[str]) -> tuple[list[str], list[list[str]]] | None:
    """공백으로 열을 맞춘 짝짓기 답지(머리 줄 + 원문자 5줄) → (머리, 행[원문자, 칸…]). 아니면 None."""
    if len(lines) != 6:
        return None
    if not _is_matching_head(lines[0]):
        return None
    head = _head_cells(lines[0])
    rows = []
    for mark, ln in zip(원문자, lines[1:]):
        cells = _row_cells(ln)
        if not cells or cells[0].lstrip("*") != mark or len(cells) != len(head) + 1:
            return None
        rows.append(cells)
    return head, rows


def _cells(tbl: Table) -> list[TableCell]:
    """이 표 자신의 칸만(행 차례, 행 안 칸 차례) — 칸 안에 든 표의 칸은 섞지 않는다."""
    return [tc for tr in tbl.rows for tc in tr.cells]


def _cell(tbl: Table, row: int, col: int) -> TableCell | None:
    return next((tc for tc in _cells(tbl) if tc.address == (row, col)), None)


def _span(tc: TableCell) -> tuple[int, int]:
    return tc.span


def _cell_paras(tc: TableCell) -> list[Paragraph]:
    return list(tc.paragraphs)


def _pics(p: Paragraph) -> list[PictureObject]:
    return list(p.pictures)


def _box_lines(tc: TableCell, underlined: set[str], picture: Picture | None, where: str, mono: set[str] = frozenset(),
               boxes: dict | None = None) -> list[str]:
    """박스 내용 칸 → md 줄(글 · 칸 안 격자표 · 칸 안 그림 · 고정폭 문단 = ``` 코드 블록)."""
    out: list[str] = []
    code: list[str] | None = None
    for p in _cell_paras(tc):
        if is_code(p, mono):
            code = (code or []) + [code_text(p)]
            continue
        if code is not None:
            out += ["```", *code, "```"]
            code = None
        for t in p.tables:
            kind, lines = classify_table(t, underlined, boxes=boxes, picture=picture, mono=mono)
            if kind != "표":
                raise ValueError(f"{where}: 박스 안에 {kind} 박스가 있다 — 역변환하지 않는다")
            out += lines
        for pic in _pics(p):
            if picture is None:
                raise ValueError(f"{where}: 그림이 있는데 그림 저장 자리가 없다")
            out.append(picture(pic))
        t = paragraph_text(p, underlined)
        if t:
            out.append(t)
    if code is not None:
        out += ["```", *code, "```"]
    return out


def _join_items(lines: list[str]) -> list[str]:
    """〈보기〉 항목이 문단 둘 이상으로 이어졌으면(기호 없는 줄) 앞 항목에 붙인다."""
    out: list[str] = []
    for ln in lines:
        if out and not _보기_항목.match(ln) and _보기_항목.match(out[-1]):
            out[-1] += " " + ln
        else:
            out.append(ln)
    return out


def _blank_cell(tc: TableCell | None) -> bool:
    """빈 칸 — 글이 없고(read.has_text) 칸 문단 바로 아래 그림·표가 없다. 글 없는 도형만 든 칸은 빈 칸이다."""
    if tc is None:
        return False
    paras = _cell_paras(tc)
    return not any(_pics(p) or p.tables for p in paras) and not has_text(paras)


def _table_text(tbl: Table) -> str:
    """표의 글(캡션 → 행 → 칸 문단, 안쪽 표·글상자까지) — 글리프는 빼고 공백은 그대로."""
    return nested_raw(table_paragraphs(tbl))


def _is_box_frame(tbl: Table, spec: dict) -> bool:
    """자료 박스 틀(킷 boxes["자료"]): 칸 수가 spec cells이고 내용 칸(병합 없음) 밖의 칸은 모두 빈 칸.
    예: 3×3 = 0행·2행 3칸 병합 빈 칸 + 1행 [빈 레일 | 내용 | 빈 레일]. 하나라도 어긋나면 격자표다."""
    tcs = _cells(tbl)
    cc, cr = spec["content_cell"]
    body = _cell(tbl, cr, cc)
    return (len(tcs) == spec["cells"] and body is not None and _span(body) == (1, 1)
            and all(_blank_cell(tc) for tc in tcs if tc != body))


class _GenericBoxes(dict):
    """킷 없는 양식의 박스 규칙 표지(generic.generic_profile) — classify_table이 모양 대신 제목 글·빈 칸으로 가린다."""


GENERIC_BOXES = _GenericBoxes()
_박스_제목 = {"보기": re.compile(r"^\s*[<〈《\[(]?\s*보\s*기\s*[>〉》\])]?\s*$"),
             "조건": re.compile(r"^\s*[<〈《\[(]?\s*조\s*건\s*[>〉》\])]?\s*$")}


def generic_box(tbl: Table, underlined: set[str], *, picture: Picture | None = None,
                mono: set[str] = frozenset()) -> tuple[str, list[str]] | None:
    """킷 없는 양식의 박스(이슈 #8 일반 규칙) — 표의 첫 글 줄이 제목(〈보기〉·<보 기>·[조건] 등)이면 그 박스, 나머지 칸 글이
    내용. 제목 없이 글이 든 칸이 하나뿐인 표(1칸 표·레일 틀 표)는 자료. 아니면 None(답항표·격자표로)."""
    cells = _cells(tbl)
    filled = [tc for tc in cells if not _blank_cell(tc)]
    lines = [ln for tc in filled for ln in _box_lines(tc, underlined, picture, "박스", mono, GENERIC_BOXES)]
    for kind, rx in _박스_제목.items():
        if lines and rx.match(lines[0]):
            return kind, (_join_items(lines[1:]) if kind == "보기" else lines[1:])
    if len(filled) == 1 and any(_span(tc) != (1, 1) for tc in cells) or len(cells) == 1:
        if len(filled) == 1:
            return "자료", lines
    return None


def answer_table(tbl: Table, underlined: set[str]) -> list[str] | None:
    """조판기의 짝짓기 답항표(compose.answer_table — 무테 6행: 머리행 [빈 칸, 기호…] + ①~⑤ 행) → `:::답항표` 몸 줄
    [머리 줄, 행 다섯]. 아니면 None. 머리 기호의 밑줄은 조판이 다는 것이라 뺀다."""
    trs = tbl.rows
    if len(trs) != 6 or any(_span(tc) != (1, 1) for tc in _cells(tbl)):
        return None

    def 글(tc) -> str:
        return " ".join(t for p in _cell_paras(tc) if (t := paragraph_text(p, underlined)))

    rows = [[글(tc) for tc in tr.cells] for tr in trs]
    if rows[0][0] or len({len(r) for r in rows}) != 1 or len(rows[0]) < 3:
        return None
    if [r[0].lstrip("*") for r in rows[1:]] != list(원문자):
        return None
    head = [h.replace("__", "").strip() for h in rows[0][1:]]
    return [f'머리="{"|".join(head)}"'] + [f"{r[0]} " + " | ".join(r[1:]) for r in rows[1:]]


def classify_table(tbl: Table, underlined: set[str], *, boxes: dict | None = None, picture: Picture | None = None,
                   mono: set[str] = frozenset()) -> tuple[str, list[str]]:
    """본문 표 → ("보기", 항목 줄) | ("자료", 내용 줄) | ("표", md 표 줄). 병합 칸 격자표·그림 칸은 오류.
    boxes = 킷 boxes — 없으면 박스를 가리지 않고 모두 격자표로 본다."""
    rows, cols = tbl.row_count, tbl.column_count
    shape = [rows, cols]
    specs = {k: v for k, v in (boxes or {}).items() if isinstance(v, dict) and "shape" in v}
    for kind, spec in specs.items():  # 제목 있는 박스(〈보기〉·〈조건〉): 모양 + 제목 글
        if not spec.get("title_match") or shape != spec["shape"] or spec["title_match"] not in _table_text(tbl):
            continue
        name = kind.rstrip("◦")
        cc, cr = spec["content_cell"]
        cell = _cell(tbl, cr, cc)
        rails = spec.get("rails") or []
        width = rails[-1] - rails[0] - 1 if rails else shape[1] - cc  # 레일 사이, 레일이 없으면 내용 칸부터 오른쪽 끝까지
        if cell is None or _span(cell) != (1, width):
            raise ValueError(f"〈{name}〉 박스 모양이 양식과 다르다({cr}행 {cc}열 내용 칸이 1×{width}가 아니다)")
        lines = _box_lines(cell, underlined, picture, f"〈{name}〉", mono, boxes)
        return name, (_join_items(lines) if name == "보기" else lines)
    for kind, spec in specs.items():  # 제목 없는 박스(자료): 칸 수 + 내용 칸 밖은 모두 빈 칸
        if spec.get("title_match") or shape != spec["shape"] or not _is_box_frame(tbl, spec):
            continue
        cc, cr = spec["content_cell"]
        return kind.rstrip("◦"), _box_lines(_cell(tbl, cr, cc), underlined, picture, "자료 박스", mono, boxes)
    table = answer_table(tbl, underlined)
    if table is not None:
        return "답항표", table
    if isinstance(boxes, _GenericBoxes):
        got = generic_box(tbl, underlined, picture=picture, mono=mono)
        if got is not None:
            return got
    md: list[list[str]] = []
    for tr in tbl.rows:
        row = []
        for tc in tr.cells:
            if _span(tc) != (1, 1):
                raise ValueError(f"병합 칸이 있는 표 ({rows}×{cols}) — md 표로 옮길 수 없다")
            if any(_pics(p) or p.tables for p in _cell_paras(tc)):
                raise ValueError(f"그림·표가 든 표 ({rows}×{cols}, 그림 자료표?) — 역변환하지 않는다")
            texts = [t for p in _cell_paras(tc) if (t := paragraph_text(p, underlined, br=True))]
            if tc.address == (0, 0) and len(texts) == 2 and _diagonal(tc):
                row.append(f"{texts[1]}＼{texts[0]}")  # 대각선 머리 칸(compose.grid): 열 이름(오른쪽 위) 다음 행 이름(왼쪽 아래)
            else:
                row.append("<br>".join(texts))  # 칸 안 여러 문단·줄바꿈 = 원고 `<br>`
        md.append(row)
    lines = ["| " + " | ".join(r) + " |" for r in md]
    lines.insert(1, "|" + "---|" * len(md[0]))
    return "표", lines


def _diagonal(tc: TableCell) -> bool:
    """칸 테두리에 '\\' 대각선(hh:backSlash)이 그려지는가 — 문서 머리의 borderFill을 본다."""
    try:
        header = tc.table.section.document.headers[0].element
    except (AttributeError, IndexError):
        return False
    bf = header.find(f".//{{*}}borderFill[@id='{tc.border_fill_id_ref}']")
    sl = None if bf is None else bf.find("{*}backSlash")
    return sl is not None and sl.get("type") not in (None, "NONE")


def _cm(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _floating(obj) -> bool:
    """떠 있는 개체(자리 정보(position)가 있고 글자처럼 취급하지 않는 것)."""
    pos = obj.position
    return not pos.treat_as_char and any(v is not None for v in (
        pos.horizontal_relative_to, pos.vertical_relative_to, pos.horizontal_alignment, pos.vertical_alignment,
        pos.horizontal_offset, pos.vertical_offset, pos.flow_with_text, pos.allow_overlap))


def _stored(offset: int | None) -> int:
    """띄움 값을 파일에 적힌 수 그대로(한/글은 음수를 부호 없는 32비트로 적는다 — 옛 읽기와 같게 그 수로 센다)."""
    if offset is None:
        return 0
    return offset + (1 << 32) if offset < 0 else offset


def picture_line(pic: PictureObject, name: str, place: tuple[str, int] = ("center", 0)) -> str:
    """그림 → `![](name){width=Ncm}` — 폭은 문서의 현재 상자 폭 그대로. 단 왼쪽 그림은 `align=left`(+ `indent=Ncm`)."""
    cm = pic.box_width / CM
    align, indent = place
    extra = "" if align != "left" else " align=left" + (f" indent={_cm(indent / CM)}cm" if indent / CM >= 0.05 else "")
    return f"![]({name}){{width={_cm(cm)}cm{extra}}}"


def para_info(doc: HwpxDocument) -> dict[str, tuple[str, int]]:
    """paraPr id → (가로 정렬, 왼여백 HWPUNIT) — 글자처럼 취급한 그림의 자리를 그 문단 모양으로 읽는다."""
    return {pid: (g["align"], g["left"]) for pid, g in para_geometry(doc).items()}


가운데_허용 = round(CM)  # 떠 있는 그림의 중심이 단 가운데에서 이만큼 안이면 가운데(손으로 끌어 놓은 그림)


def picture_place(pic: PictureObject, para: Paragraph, info: dict[str, tuple[str, int]],
                  col_width: int | None = None) -> tuple[str, int]:
    """그림의 자리 → ("center"|"left", 단 왼쪽에서 띄운 거리 HWPUNIT). 떠 있는 그림(글자처럼 취급 아님)은 자리 정보의
    가로 정렬·띄움, 글자처럼 취급한 그림은 그 문단의 정렬·왼여백. 오른쪽 정렬 등 모르는 자리는 멈춘다.

    떠 있는 그림을 왼쪽 + 띄움으로 놓았어도 중심이 단 가운데에서 1cm 안이면 가운데다(col_width를 줄 때) — 기하 원안지
    그림 6장의 중심이 단 가운데 ±0.45cm였고, 출제 교사는 가운데에 두었다고 답했다(10-26)."""
    if _floating(pic):
        pos = pic.position
        h = pos.horizontal_alignment or "LEFT"
        if h == "LEFT":
            off = max(0, _stored(pos.horizontal_offset))
            w = pic.box_width
            if col_width and (pos.horizontal_relative_to or "COLUMN") == "COLUMN" \
                    and abs(off + w / 2 - col_width / 2) <= 가운데_허용:
                return "center", 0
            return "left", off
        if h == "CENTER":
            return "center", 0
        raise ValueError(f"그림 가로 정렬 {h} — 단 왼쪽·가운데만 되돌린다")
    pid = str(para.para_pr_id_ref)
    if pid not in info:  # 문단 모양을 모르면 지금까지처럼 가운데
        return "center", 0
    align, left = info[pid]
    if align == "CENTER":
        return "center", 0
    if align in ("LEFT", "JUSTIFY", "DISTRIBUTE"):
        return "left", max(0, left)
    raise ValueError(f"그림 문단 정렬 {align} — 단 왼쪽·가운데만 되돌린다")


def _bin_items(doc: HwpxDocument) -> dict[str, tuple[str, bytes]]:
    """BinData id → (확장자, 바이트) — 문서의 이진 항목(doc.media.images) 가운데 BinData/ 아래 것."""
    out = {}
    for item in doc.media.images:
        if not item.href.startswith("BinData/"):
            continue
        try:
            out[item.item_id] = (Path(item.href).suffix or ".bin", doc.package.get_part(item.href))
        except HwpxError:  # 목록에만 있고 파트가 없는 항목 — 그림이 가리키면 그림 저장기가 'BinData가 없다'로 멈춘다
            continue
    return out


# 누름틀 슬롯 이름 → 같은 뜻의 글자 자리 값 이름(slots.read_text_slots) — 글자 자리 양식은 머리·대상 학년이 한 자리다
_글자_자리_이름 = {"머리_학년": "학년", "머리_학기": "학기", "머리_차": "차", "머리_과목": "과목"}
_머리_차례 = ("양식", "학년도", "학년", "학기", "차", "과목", "과목코드", "시행", "대상", "인쇄", "출제교사", "만점")


def kit_front(doc: HwpxDocument, kit: Kit) -> dict[str, str | None]:
    """학교 킷으로 읽은 머리 값 — 누름틀(kit.slots)에서, 누름틀이 없으면 글자 자리(kit.text_slots, slots.read_text_slots)에서.
    읽지 못한 키는 None(누름틀이 없다 — 양식이 바뀌었거나 교사가 누름틀을 지우고 글로 썼다). 비었으면 자리표시를 둘 수 있는
    키(시행·대상의 반·인쇄)는 `__`·`_`로 남긴다(초안). 숫자여야 하는 키(학년도·학년·학기·차)는 숫자가 아니면 모름."""
    v = {f.field_id: f.value for f in doc.fields.all}
    ts = read_text_slots(doc, kit) if kit.text_slots else {}

    def g(slot: str) -> str | None:
        """누름틀 값(없으면 같은 뜻의 글자 자리 값) — 둘 다 없으면 None, 비었거나 자리표시면 ""."""
        fid = kit.slots.get(slot)
        if fid is not None and fid in v:
            x = v[fid] or ""
            return "" if x == kit.placeholders.get(slot) else x
        x = ts.get(_글자_자리_이름.get(slot, slot))
        return None if x is None else ("" if re.search(r"_|○", x) else x)

    def 칸(slot: str, blank: str) -> str:  # 자리표시를 둘 수 있는 칸 — 없거나 비면 자리표시
        return g(slot) or blank

    def 값(slot: str, digits: bool = False) -> str | None:  # 자리표시를 둘 수 없는 칸 — 없거나 비면 모름
        x = g(slot) or None
        return None if x is None or (digits and not x.isdigit()) else x

    header = " ".join(nested_raw(story.paragraphs) for story in doc.page.headers(section=doc.sections[0]))
    학년도 = re.search(r"(\d{4})학년도", header)
    tc = kit.teacher_cell or {"label": "출제교사", "template": "{name}", "placeholder": ""}  # 글자 자리 양식은 칸 글 그대로
    pre, post = (re.escape(x.strip()) for x in tc["template"].split("{name}"))
    teacher = re.search(rf"{re.escape(tc['label'])}\s*{pre}\s*(\S+?)\s*{post}",
                        nested_raw([doc.sections[0].paragraphs[kit.admin["paragraph"]]]))
    grade = 값("학년", digits=True)
    names = set(kit.slots) | {n for t in kit.text_slots for n in re.findall(r"{(\w+)}", t["fill"])}

    def 있음(*slots: str) -> bool:  # 이 양식에 그 머리 값의 자리가 있다(없으면 원고 머리에 쓰지 않는다 — 선택 키)
        return any(x in names for x in slots)

    시작, 끝 = 칸('반_시작', '_'), 칸('반_끝', '_')
    # 반 목록(frontmatter._대상_목록 — 7반 빼기 등): 시작 칸에 마지막 반 앞까지 든 목록, 사이 글은 ',' — 원고 꼴로 다시 잇는다
    반 = f"{시작},{끝}반" if "," in 시작 else f"{시작}반~{끝}반"
    front: dict[str, str | None] = {
        "양식": kit.name, "학년도": 학년도.group(1) if 학년도 else 값("학년도", digits=True),
        "학년": 값("머리_학년", digits=True), "학기": 값("머리_학기", digits=True), "차": 값("머리_차", digits=True),
        "과목": 값("과목"), "과목코드": 값("과목코드"),
        "시행": f"{칸('월', '__')}.{칸('일', '__')}.({칸('요일', '_')}) {칸('교시', '_')}교시",
        "대상": None if grade is None or not 있음("반_시작", "반_끝") else f"{grade}학년 {반}",
        "인쇄": f"{칸('인쇄매수', '__')}매 * {칸('묶음', '_')}묶음" if 있음("인쇄매수", "묶음") else None,
        "출제교사": (값("출제교사") if kit.teacher_cell is None else None)  # 글자 자리 양식은 칸 글 그대로(슬롯)
                    or (teacher.group(1) if teacher and teacher.group(1) != tc["placeholder"] else None) or "미상",
        "대상_반": 반,  # 학년 누름틀이 없을 때 --front 학년과 다시 짓는다(머리에는 안 쓴다)
    }
    만점 = g("선택형_만점") or ""
    if re.fullmatch(r"\d+(?:\.\d+)?", 만점) and float(만점) != 100:
        front["만점"] = 만점
    return front


def resolve_front(read: dict[str, str | None], given: dict[str, str], required) -> list[str]:
    """읽은 머리 값 + 사용자가 준 값(given, `--front 키=값`) → 머리 줄. given이 이긴다. 학년을 주었고 대상을 못 읽었으면
    대상은 그 학년과 읽은 반으로 다시 짓는다. 필수 키가 하나라도 비면 멈춘다 — 무엇을 어떻게 주는지 알린다."""
    unknown = sorted(set(given) - set(_머리_차례))
    if unknown:
        raise ReverseStop(f"모르는 머리 키 {unknown} — 아는 키: {', '.join(_머리_차례)}")
    front = dict(read)
    front.update(given)
    if front.get("대상") is None and "학년" in given and read.get("대상_반"):
        front["대상"] = f"{given['학년']}학년 {read['대상_반']}"
    missing = [k for k in required if not front.get(k)]
    if missing:
        raise ReverseStop(f"머리 값을 문서에서 읽지 못했다: {', '.join(missing)} — 누름틀·글에서 찾지 못했다. "
                          f"`--front {' '.join(f'{k}=…' for k in missing)}`로 준다")
    return ["---"] + [f"{k}: {front[k]}" for k in _머리_차례 if front.get(k)] + ["---", ""]


class _Question:
    def __init__(self, k: int, head: str, member: bool):
        pm = _배점.search(head)
        self.k, self.member = k, member
        self.points = float(pm.group(1)) if pm else None
        self.points_line = False  # 배점이 홀로 한 문단(조판 {배점=줄바꿈}) — 머리에 지시로 되돌린다
        stem =re.sub(rf"^{k}\s*[.．)]\s*", "", _배점.sub("", head).strip())  # 글자 번호 양식의 `N. `은 번호 — 원고는 머리에 쓴다
        self.lines = [self._head_line(), stem]
        self.text_at: list[int] = [1]  # 글 줄(발문·발문 이음)의 자리 — 배점이 머리 문단이 아니라 뒤 줄 끝에 있을 때 찾는다
        self.blocked = False  # 블록(박스·표·그림 등)을 지났는가 — 그 전의 글 문단은 발문 문단이다
        self.matching_head: str | None = None
        self.choice_paras: list[str] = []
        self.answer_table: list[str] | None = None  # 조판기 답항표(answer_table) — 답지 대신

    def add_block(self, kind: str, lines: list) -> None:
        """lines의 그림 블록은 _Fig(얹을 것이 문항 끝에야 다 모인다) — finish가 펼친다."""
        self.blocked = True
        if kind == "답항표":
            if self.answer_table is not None or self.choice_paras:
                raise ValueError(f"{self.k}번: 답항표가 둘이거나 답지 줄과 함께 있다")
            self.answer_table = lines
            return
        self.lines += [""] + _block_md(kind, lines)

    def _head_line(self) -> str:
        points = f" [{self.points:.1f}점]" if self.points is not None else ""
        return f"{'###' if self.member else '##'} {self.k}.{points}{' {배점=줄바꿈}' if self.points_line else ''}"

    def add_text(self, t: str, where: str) -> None:
        if t.lstrip("*")[:1] in 원문자:
            self.choice_paras.append(t)
        elif self.choice_paras:
            raise ValueError(f"{where}: 답지 뒤에 본문 줄 {t[:20]!r}")
        elif _is_matching_head(t):
            self.matching_head = t  # 짝짓기 머리 줄(ㄱ  ㄴ  ㄷ)
        else:
            if not self.blocked and self.lines[-1]:  # 발문 문단이 나뉘어 있다 — 빈 줄로 나눠 교사가 나눈 문단을 지킨다
                self.lines.append("")
            self.text_at.append(len(self.lines))
            self.lines.append(t)

    def _points_from_text(self) -> None:
        """머리 문단에 배점이 없으면 발문이 이어진 뒤 줄(그림 뒤 발문 등) 끝의 `[N점]`을 머리로 옮긴다 — 마지막 것 하나."""
        if self.points is not None:
            return
        for i in reversed(self.text_at):
            m = _배점.search(self.lines[i])
            if m:
                self.points = float(m.group(1))
                self.lines[i] = _배점.sub("", self.lines[i]).rstrip()
                if not self.lines[i]:  # 배점만 있던 문단(조판 {배점=줄바꿈}의 오른쪽 정렬 줄) — 줄을 걷고 지시로
                    del self.lines[i]
                    if i > 1 and self.lines[i - 1] == "":
                        del self.lines[i - 1]
                    self.points_line = True
                self.lines[0] = self._head_line()
                return

    def finish(self) -> list[str]:
        self._points_from_text()
        self.lines = _expand(self.lines)
        if self.answer_table is not None:
            if self.choice_paras or self.matching_head is not None:
                raise ValueError(f"{self.k}번: 답항표 뒤에 답지 줄이 또 있다")
            head, *rows = self.answer_table
            return self.lines + ["", f":::답항표 {head}", *rows, ":::", ""]
        if self.matching_head is not None:
            m = detect_matching([self.matching_head] + self.choice_paras)
            if m is None:
                raise ValueError(f"{self.k}번: 짝짓기 머리 {self.matching_head.strip()!r} 아래 답지가 5행 열 맞춤이 아니다")
            head, rows = m
            return self.lines + ["", f':::답항표 머리="{"|".join(head)}"'] + [f"{r[0]} " + " | ".join(r[1:]) for r in rows] + [":::", ""]
        choices = [c for t in self.choice_paras for c in split_choices(t)]
        if any(_열맞춤_답지.match(c) for c in choices):
            raise ValueError(f"{self.k}번: 열을 맞춘 답지 행이 있는데 짝짓기 머리를 못 찾았다 — 머리 줄을 확인")
        marks = "".join(c.lstrip("*")[0] for c in choices)
        if marks != 원문자:
            raise ValueError(f"{self.k}번: 답지 {marks!r} — ①~⑤ 다섯 개가 아니다")
        return self.lines + [""] + choices + [""]


def _block_md(kind: str, lines: list) -> list:
    if kind == "코드":
        return ["```", *lines, "```"]
    return lines if kind in ("표", "그림") else [f":::{kind}", *lines, ":::"]


def as_png(data: bytes, ext: str) -> bytes:
    """그림 바이트 → PNG(무손실). PNG는 그대로, BMP·JPG·GIF 등은 PNG로 다시 쓴다 — 원고 그림은 PNG로 통일한다
    (조판이 회색조 사본을 만든다). 열 수 없는 형식(WMF·EMF 같은 벡터 등)은 멈춘다."""
    if ext.lower() == ".png":
        return data
    try:
        with Image.open(io.BytesIO(data)) as im:
            buf = io.BytesIO()
            im.save(buf, "PNG")
            return buf.getvalue()
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"그림 형식 {ext}을 PNG로 바꿀 수 없다 — 한/글에서 그림을 PNG·BMP·JPG로 바꿔 넣는다") from e


def _first_line_top(p: Paragraph) -> int | None:
    """문단 첫 줄의 세로 자리(한/글이 저장한 줄 배치 paragraph.line_segments) — 줄 배치가 없으면 None."""
    segments = p.line_segments
    return segments[0].vertical_position if segments else None


def page_guess(paras: list[Paragraph], columns: int) -> list[int | None]:
    """문단마다 쪽 어림 — 저장된 줄 배치(첫 줄 세로 자리)가 줄어드는 곳을 새 단으로 센다. 한/글이 저장할 때 잰 배치라
    렌더 없이 알 수 있지만, 줄 캐시가 없는 문단(새로 만든 문서)은 앞 문단의 쪽을 이어 쓴다. 오류 위치 알림용."""
    out: list[int | None] = []
    col, prev, page = 0, None, None
    for p in paras:
        y = _first_line_top(p)
        if y is not None:
            if prev is not None and y < prev:
                col += 1
            prev = y
            page = col // max(1, columns) + 1
        out.append(page)
    return out


# ---- 그림 위 얹기(글자·점) ------------------------------------------------------
# 수학 교사는 글자를 지운 그림 위에 문제와 같은 한/글 수식(점 이름·길이)과 점(●)을 떠 있는 개체로 얹는다(10-26 답).
# 역변환은 그것들을 그 그림의 `:::그림` 펜스 안 `$…$ {x=…cm y=…cm}`·`● {…}` 줄로 되돌린다. 좌표 = 그림 왼쪽 위에서 잰 중심.
# 자리 셈(실한컴 렌더 실측 10-26): 떠 있는 개체의 문단 기준(vertRelTo=PARA) 세로 원점은 문단 앞 간격 위 = 첫 줄 세로 자리 − prev,
# 단 기준 가로 원점은 단 왼끝, 문단 기준 가로 원점은 단 왼끝 + 문단 왼여백. 글자처럼 취급한 그림 혼자인 문단의 그림 위끝은
# 원점 + prev, 왼끝은 줄 시작(+ 가운데면 (줄 폭 − 그림 폭) / 2). 수식 글자는 상자 + 바깥 여백(out_margins) 안쪽이다.
# 그림과 얹은 것이 다른 문단에 앵커돼 있으면 한/글이 저장한 줄 배치(line_segments)로 두 문단의 세로 거리를 잰다.

점_최대 = round(0.3 * CM)  # 이보다 작은 떠 있는 원 = 점(●). 큰 원·타원은 그림에 그려 넣을 도형이라 멈춘다
_얹기_여유 = round(CM)     # 얹은 것의 중심이 그림 상자 밖 이만큼 안이면 그 그림의 것


def _is_ellipse(obj) -> bool:
    return isinstance(obj, Shape) and obj.shape_type == "ellipse"


def is_floating(obj) -> bool:
    """떠 있는(글자처럼 취급하지 않는) 수식·원 — 그림 위에 얹은 글자·점."""
    if not (isinstance(obj, Equation) or _is_ellipse(obj)):
        return False
    return _floating(obj)


def floats_in(p: Paragraph) -> list:
    """문단의 run 바로 아래 떠 있는 수식·원. 글자처럼 취급한 원은 그림 위 점이 아니라 멈춘다."""
    out = []
    for obj in p.objects:
        if is_floating(obj):
            out.append(obj)
        elif _is_ellipse(obj):
            raise ValueError("글자처럼 취급한 원(hp:ellipse) — 그림 위 점은 떠 있는 원으로 얹는다")
    return out


@dataclass(frozen=True)
class Geometry:
    """그림·얹은 것의 자리를 단 기준 좌표로 셀 때 쓰는 것. paras = paraPr id → 정렬·여백, tops = 본문 문단마다
    (단 번호, 문단 기준 세로 원점) — 한/글 줄 배치가 없는 문단은 None."""

    col_width: int
    paras: dict[str, dict]
    tops: list[tuple[int, int] | None]


def para_geometry(doc: HwpxDocument) -> dict[str, dict]:
    """paraPr id → {"align", "left", "right", "intent", "prev"}(case 분기 여백 — 없으면 바로 아래 margin)."""
    out = {}
    for pid, shape in doc.styles.paragraph_properties.items():  # 여백은 case 가지(한/글 2016+가 읽는 것)
        al = shape.alignment.horizontal if shape.alignment is not None and shape.alignment.horizontal else "JUSTIFY"
        mg = shape.margin
        out[pid] = {"align": al, **{k: int(getattr(mg, k) or 0) if mg is not None else 0
                                    for k in ("left", "right", "intent", "prev")}}
    return out


def column_width(doc: HwpxDocument) -> int:
    """구역 0의 단 폭 HWPUNIT = (용지 폭 − 좌우 여백 − 제본 − 단 간격 × (단 수 − 1)) ÷ 단 수."""
    size, mg, cols = doc.page.size(section=0), doc.page.margins(section=0), doc.page.columns(section=0)
    n = cols[0].count if cols else 1
    gap = cols[0].gap if cols and n > 1 else 0
    usable = size.width - (mg.left or 0) - (mg.right or 0) - (mg.gutter or 0)
    return (usable - gap * (n - 1)) // n


def para_tops(paras: list[Paragraph], geo_paras: dict[str, dict]) -> list[tuple[int, int] | None]:
    """문단마다 (단 번호, 문단 기준 세로 원점 = 첫 줄 세로 자리 − prev). 줄 배치가 줄어드는 곳을 새 단으로 센다(page_guess와 같다)."""
    out: list[tuple[int, int] | None] = []
    col, last = 0, None
    for p in paras:
        y = _first_line_top(p)
        if y is None:
            out.append(None)
            continue
        if last is not None and y < last:
            col += 1
        last = y
        out.append((col, y - geo_paras.get(str(p.para_pr_id_ref), {}).get("prev", 0)))
    return out


def _local(obj, pp: dict, col_width: int) -> tuple[int, int]:
    """떠 있는 개체의 (가로 단 기준, 세로 앵커 문단 기준 원점) 왼쪽 위 HWPUNIT."""
    pos = obj.position
    w = obj.box_width
    if pos.vertical_relative_to != "PARA" or (pos.vertical_alignment or "TOP") != "TOP":
        raise ValueError(f"떠 있는 개체의 세로 기준 {pos.vertical_relative_to}·{pos.vertical_alignment} — 문단 기준·위만 되돌린다")
    off = _stored(pos.horizontal_offset)
    rel, al = pos.horizontal_relative_to, pos.horizontal_alignment or "LEFT"
    if rel == "COLUMN" and al == "LEFT":
        x = off
    elif rel == "COLUMN" and al == "CENTER":
        x = (col_width - w) // 2 + off
    elif rel == "PARA" and al == "LEFT":
        x = pp.get("left", 0) + off
    else:
        raise ValueError(f"떠 있는 개체의 가로 기준 {rel}·{al} — 단·문단 기준 왼쪽(단은 가운데도)만 되돌린다")
    return x, _stored(pos.vertical_offset)


class _Fig:
    """원고 그림 블록 하나 — 그림 줄 + 얹은 것. 자리(x, y, w, h)는 앵커 문단 기준(_local과 같은 틀)."""

    def __init__(self, line: str, anchor: int, box: tuple[int, int, int, int], mixed: bool):
        self.line, self.anchor, self.box, self.mixed = line, anchor, box, mixed
        self.overlays: list[Overlay] = []

    def md(self) -> list[str]:
        if not self.overlays:
            return [self.line]
        return [":::그림", self.line, *(overlay_line(o) for o in self.overlays), ":::"]


def _fig_box(pic: PictureObject, p: Paragraph, geo: Geometry) -> tuple[tuple[int, int, int, int], bool]:
    """그림 상자 (x, y, w, h) — 앵커 문단 기준. mixed = 글자처럼 취급했는데 한 문단에 글·다른 개체가 함께 있다."""
    w, h = pic.box_width, pic.box_height
    pp = geo.paras.get(str(p.para_pr_id_ref), {"align": "JUSTIFY"})
    if _floating(pic):
        x, y = _local(pic, pp, geo.col_width)
        return (x, y, w, h), False
    start = pp.get("left", 0) + pp.get("intent", 0)
    line_w = geo.col_width - pp.get("left", 0) - pp.get("right", 0) - pp.get("intent", 0)
    x = start + ((line_w - w) // 2 if pp.get("align") == "CENTER" else 0)
    mixed = bool("".join(_run_text(r) for r in p.runs).strip()) or len(_pics(p)) > 1 \
        or bool(p.tables) or pp.get("align") not in ("CENTER", "LEFT", "JUSTIFY", "DISTRIBUTE")
    return (x, pp.get("prev", 0), w, h), mixed


def _float_item(obj, anchor: int, p: Paragraph, geo: Geometry) -> tuple[Overlay, int, int, int]:
    """떠 있는 수식·원 → (Overlay(좌표 미정), 앵커, 중심 x, 중심 y — 앵커 문단 기준)."""
    w, h = obj.box_width, obj.box_height
    if _is_ellipse(obj):
        if max(w, h) > 점_최대:
            raise ValueError(f"그림 위의 큰 원·타원({w / CM:.2f}×{h / CM:.2f}cm) — 점(●)만 되돌린다, 도형은 그림에 그려 넣는다")
        ov = Overlay("점", None, 0.0, 0.0)
    else:
        ov = Overlay("글자", _수식_원고(obj)[1:-1], 0.0, 0.0)
    x, y = _local(obj, geo.paras.get(str(p.para_pr_id_ref), {}), geo.col_width)
    om = obj.out_margins
    return ov, anchor, x + om.left + w // 2, y + om.top + h // 2


def _attach(figs: list[_Fig], floats: list, geo: Geometry) -> None:
    """얹은 것마다 그 중심을 품는 그림(상자 밖 1cm까지) 하나에 붙인다 — 없거나 둘 이상이면 멈춘다."""
    for ov, anchor, cx, cy in floats:
        name = "점" if ov.kind == "점" else f"${ov.latex}$"
        hits = []
        for f in figs:
            x, y, w, h = f.box
            if f.anchor == anchor:
                dy = cy - y
            else:
                ta, tb = geo.tops[f.anchor], geo.tops[anchor]
                if ta is None or tb is None:
                    raise ValueError(f"그림 위 {name}이 그림과 다른 문단에 있는데 줄 배치(hp:lineseg)가 없다 — 한/글에서 "
                                     "저장한 hwpx로 되돌린다")
                if ta[0] != tb[0]:
                    continue
                dy = tb[1] + cy - ta[1] - y
            dx = cx - x
            if -_얹기_여유 <= dx <= w + _얹기_여유 and -_얹기_여유 <= dy <= h + _얹기_여유:
                hits.append((f, dx, dy))
        if len(hits) != 1:
            raise ValueError(f"떠 있는 {name}을 붙일 그림이 {len(hits)}개 — 그림 위(가장자리 1cm 안)에 놓인 것만 되돌린다")
        f, dx, dy = hits[0]
        if f.mixed:
            raise ValueError(f"그림 위 {name}: 그림이 글·다른 개체와 한 문단에 있다 — 그림만 든 문단의 그림 위 얹기만 되돌린다")
        f.overlays.append(Overlay(ov.kind, ov.latex, round(dx / CM, 2), round(dy / CM, 2)))


def _expand(lines: list) -> list[str]:
    return [x for y in lines for x in (y.md() if isinstance(y, _Fig) else [y])]


def _saver(bins: dict[str, tuple[str, bytes]], image_dir: Path | None):
    """그림 저장기 — 이름표(문항 번호·세트)를 바꿔 가며 그림을 파일로 쓰고 md 그림 줄을 돌려준다."""
    owner = {"label": "", "n": 0}

    def picture(pic: PictureObject, place: tuple[str, int] = ("center", 0)) -> str:
        """그림 → 그림 파일 + md 그림 줄."""
        rid = pic.item_id
        if rid not in bins:
            raise ValueError(f"그림 BinData {rid!r}가 문서에 없다")
        if image_dir is None:
            raise ValueError("그림이 있는데 image_dir가 없다")
        owner["n"] += 1
        ext, data = bins[rid]
        name = f"그림_{owner['label']}_{owner['n']}.png"
        Path(image_dir).mkdir(parents=True, exist_ok=True)
        (Path(image_dir) / name).write_bytes(as_png(data, ext))
        return picture_line(pic, name, place)

    def relabel(label: str) -> None:
        owner.update(label=label, n=0)

    return picture, relabel


def reverse_body(paras: list[Paragraph], heads: set[int], underlined: set[str], *,
                 bins: dict[str, tuple[str, bytes]] | None = None, image_dir: Path | None = None,
                 mono: set[str] = frozenset(), skip_prefix: str | None = None,
                 boxes: dict | None = None, pages: list[int | None] | None = None,
                 para_prs: dict[str, tuple[str, int]] | None = None, geo: Geometry | None = None) -> list[str]:
    """본문 문단(관리박스·꼬리 박스 뺀 것) → md 줄. heads = 자동번호 머리 문단의 index(paras 기준).
    mono = 고정폭 charPr — 이어진 고정폭 문단은 ``` 코드 블록 하나로. skip_prefix(킷 leftover_prefix)를 품은
    문단은 서식 안내 줄이라 건너뛴다. 모르는 구조는 ReverseStop — 문항 번호·쪽 어림(pages, paras 기준)·문단을 붙인다.
    geo(tops는 paras 기준)가 있으면 그림 위에 얹은 글자·점을 그 그림의 `:::그림` 펜스로 되돌린다 — 없으면 얹은 것이
    있을 때 멈춘다. 떠 있는 그림의 자리도 geo의 단 폭으로 가운데인지 본다."""
    picture, relabel = _saver(bins or {}, image_dir)
    out: list = []
    cur: _Question | None = None
    set_rng: tuple[int, int] | None = None
    k = 0
    code: list[str] = []
    figs: list[_Fig] = []  # 지금 문항(또는 세트 지문)의 그림 — 얹은 것은 문항 끝에서 붙인다(앵커가 그림 뒤 문단일 수 있다)
    floats: list = []

    def settle() -> None:
        nonlocal figs, floats
        if floats:
            if geo is None:
                raise ValueError("그림 위에 얹은 글자·점이 있는데 자리를 셀 정보(geo)가 없다")
            _attach(figs, floats, geo)
        figs, floats = [], []

    def flush_code() -> None:
        nonlocal code
        if not code:
            return
        if cur is not None:
            cur.add_block("코드", code)
        elif set_rng is not None:
            out.extend([""] + _block_md("코드", code))
        else:
            raise ValueError("문항 앞에 코드 블록이 있다")
        code = []

    def step(i: int, el) -> None:
        nonlocal cur, set_rng, k
        where = f"문단 {i}"
        if i not in heads and is_code(el, mono):
            code.append(code_text(el))
            return
        flush_code()
        t = paragraph_text(el, underlined, floating_ok=True)
        if i in heads or (_세트.match(t) and not el.tables):
            settle()
        if i in heads:
            if cur is not None:
                out.extend(cur.finish())
            k += 1
            if set_rng and k > set_rng[1]:
                set_rng = None
            relabel(f"{k:02d}")
            cur = _Question(k, t, member=set_rng is not None)
            t = ""  # 머리 글은 이미 썼다 — 머리 문단 안의 표·그림만 아래에서
        elif (m := _세트.match(t)) and not el.tables:
            if cur is not None:
                out.extend(cur.finish())
                cur = None
            set_rng = (int(m.group(1)), int(m.group(2)))
            relabel(f"세트{m.group(1)}")
            out.append(f"## {m.group(1)}~{m.group(2)}. 세트")
            t = t[m.end():].strip()
            if t:
                out.append(t)
            return
        if skip_prefix and skip_prefix in t:
            return
        blocks = [classify_table(tb, underlined, boxes=boxes, picture=picture, mono=mono) for tb in el.tables]
        for pic in _pics(el):
            line = picture(pic, picture_place(pic, el, para_prs or {}, geo.col_width if geo else None))
            if geo is None:
                blocks.append(("그림", [line]))
                continue
            box, mixed = _fig_box(pic, el, geo)
            figs.append(fig := _Fig(line, i, box, mixed))
            blocks.append(("그림", [fig]))
        here = floats_in(el)
        if here and geo is None:
            raise ValueError("떠 있는 수식·점(그림 위 얹기)을 셀 정보(geo)가 없다")
        floats.extend(_float_item(x, i, el, geo) for x in here)
        if cur is None:
            if set_rng is None:
                if t or blocks or here:
                    raise ValueError(f"{where}: 문항 앞에 내용이 있다 {t[:20]!r}")
                return
            for kind, lines in blocks:  # 세트 지문
                out.extend([""] + _block_md(kind, lines))
            if t:
                out.append(t)
            return
        for kind, lines in blocks:
            cur.add_block(kind, lines)
        if t:
            cur.add_text(t, f"{k}번 {where}")

    def stop(e: ValueError, i: int | None) -> ReverseStop:
        el = paras[i] if i is not None else None
        snippet = "" if el is None else re.sub(r"\s+", " ", nested_raw([el])).strip()[:20]
        page = None if not pages else pages[i if i is not None else -1]
        return ReverseStop(str(e), question=k or None, page=page, paragraph=i, snippet=snippet)

    for i, el in enumerate(paras):
        try:
            step(i, el)
        except ReverseStop:
            raise
        except ValueError as e:
            raise stop(e, i) from e
    try:
        flush_code()
        settle()
        if cur is not None:
            out.extend(cur.finish())
    except ReverseStop:
        raise
    except ValueError as e:
        raise stop(e, None) from e
    return _expand(out)


@dataclass(frozen=True)
class FormProfile:
    """역변환이 양식에서 알아야 하는 것 — 학교 킷이 있으면 kit_profile이 짓는다. 킷 없는 양식은 일반 규칙 프로필이
    같은 틀로 짓는다(이슈 #8)."""

    name: str
    tail_marker: str | None             # 꼬리 박스를 가리키는 글(None이면 용지 기준 고정 표로 찾는다)
    skip_prefix: str | None             # 이 글을 품은 문단은 서식 안내 줄 — 건너뛴다
    boxes: dict | None                  # 〈보기〉·자료 박스 모양(None이면 박스를 가리지 않고 격자표로)
    required: tuple[str, ...]           # 원고 머리 필수 키
    front: Callable[[HwpxDocument], dict[str, str | None]]  # 문서에서 읽은 머리 값(못 읽으면 None)
    heads: Callable[[HwpxDocument], list[int]] = question_heads  # 문항 머리 문단 번호(구역 0 최상위)
    start: Callable[[list[int]], int] = lambda heads: 1          # 본문 첫 문단(킷 양식: 관리박스 문단 0 다음)
    tail: Callable[[HwpxDocument], int] | None = None           # 본문 끝(이 문단 앞까지) — None이면 꼬리 박스 글(tail_marker)로


def kit_profile(kit: Kit) -> FormProfile:
    # 본문 첫 문단 = 관리 구역(문단 0 ~ admin.paragraph) 다음 — 관리 구역이 여러 문단인 양식(결재표·유의 상자가 따로)
    본문_첫 = kit.admin.get("paragraph", 0) + 1
    return FormProfile(kit.name, kit.tailbox["match_text"], kit.leftover_prefix, kit.boxes,
                       tuple(kit.front_matter["required"]), lambda doc: kit_front(doc, kit),
                       start=lambda heads: 본문_첫)


def _columns(doc: HwpxDocument) -> int:
    columns = doc.page.columns(section=0)  # 구역 첫머리의 단(hp:secPr 옆 hp:colPr)이 첫 항목
    return columns[0].count if columns else 1


def reverse(src: Path | Source, kit: Kit | FormProfile, *, image_dir: Path | None = None,
            front: dict[str, str] | None = None) -> str:
    """원안지(.hwp·.hwpx 경로 또는 열어 둔 Source) → md v2 전문. 머리 값은 누름틀에서 읽고 front(`--front`)가 이긴다.
    그림은 image_dir에 PNG로. 모르는 구조·읽지 못한 필수 머리 값은 ReverseStop."""
    profile = kit if isinstance(kit, FormProfile) else kit_profile(kit)
    if not isinstance(src, Source):
        with tempfile.TemporaryDirectory() as tmp:  # .hwp 변환 사본 자리 — 그림을 다 꺼낸 뒤 지운다
            return reverse(open_source(Path(src), Path(tmp)), profile, image_dir=image_dir, front=front)
    doc = src.doc
    ps = list(doc.sections[0].paragraphs)
    heads = profile.heads(doc)
    if not heads:
        raise ReverseStop("문항 머리(자동번호 문단 또는 글자 번호 `N.`)를 찾지 못했다 — 원안지가 아닌가?")
    tail = profile.tail(doc) if profile.tail is not None else _tail_index(doc, profile.tail_marker)
    first = profile.start(heads)
    pages = page_guess(ps, _columns(doc))
    # 보존 구간(서술형·논술형 등 — 아직 조판하지 않는다): 다시 조판한 문서는 책갈피로, 원안지는 머리 글로 찾는다
    spans = preserve.ranges(doc)
    keep = spans[0][0] if spans else preserve.find_start_in(ps, heads[0] + 1, tail)
    end = tail if keep is None else keep
    gp = para_geometry(doc)
    geo = Geometry(column_width(doc), gp, para_tops(ps[first:end], gp))
    body = reverse_body(ps[first:end], {i - first for i in heads if first <= i < end}, underlined_char_prs(doc),
                        bins=_bin_items(doc), image_dir=image_dir, mono=mono_char_prs(doc),
                        skip_prefix=profile.skip_prefix, boxes=profile.boxes, pages=pages[first:end],
                        para_prs=para_info(doc), geo=geo)
    if keep is not None:
        body += _preserved(src, ps, keep, tail, image_dir, pages[keep])
    head = resolve_front(profile.front(doc), front or {}, profile.required)
    md = "\n".join(head + body).rstrip() + "\n"
    _check_md(md, len(head))
    return md


def _check_md(md: str, head_lines: int) -> None:
    """되돌린 원고가 원고 문법에 맞는지 — 아니면 그 줄이 든 문항 번호를 대고 멈춘다(조판 단계까지 가서 줄 번호로 알게 두지 않는다)."""
    from .scan import scan_markdown

    errs = scan_markdown(md).errors
    if not errs:
        return
    lines = md.splitlines()
    e = errs[0]
    number = next((m.group(1) for ln in reversed(lines[:e.line_no]) if (m := re.match(r"^##+\s+(\d+)\.", ln))), None)
    raise ReverseStop(f"되돌린 원고가 원고 문법에 맞지 않는다(원고 {e.line_no}줄): {e.reason}",
                      question=int(number) if number else None, snippet=e.text.strip()[:20])


def _preserved(src: Source, ps: list[Paragraph], start: int, end: int, image_dir: Path | None, page: int | None) -> list[str]:
    """보존 구간 [start, end) → `보존_01.hwpx`(image_dir) + 원고 줄(`## 보존` · :::보존 · 미리보기)."""
    if image_dir is None:
        raise ReverseStop("보존 구간(서술형·논술형 등)이 있는데 그 파일을 둘 자리(image_dir)가 없다", page=page, paragraph=start)
    name = "보존_01.hwpx"
    preserve.write_region(src.hwpx, start, end, Path(image_dir) / name)
    lines = [re.sub(r"^\s*(```|:::)+", "", x) for x in preserve.preview_of(ps[start:end])]  # 미리보기가 원고 문법을 깨지 않게
    return ["", "## 보존", f':::보존 src="{name}"', *[x for x in lines if x.strip()], ":::"]


def _given(pairs: list[str]) -> dict[str, str]:
    out = {}
    for x in pairs:
        if "=" not in x:
            raise SystemExit(f"--front 값은 키=값이다: {x!r}")
        k, v = x.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse

    from .kit import load_kit
    from .lint import errors, lint
    from .scan import scan_markdown

    ap = argparse.ArgumentParser(description="원안지(.hwp·.hwpx) → md v2 (그림은 md 옆에 PNG로). 끝 코드: 0 · 1 원고 문법 오류 · 2 멈춤")
    ap.add_argument("원안지", help=".hwp 또는 .hwpx")
    ap.add_argument("--kit", help="학교 킷 폴더 — 없으면 일반 규칙으로 읽는다(등록하지 않은 학교·교과, 이슈 #8)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--front", nargs="*", default=[], metavar="키=값", help="문서에서 읽지 못한 머리 값(예: 학년=1 과목=합성과학)")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    from .generic import generic_profile

    kit = load_kit(Path(a.kit)) if a.kit else None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            src = open_source(Path(a.원안지), Path(tmp))
            md = reverse(src, kit if kit is not None else generic_profile(), image_dir=out.parent, front=_given(a.front))
    except (ReverseStop, SourceError) as e:
        print(f"역변환 멈춤 — {e}")
        return 2
    out.write_text(md, encoding="utf-8")
    for n in src.notes:
        print(f"알림: {n}")
    s = scan_markdown(md)
    unanswered = [q.number for q in s.questions if not any(c.correct for c in q.choices)]
    if unanswered:  # 한/글 초안은 정답 형광펜이 아직 없는 것이 흔하다 — 멈추지 않고 알린다
        print(f"알림: 정답 표시(노랑 형광펜) 없음 {len(unanswered)}문항({', '.join(unanswered)}번) — 원고에서 정답 답지 앞에 `*`를 붙인다")
    if kit is None:
        print("알림: 학교 킷 없이 일반 규칙으로 읽었다 — 문항 머리·박스·머리 값은 추정이다. 원고를 한 번 훑어본다")
    vs = lint(md, md_dir=out.parent, rules=kit.rules if kit else None)
    n_err = len(errors(vs))
    print(f"wrote {out} — 문항 {len(s.questions)} · 배점 합 {sum(x.points or 0 for x in s.questions):.1f}"
          f" · lint 오류 {n_err} · 경고 {len(vs) - n_err}")
    if s.errors:
        print(f"scan 오류 {len(s.errors)}개 — 역변환 md가 원고 문법에 맞지 않는다:")
        for e in s.errors[:5]:
            print(f"  L{e.line_no} {e.reason}: {e.text[:40]!r}")
        return 1
    return 0


if __name__ == "__main__":
    # `-m exam_kit.reverse`로 돌면 이 파일이 __main__으로 한 번 더 읽힌다 — generic.generic_profile이 만드는 FormProfile은
    # exam_kit.reverse의 것이라 여기(__main__)의 isinstance가 거짓이 된다. 패키지 모듈의 main으로 돈다.
    from exam_kit.reverse import main as _main

    raise SystemExit(_main())
