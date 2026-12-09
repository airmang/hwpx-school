"""로컬 조판 엔진(Part B) — 준비된 양식의 샘플 구역을 걷어내고 그 자리에 문항을 쓴다.

compose : 견본 채집(〈보기〉·자료 표, 세트 머리 글자 모양) → 문단 계획(머리·박스·답지·세트 머리) → 문단 보호
          → 샘플 구역 자리에 삽입(꼬리 뒤에 덧붙이지 않는다 — 한컴이 꼬리 뒤 내용을 버린다) → 정답 형광펜.

번호는 쓰지 않는다: 문항 머리는 스타일 `문항자동번호넣기`(paraPr heading NUMBER)라 한글이 `1.`을 그린다.
간격은 빈 문단이 아니라 문항 머리 paraPr의 prev 간격(kit.question_gap)으로만 만든다.
박스(〈보기〉·자료)는 양식 견본 표의 사본이다 — 셀 구조·테두리는 견본 그대로, 내용 셀과 레일 높이만 줄 수에 맞춘다.
md 표는 격자표(제출본 8번 모양), 그림은 회색조 사본, 답항표는 무테 표로 새로 짓는다 — 셋 다 글자처럼 취급한다.
답지는 들어가는 가장 촘촘한 배치형(2행 → 3행 → 5행)으로, 같은 줄 답지는 탭 하나로 잇는다 — 칸 자리는 양식 스타일의 탭.
1행은 기본으로 자동으로 고르지 않는다(G3 판정 09-27 ③) — 원고 머리 `답항: 1행부터`면 1행부터 고르고(1행 → 2행 → 3행 → 5행),
`{답항=1행}`으로 누를 수도 있다. 1행이면 칸을 고르게(가용 폭 ÷ 5, G2 판정 09-26) 문단 자체 탭(파생 tabPr·paraPr)을 단다.
양식 스타일은 그대로다.
원고의 ASCII `~`는 조판 전에 `∼`(U+223C)로 바꾼다(물결).
인라인 수식 `$…$`(LaTeX)은 한/글 수식(hp:equation, 글자처럼 취급)으로 쓴다(equation) — 그 자리 글자 크기를 수식 기준
크기로, 그 조각의 charPr run에 넣는다. 폭·줄 수 추정은 수식을 수식 상자 폭으로 센다. 물결·밑줄은 수식 안을 건드리지 않는다.
"""

from __future__ import annotations

import copy
import dataclasses
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import lxml.etree as ET
from hwpx.document import HwpxDocument
from hwpx.objects import CellMargins
from hwpx_automation.office.exam import profile_form
from PIL import Image, ImageOps

from . import drawing, equation, preserve, q
from .kit import STEM_WORD_BREAKS, Kit, Metrics, admin_paragraphs, style_ids
from .prepare import sample_role, is_sample_table
from .scan import IMG_RE, OVERLAY_RE, TABLE_ROW_RE, Block, Overlay, Question, QuestionSet, Scan, figure_parts, img_attrs
from .verify import question_heads

형광 = "#FFFF00"
_밑줄 = re.compile(r"__(.+?)__")

# 박스 내용 셀 높이 = (줄 수 − 1) × 줄 피치 + kit.metrics.box_extra. 제출본에서 한글이 스스로 늘린 내용 셀 5개 실측:
# 160%는 1760n + 261, 150%는 1652n + 369 — 둘 다 (n − 1) × 피치 + 2021. 한글은 셀을 늘리기만 하고 줄이지 않으므로
# 견본 높이(6336 = 3줄 + 여분 한 줄 가까이)를 두면 짧은 박스 아래가 빈다.
# 로마자 대문자는 반각보다 넓다 — Task 26 렌더 보정(답지 110개를 한 줄씩 렌더해 글리프 끝 − 원문자 시작을 잼):
# 한글·숫자·소문자·기호는 추정이 실측보다 0~9pt 크거나 같았고(안전 쪽), 대문자만 모자랐다(`④ MAC 주소` 실측 67.6 vs
# 추정 58.0 → 글자당 +320). 그래서 대문자를 534 + 320 = 854로 둔다(`I`처럼 좁은 글자는 넉넉해진다 — 안전 쪽).
# 단, +320은 사실상 표본 하나(`MAC`)에 기댄 값이다(`IP` 두 건은 좁은 I 덕에 모자라지 않았다). 대문자가 많은 실제 원고가
# 들어오면(약어·영문 용어) 같은 방식으로 다시 잰다.
# 박스 종류 → (견본 속성, 내용 셀 (열, 행), 레일 열들, 내용 스타일 역할)
# 〈보기〉 항목 내어쓰기(case, HWPUNIT) — 1학기 제출본 교사 박스의 다수 기하(Task 29 판정): ㄱ은 x = 0(앞 공백·왼여백 없음),
# 둘째 줄은 1950. 값 = 앞 공백 없이 내어쓰기를 준 교사 항목 23개(박스 6개)의 내어쓰기 중앙값(−1868~−2040, 최빈값도 −1950).
# 양식 스타일(앞 공백 + −2500)은 제출본 6번 박스만 썼다. 모든 박스에 같은 값을 쓴다.
def _박스(kit: Kit, kind: str) -> tuple[str, tuple[int, int], tuple[int, ...], str]:
    """박스 종류 → (견본 종류, 내용 셀 (열, 행), 레일 열들, 내용 스타일 역할) — 킷 boxes에서."""
    b = kit.boxes[kind]
    return kind, tuple(b["content_cell"]), tuple(b["rails"]), b["style"]


def _박스_넓힌_폭(tbl, rails: tuple[int, ...], d: int) -> dict:
    """견본 박스 표를 d만큼 넓힐 때 앵커 칸마다의 새 폭((행, 열) → 폭, kit.box_fit = column, G5-1) — 레일(양 끝 세로 칸)은
    그대로, 내용 칸 +d. 내용 칸이 셋으로 나뉜 줄(〈보기〉 제목 줄: 옆 칸·제목·옆 칸)은 제목을 가운데에 두고 양옆 칸이 d/2씩."""
    ncols = tbl.column_count
    content = set(range(ncols)) - set(rails)
    middle = sorted(content)[len(content) // 2] if len(content) == 3 else None
    out = {}
    for x in tbl.iter_grid():
        if not x.is_anchor:
            continue
        cols = set(range(x.column, x.column + x.cell.span[1]))
        if content <= cols:
            add = d
        elif middle is not None and cols & content and middle not in cols:
            add = d // 2
        else:
            add = 0
        out[(x.row, x.column)] = x.cell.width + add
    return out


_항목_박스 = ("보기", "조건")  # 항목(ㄱ.·∙) 박스 — 글만 받고, 항목 문단 모양(item_pr)을 쓴다
# 자료·〈조건〉 박스 글 줄의 머리 기호 — 킷 typeset.box_hanging이면 둘째 줄부터 이 기호 뒤 글자 자리에서 시작한다(내어쓰기).
# 연수자료 '문단 내어쓰기(shift + Tab)'를 조판이 한다. 〈보기〉 항목은 따로(bogi_hanging_indent — 제출본 실측).
_줄_머리 = re.compile(r"^(?:\([가-힣ㄱ-ㅎA-Za-z0-9]\)|[∘◦※*]|[ㄱ-ㅎ]\.|[가-힣]{1,4}:)\s+")
_항목_머리 = re.compile(r"^(?:[ㄱ-ㅎ]\.|[∘◦∙•·])")  # 항목 박스 안 글 줄이 항목(ㄱ.·∘)인가 — 아니면 제시문(킷 box_prose)


def box_kind(kit: Kit, block: Block) -> str:
    """원고 블록 → 킷 박스 종류. 자료는 킷에 항목형 견본(use_when_items)이 있고 글 줄이 모두 그 모양이면 그 견본."""
    if block.kind not in kit.boxes:
        raise ValueError(f"L{block.line_no} :::{block.kind} — 이 킷({kit.name})에는 그 박스 견본이 없다")
    for kind, spec in kit.boxes.items():
        if kind.startswith(block.kind) and kind != block.kind and isinstance(spec, dict) and spec.get("use_when_items"):
            rx = re.compile(spec["use_when_items"])
            texts = [ln for ln in block.lines if ln.strip()]
            if texts and all(rx.match(ln.strip()) for ln in texts):
                return kind
    return block.kind

# 격자표·답항표 — 제출본 8번 표 실측: 셀 안여백 510/141, 바깥 여백 위아래 284, 한 줄 행 = 글자 1100 + 위아래 여백 282
# (표 높이 4146 = 3 × 1382). 글자처럼 취급한 개체의 줄 = 개체 높이 + 바깥 여백 + (피치 − 1100)(lineseg spacing 660).
# 답항 배치형 → (역할, 줄마다 답지 수). 5행은 한 줄에 하나(길면 내어쓰기로 접힌다)라 늘 들어간다.
배치형 = {"1행": ("choice1", (5,)), "2행": ("choice2", (3, 2)), "3행": ("choice3", (2, 2, 1)), "5행": ("choice5", (1,) * 5)}
자동_배치형 = ("2행", "3행", "5행")  # 1행은 눌러 둘 때만(G3 판정 09-27 — 짧은 답지도 두 줄로)
# 원고 머리 `답항: 1행부터`면 1행부터 고른다 — 답이 짧은 과목(수학 실물: 1행 배치가 주력, 10-01 오너 결정 3-가)
자동_배치형_1행부터 = ("1행",) + 자동_배치형
CM = 72000 / 25.4  # 1 cm = 2834.6 HWPUNIT
발문_이음_왼여백 = 1680  # 발문 둘째 줄부터의 자리(렌더 실측: 발문 이음 줄 첫 글리프 dx 17.3~17.8pt, 1770이면 참고 줄이 0.9pt 오른쪽) — 〈보기〉 뒤 참고 줄을 여기에 맞춘다
그림_DPI = 300      # 그림 원래 크기 = 원본 px ÷ 300dpi(인쇄 규격, Task 30) — 원고 폭이 이보다 작으면 줄여 넣는 것
점_지름 = 340       # 그림 위에 얹는 점(●) 지름 HWPUNIT(3.4pt ≈ 1.2mm) — 기하 원안지 그림의 점(선과 겹치지 않은 것) 실측
선_굵기 = {"선": 85, "점선": 60, "호": 45, "직각": 55}  # 도형 개체 선 굵기 hp:lineShape width — 교사 원안지 그림 선 0.6~0.9pt 실측(10-23)
수식_글꼴 = "HancomEQN"  # 킷 typeset.equation_font가 없을 때 — 한/글 기본 수식 글꼴. 교사 원안지 실측(10-26): 기하 원안지
                        # 수식 230개·답변 파일 20개 모두 HancomEQN. python-hwpx add_equation은 HYhwpEQ를 적는다(더 가늘다 — owner 지적)
겹침_비율 = 0.02    # 얹은 글자 자리 밑 그림의 어두운 점(L < 110) 비율이 이보다 크면 글자가 그림 선과 겹친다 — 교사 예시 문항
                    # 실측(10-26): 제자리 9개 모두 0.000, 0.30cm 밀린 E·H·2는 0.062~0.188


def _picture_attrs(block: Block) -> dict:
    """그림 블록의 그림 줄 속성(src·width_cm·align·indent_cm) — `:::그림` 펜스면 안의 그림 줄에서."""
    if block.attrs.get("src") is not None:
        return {"align": "center", "indent_cm": 0.0, **block.attrs}
    m = next((IMG_RE.match(ln.strip()) for ln in block.lines if IMG_RE.match(ln.strip())), None)
    if m is None:
        raise ValueError(f"L{block.line_no} :::그림 안에 그림 줄이 없다")
    return img_attrs(m)


def natural_width_cm(px: int) -> float:
    """그림 원본 폭(px)의 인쇄 크기(cm) — 그림_DPI 기준."""
    return px / 그림_DPI * 2.54
# 둘째 행에서만 본다 — 대시 하나 이상(GFM). `:-:`도 구분행(G5-4: 전에는 3개 미만이면 글자 행으로 찍혔다)
_구분행 = re.compile(r"^\|?(\s*:?-+:?\s*\|)+\s*(:?-+:?\s*)?$")
_코드_번호 = re.compile(r"^(\d{2})  (.*)$")  # 코드 줄 번호 'NN␣␣' (kit.code_style = gutter, G5-2)


def _가림(text: str, m: Metrics):
    """원고 글 → (가린 글, 가린 글 조각의 추정 폭 함수, 수식들) — 가린 글은 수식 하나가 글자 하나(equation.mask),
    수식 폭은 수식 상자 폭 + 바깥 여백(기준 크기 m.char_height)."""
    masked, maths = equation.mask(text)
    ws = [equation.width(x, m.char_height) for x in maths]

    def 폭(s: str) -> int:
        return sum(ws[k] if (k := equation.자리_번호(ch)) is not None else m.char(ch) for ch in s)

    return masked, 폭, maths


def _글폭(text: str, m: Metrics) -> int:
    """원고 글의 추정 폭 — 수식 `$…$`은 수식 상자 폭으로 센다."""
    masked, 폭, _ = _가림(text, m)
    return 폭(masked)


def _긴_낱말(text: str, m: Metrics) -> int:
    """띄어쓰기로 나눈 낱말 가운데 가장 넓은 것의 추정 폭 — 수식 `$…$`은 안에 공백이 있어도 한 낱말이다."""
    masked, 폭, _ = _가림(text, m)
    return max(폭(t) for t in re.split(r"\s+", masked.strip()))


def _글(segs) -> str:
    """문단 조각들의 글(오류 알림용) — 수식은 원고 표기 `$…$`로."""
    return "".join(t.source if isinstance(t, equation.Math) else t for t, _ in segs)


def _바꾸기(text: str, pairs) -> str:
    for old, new in pairs:
        text = text.replace(old, new)
    return text


def 물결(text: str, pairs=()) -> str:
    """킷 typeset.text_replace의 (찾을 글, 바꿀 글)을 차례로 바꾼다. 예: ASCII `~` → `∼`(U+223C) — 어떤 양식 글꼴에서는
    `~`가 위로 뜬 작은 물결 `˜`로 찍힌다(세트 머리 `[7∼8]`은 `∼`). 수식 `$…$` 안은 그대로 둔다(LaTeX의 `~`는 띄움이다)."""
    return equation.outside(text, lambda s: _바꾸기(s, pairs))


def _물결_블록(b: Block, pairs) -> Block:
    """블록 글 줄·답항표 머리 — 그림 줄(경로)은 글이 아니라 그대로 둔다. 코드 줄(코드 블록, 자료 안의 ``` 사이)은 수식이
    없는 글이라 원래대로 모두 바꾼다."""
    lines, code = [], b.kind == "코드"
    for ln in b.lines:
        if b.kind != "코드" and ln.strip().startswith("```"):
            code = not code
            lines.append(_바꾸기(ln, pairs))
        elif IMG_RE.match(ln.strip()):
            lines.append(ln)
        else:
            lines.append(_바꾸기(ln, pairs) if code else 물결(ln, pairs))
    lines = tuple(lines)
    attrs = dict(b.attrs)
    if isinstance(attrs.get("머리"), list):
        attrs["머리"] = [물결(h, pairs) for h in attrs["머리"]]
    return dataclasses.replace(b, lines=lines, attrs=attrs)


def _물결_문항(qn: Question, pairs) -> Question:
    return dataclasses.replace(qn, stem=tuple(물결(x, pairs) for x in qn.stem),
                               blocks=tuple(_물결_블록(b, pairs) for b in qn.blocks),
                               choices=tuple(dataclasses.replace(c, text=물결(c.text, pairs)) for c in qn.choices))


def 물결_원고(scan: Scan, pairs=()) -> Scan:
    """조판에 들어가는 글(발문·답지·자료·〈보기〉·표 칸·답항표 칸·세트 지문)에 킷 글자 바꾸기를 모두 — 원고 문법에 예외 자리(코드 등)가 없다."""
    return dataclasses.replace(
        scan, questions=tuple(_물결_문항(q, pairs) for q in scan.questions),
        sets=tuple(dataclasses.replace(s, passage=tuple(물결(x, pairs) for x in s.passage),
                                       blocks=tuple(_물결_블록(b, pairs) for b in s.blocks))
                   for s in scan.sets))


def _줄_추정(text: str, first: int, rest: int, m: Metrics) -> list[int]:
    """문단의 줄마다 수식 때문에 늘어나는 높이(HWPUNIT, 없으면 0) — 목록 길이가 곧 줄 수. first/rest = 첫 줄·다음 줄 가용 폭.

    렌더 실측: 한글은 낱말 안에서도 글자 단위로 줄이 바뀐다(`만/큼`). 로마자·숫자 낱말은 통째로 넘어가고,
    한 줄보다 길면 글자 단위로 끊긴다. 줄 끝 공백은 넘쳐도 된다. 수식은 한 덩어리다.
    한/글은 수식이 든 줄의 높이(lineseg vertsize)를 수식 높이까지 늘리고 줄 사이(spacing)는 그대로 둔다(합성 식 저장본:
    높이 2500 수식 줄의 vertsize 2500, spacing 600은 다른 줄과 같다) — 늘어나는 높이 = 가장 높은 수식 − 글자 높이로 어림한다.
    """
    masked, 폭, maths = _가림(text, m)
    extra, avail, cur = [0], first, 0
    for tok in re.findall(r"[!-~]+|.", masked):
        w = 폭(tok)
        k = equation.자리_번호(tok) if len(tok) == 1 else None
        up = 0 if k is None else max(0, equation.height(maths[k], m.char_height) - m.char_height)
        if tok == " " or cur + w <= avail:
            cur += w
            extra[-1] = max(extra[-1], up)
            continue
        if cur:
            extra.append(0)
            avail, cur = rest, 0
        while w > avail:
            extra.append(0)
            w, avail = w - avail, rest
        cur = w
        extra[-1] = max(extra[-1], up)
    return extra


def estimate_lines(text: str, first: int, rest: int, m: Metrics) -> int:
    """문단이 차지할 줄 수. first/rest = 첫 줄·다음 줄 가용 폭(HWPUNIT) — 나누는 규칙은 _줄_추정."""
    return len(_줄_추정(text, first, rest, m))


def estimate_extra(text: str, first: int, rest: int, m: Metrics) -> int:
    """수식 때문에 문단이 늘어나는 높이의 합(HWPUNIT) — 줄마다 그 줄의 가장 높은 수식(_줄_추정)."""
    return sum(_줄_추정(text, first, rest, m))


def _칸_글_높이(text: str, avail: int, pitch: int, m: Metrics) -> int:
    """칸 글(`\\n` = 줄바꿈)의 높이 − 글자 높이 = (줄 수 − 1) × 피치 + 수식 때문에 늘어나는 높이."""
    pieces = [p.replace("__", "") for p in text.split("\n")]
    lines = sum(estimate_lines(p, avail, avail, m) for p in pieces)
    return (lines - 1) * pitch + sum(estimate_extra(p, avail, avail, m) for p in pieces)


def fits(widths: list[int], rows: tuple[int, ...], starts: list[int], end: int, gap: int) -> bool:
    """줄마다 k번째 답지가 칸 starts[k]에서 시작해 다음 칸(줄의 마지막 답지는 단 끝 end) gap 앞에서 끝나는가.

    넘치면 한글은 탭을 그다음 탭 자리로 보내 칸이 어긋나고, 줄의 마지막 답지면 줄이 접힌다.
    """
    it = iter(widths)
    for n in rows:
        for k in range(n):
            stop = starts[k + 1] if k + 1 < n else end
            if starts[k] + next(it) + gap > stop:
                return False
    return True


def md_cells(row: str) -> list[str]:
    """`| a | b |` → ['a', 'b'] — 수식 `$…$` 안의 `|`(절댓값 등)로는 칸을 나누지 않는다."""
    return equation.split_cells(row)


def parse_md_table(lines, where: str) -> tuple[list[str] | None, list[list[str]]]:
    """md 표 줄들 → (머리행 또는 None, 본문 행들). 둘째 줄이 `|---|`면 첫 줄이 머리행이다."""
    rows = list(lines)
    header = None
    if len(rows) >= 2 and _구분행.match(rows[1].strip()):
        header, rows = md_cells(rows[0]), rows[2:]
    body = [md_cells(r) for r in rows]
    widths = {len(r) for r in ([header] if header else []) + body}
    if len(widths) != 1:
        raise ValueError(f"{where} 표의 열 수가 행마다 다르다: {sorted(widths)}")
    return header, body


_줄바꿈 = re.compile(r"\s*<br\s*/?>\s*", re.I)


def _br(text: str) -> list[str]:
    """md 표 칸 글 → 원고가 `<br>`로 나눈 토막들(조판은 칸 안 줄바꿈 hp:lineBreak로 잇는다)."""
    return _줄바꿈.split(text)


def column_widths(rows: list[list[str]], total: int, minimum: int, pad: int = 0, *, m: Metrics) -> list[int]:
    """열 폭 = 열에서 가장 긴 칸의 글자 폭 + pad(셀 좌우 여백)에 비례, 최소 minimum, 합은 정확히 total.

    pad를 비례 몫에 넣어야 짧은 머리(`출석률`)가 최소 폭에 걸려 두 줄로 접히지 않는다 — 글자 폭 합이 total 안이면
    모든 열이 제 글자 폭 이상을 받는다.
    """
    n = len(rows[0])
    if n * minimum > total:
        raise ValueError(f"표가 {n}열이라 열 폭 {minimum} 이상으로 {total}에 들어가지 않는다")
    weight = [max(_글폭(r[c].replace("__", ""), m) for r in rows) + pad or 1 for c in range(n)]
    if sum(max(w, minimum) for w in weight) > total:
        # 모든 칸 글이 한 줄에 못 들어간다 — 비례로 나누면 모든 열이 조금씩 모자라 낱말 한가운데서 접힌다(Task 19 렌더:
        # `가나다`가 `가나/다`로). 열마다 가장 긴 낱말(띄어쓰기 단위) + pad를 먼저 주고, 남는 폭을 모자란 만큼에 비례해 나눈다.
        word = [max(_긴_낱말(r[c].replace("__", ""), m) for r in rows) + pad for c in range(n)]
        low = [max(minimum, w) for w in word]
        if sum(low) <= total:
            extra = [max(0, weight[c] - low[c]) for c in range(n)]
            rest, ex = total - sum(low), sum(extra)
            out = [low[c] + (int(rest * extra[c] / ex) if ex else 0) for c in range(n)]
            out[max(range(n), key=lambda c: extra[c] if ex else weight[c])] += total - sum(out)
            return out
    fixed: set[int] = set()
    while True:  # 최소 폭에 걸린 열은 최소로 묶고 나머지를 다시 나눈다
        free = [c for c in range(n) if c not in fixed]
        room = total - minimum * len(fixed)
        s = sum(weight[c] for c in free)
        small = {c for c in free if room * weight[c] / s < minimum}
        if not small:
            break
        fixed |= small
    out = [minimum if c in fixed else int(room * weight[c] / s) for c in range(n)]
    out[max(free, key=lambda c: weight[c])] += total - sum(out)  # 반올림 나머지는 가장 넓은 열에
    return out


def derive_para_pr(header, base: str, *, prev: int | None = None, align: str | None = None,
                   break_setting: dict | None = None, tab_pr: str | None = None, margins: dict | None = None,
                   condense: int | None = None) -> str:
    """base paraPr의 복제 id — prev·margins(intent·left·right·next)면 그 여백을 case 분기 = 값, default 분기 = 2배로(양식 실측).

    값이 None인 여백은 base 그대로 둔다. tab_pr면 탭 정의(tabPrIDRef)도 바꾼다. python-hwpx 7.0의
    ensure_paragraph_format이 한/글처럼 case 분기에 값, default 분기에 2배를 쓰고, 두 분기까지 같은 모양만 재사용한다.
    """
    want = dict(margins or {})
    if prev is not None:
        want["prev"] = prev
    return header.ensure_paragraph_format(base_para_pr_id=base, alignment=align, margins=want or None,
                                          break_setting=break_setting, tab_pr_id_ref=tab_pr, condense=condense)


def case_prev(header, pid: str) -> int:
    """paraPr pid의 문단 위 간격(case 분기, HWPUNIT)."""
    shape = header.paragraph_property(pid)  # 여백은 case 분기(한/글 2016+가 읽는 것)
    return int(shape.margin.prev or 0) if shape is not None and shape.margin is not None else 0


@dataclass(frozen=True)
class Samples:
    """샘플 구역의 양식 견본 — 문서 안 공개 객체(조판이 샘플 구역을 지우기 전에 박스가 copy_to로 복사한다, Task 23)."""

    보기_tbl: object  # 문서 안 견본 표(공개 객체) — 박스는 이것을 copy_to로 복사한다
    자료_tbl: object
    세트_charpr: str  # `[a∼b]` 표지의 글자 모양(13pt 굵게) — 양식 견본 run에서 읽는다
    번호_charpr: str | None = None  # 글자 번호(킷 number literal)의 글자 모양 — 견본 번호 run에서 읽는다
    extra: dict = field(default_factory=dict)  # 보기·자료 밖의 견본(〈조건〉·◦ 자료 등) — 킷 boxes 종류 → 표

    def source(self, kind: str):
        t = {"보기": self.보기_tbl, "자료": self.자료_tbl}.get(kind) if kind in ("보기", "자료") else self.extra.get(kind)
        if t is None:
            raise ValueError(f"견본 {kind} 표가 없다(harvest_samples로 뜬 견본만 박스로 복사한다)")
        return t


@dataclass
class ComposeResult:
    answers: dict[str, str]
    layouts: dict[str, str]
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _틀:
    """:::도형 자리를 잡는 보이지 않는 틀의 계획(HWPUNIT) — materialize가 그린다."""

    width: int
    height: int


@dataclass(frozen=True)
class _그림:
    """글자처럼 취급하는 그림의 계획 — 그림 항목(bid)은 계획 때 문서에 넣고, 개체는 materialize가 짓는다(_put_picture)."""

    bid: str
    width: int
    height: int


_대각_머리 = re.compile(r"^(.+?)\s*[＼\\]\s*(.+)$")  # md 표 머리 첫 칸 '실제＼예측'(전각) 또는 '실제\\예측'


@dataclass(frozen=True)
class _칸:
    """칸 문단의 계획 — segs의 charPr가 None이면 역할 스타일 charPr, pid가 None이면 역할의 칸 문단 모양, mark는 그 글자에 형광펜."""

    segs: tuple
    role: str
    pid: str | None = None
    mark: str | None = None
    then: "_칸 | None" = None  # 같은 칸의 다음 문단(대각선 머리 칸 '실제＼예측' — 오른쪽 위·왼쪽 아래)


@dataclass
class _표:
    """글자처럼 취급하는 표의 계획 — cells[행][열] = (칸 문단 계획, borderFill). 칸은 표 안여백을 쓴다(hasMargin=0)."""

    cells: list
    widths: list
    heights: list
    bf: str
    in_margin: dict
    out_margin: dict


@dataclass
class _박스계획:
    """박스의 계획 — 견본 표(문서 안 공개 객체)를 materialize가 copy_to로 복사해 내용 칸을 채운다.

    items: ("글", 칸 문단 계획) 또는 ("개체", 칸 문단 계획, _표|_그림). h: 글 줄 높이 합(개체 줄은 짓고 나서 더한다).
    widen: 단 폭 박스로 넓힐 HWPUNIT(없으면 None). widths: 넓힌 뒤의 앵커 칸 폭((행, 열) → 폭)."""

    src: object
    content: tuple
    rails: tuple
    role: str
    items: list
    h: int
    pitch: int
    widen: int | None
    widths: dict
    inline: bool
    title: tuple[str, str] | None = None  # 다른 견본을 빌린 박스(킷 boxes.<종류>.from)의 제목 바꾸기 (견본 제목, 이 박스 제목)


@dataclass
class _Para:
    """삽입 전 문단 계획. segs의 charPr가 None이면 그 역할 스타일의 charPr."""

    role: str
    segs: list[tuple[str | equation.Math, str | None]]
    keep: bool = False
    gap: bool = False
    brk: str | None = None  # 나눔 지시("column"·"page") — 문항 묶음 첫 문단에만(원고 {단나눔}·{쪽나눔})
    mark: str | None = None  # 형광펜을 칠할 원문자
    obj: object | None = None  # 이 문단의 유일한 내용인 개체 계획(_틀·_그림·_표·_박스계획)
    align: str | None = None  # 문단 정렬을 바꿀 때만(그림은 가운데)
    tabs: list[int] = field(default_factory=list)  # segs 속 \t마다 hp:tab width(추정 — 한글이 다시 잰다)
    left: int | None = None  # 왼여백을 바꿀 때만(〈보기〉 뒤 참고 줄 — 발문 이음 줄 자리)
    overlays: list[Overlay] = field(default_factory=list)  # obj(그림) 위에 얹을 글자·점 — 같은 문단에 떠 있는 개체로
    room: tuple[int, int] = (0, 0)  # 얹은 글자가 그림 위·아래로 나가는 만큼 문단 위·아래 간격을 더한다(HWPUNIT)
    stem: bool = False  # 발문 문단(머리·발문 이음·블록 뒤 참고 줄·세트 지문) — 습관 stem_align·stem_word_break·stem_condense를 받는다
    drawing: object | None = None  # obj(보이지 않는 틀) 위에 그릴 :::도형(drawing.Drawing) — 선·면·곡선을 떠 있는 개체로
    tab_stops: tuple[int, ...] = ()  # 문단 자체 탭(단 왼끝 기준 HWPUNIT) — 탭으로 열을 맞춘 답항표 줄
    tab_kind: str = "LEFT"  # tab_stops의 탭 종류(LEFT·CENTER)
    flow: bool = False  # 세트 지문 문단 — 보호 묶음에서 뺀다(keepWithNext·keepLines 끔, 외톨이줄 보호 켬): 긴 지문은 단·쪽
    #                     어디서든 나뉘어 공백 없이 이어진다(11-23 owner). layout.group_starts가 외톨이줄 보호로 지문 문단을 알아본다


def _body_region(doc: HwpxDocument, kit: Kit) -> tuple[int, int]:
    """조판기가 바꿀 샘플 구역(최상위 문단 번호, 양 끝 포함) — 킷 sample_region."""
    if kit.sample_region == "admin_to_tail":  # 관리 구역(문단 0 ~ admin.paragraph) 뒤 ~ 꼬리 박스(마지막 문단) 앞 전부
        return kit.admin["paragraph"] + 1, len(doc.sections[0].paragraphs) - 2
    prof = profile_form(doc, role_style_names=kit.styles)
    return prof.body_start, prof.body_end


def _set_marker_char_pr(doc: HwpxDocument, kit: Kit, number_char_pr: str | None) -> str:
    """양식에 세트 표지 견본이 없을 때 쓸 글자 모양 — 문항 번호 글자 모양(글자 번호 양식), 없으면 본문(normal) 스타일
    글자 모양에서 킷 set_marker의 높이·굵게만 바꾼 것(같은 모양이 있으면 재사용)."""
    sm = kit.set_marker
    base = number_char_pr or style_ids(doc)[kit.styles["normal"]][2]
    return doc.styles.ensure_run(base_char_pr_id_ref=base, size=sm["char_height"] / 100, bold=bool(sm["bold"]))


def harvest_samples(doc: HwpxDocument, kit: Kit) -> Samples:
    """샘플 구역에서 〈보기〉(4×5)·자료(3×3) 견본 표와 세트 표지 charPr를 뜬다 — 견본 표가 없으면 '양식이 바뀌었다'.
    세트 표지 견본이 없는 양식(세트 문항이 없는 시험지)은 킷 set_marker 값으로 글자 모양을 짓는다."""
    start, end = _body_region(doc, kit)
    ids = style_ids(doc)
    paras = list(doc.sections[0].paragraphs)[start:end + 1]
    tables = [t for p in paras for t in p.tables]
    보기, 자료 = (next((t for t in tables if is_sample_table(t, kit.boxes[k], ids[kit.styles[sample_role(kit.boxes[k])]][0])), None)
                for k in ("보기", "자료"))
    sm = kit.set_marker
    표지_re = re.compile(sm["pattern"])
    표지 = next((r.get("charPrIDRef") for p in paras for r in p.element.findall(q("hp", "run"))
               if 표지_re.match("".join(r.itertext()).strip())), None)
    실패 = [what for what, v in (("〈보기〉 견본", 보기), ("자료 견본", 자료)) if v is None]
    if 실패:
        raise ValueError("양식이 바뀌었다: 샘플 구역에 " + ", ".join(실패) + " 없음")
    번호 = None
    if kit.number["mode"] == "literal":
        번호_re = re.compile(kit.number["sample_pattern"])
        번호 = next((r.get("charPrIDRef") for p in paras for r in p.element.findall(q("hp", "run"))
                   if 번호_re.match("".join(t.text or "" for t in r.findall(q("hp", "t"))))), None)
        if 번호 is None:
            raise ValueError("양식이 바뀌었다: 샘플 구역에 글자 번호 견본(킷 number.sample_pattern) 없음")
    if 표지 is None:  # 세트 문항이 없는 양식(작년 시험지를 양식으로 받은 경우 흔하다) — 킷 set_marker 값으로 글자 모양을 짓는다
        표지 = _set_marker_char_pr(doc, kit, 번호)
    cp = doc.styles.char_property(표지)
    if cp is None or cp.attributes.get("height") != str(sm["char_height"]) or ("bold" in cp.child_attributes) != sm["bold"]:
        raise ValueError(f"양식이 바뀌었다: 세트 표지 charPr {표지}가 킷 set_marker(높이 {sm['char_height']}, 굵게 {sm['bold']})와 다르다")
    extra = {}
    for kind, spec in kit.boxes.items():
        if kind in ("보기", "자료") or not isinstance(spec, dict):
            continue
        if spec.get("from"):  # 양식에 견본이 없는 박스(예: 〈조건〉) — 다른 견본(〈보기〉)을 빌려 제목만 바꾼다(_put_box)
            extra[kind] = {"보기": 보기, "자료": 자료}.get(spec["from"]) or extra.get(spec["from"])
            if extra[kind] is None:
                raise ValueError(f"킷 boxes.{kind}.from {spec['from']!r} — 그 견본이 없다")
            continue
        t = next((t for t in tables if is_sample_table(t, spec, ids[kit.styles[sample_role(spec)]][0])), None)
        if t is None:
            raise ValueError(f"양식이 바뀌었다: 샘플 구역에 {kind} 견본 없음")
        extra[kind] = t
    return Samples(보기, 자료, 표지, 번호, extra)


class _Composer:
    def __init__(self, doc: HwpxDocument, kit: Kit, samples: Samples, *, answer_key: bool,
                 image_root: Path | None = None):
        self.doc, self.kit, self.samples, self.answer_key = doc, kit, samples, answer_key
        self.image_root = image_root
        self.flow = False  # 단 나눔 flow — 문항이 같은 쪽 오른쪽 단으로 이어질 수 있다(블록 사이에서만)
        self.header = doc.parts.headers[0]
        ids = style_ids(doc)
        self.style = {role: ids[name] for role, name in kit.styles.items()}  # role → (style, paraPr, charPr)
        self._pp: dict[tuple, str] = {}
        self._ul: dict[str, str] = {}
        self._bf: dict[tuple, str] = {}
        self.answers: dict[str, str] = {}
        self.layouts: dict[str, str] = {}
        self.notes: list[str] = []
        self.자동 = 자동_배치형  # 답지 배치형 자동 선택 차례 — plan이 원고 머리(답항)로 정한다

    # ---- 서식 파생 -----------------------------------------------------------

    def role(self, name: str) -> str:
        """선택 역할(kit OPTIONAL_STYLE_ROLES) — 킷 styles에 있으면 그 역할, 없으면 바탕글(normal)."""
        return name if name in self.style else "normal"

    @property
    def bogi_hanging(self) -> int:
        """〈보기〉 항목 내어쓰기(case) — 스타일 기반 킷이면 양식 보기 스타일의 내어쓰기, 아니면 습관값."""
        if self.kit.style_based:
            return self._margins("box_guide").get("intent", 0)
        return self.kit.bogi_hanging_indent

    def para_pr(self, role: str, *, keep: bool, gap: bool, align: str | None = None, left: int | None = None,
                room: tuple[int, int] = (0, 0), stem: bool = False, tab_stops: tuple[int, ...] = (),
                tab_kind: str = "LEFT", flow: bool = False) -> str:
        """역할 스타일 paraPr의 복제 — keepWithNext=keep, keepLines=1, gap이면 prev = question_gap(case)·2배(default).

        1행답항은 한 번에 균등 칸 탭(tab_pr)도 단다 — 양식의 1행답항 문단·스타일은 그대로. room = (위, 아래) 더 띄울 간격
        (그림 위에 얹은 글자가 그림 밖으로 나가는 만큼 — 위·아래 문단 글과 겹치지 않게).
        """
        if stem and align is None:
            align = self.kit.stem_align  # 습관(예: 수학 교사 왼쪽 정렬) — 없으면 양식 스타일
        key = (role, keep, gap, align, left, room, stem, tab_stops, tab_kind, flow)
        if key in self._pp:
            return self._pp[key]
        base = self.style[role][1]
        margins = {"left": left} if left is not None else None
        if room != (0, 0):
            mg = self._margins(role)
            margins = {**(margins or {}), "prev": mg.get("prev", 0) + room[0], "next": mg.get("next", 0) + room[1]}
        if role == "number" and self.kit.typeset.get("stem_hanging") == "space":
            # 발문이 다음 줄로 넘어가면 번호 자릿수와 무관하게 공백 한 칸만 들여 쓴다(학교 B 결정표 6) — 첫 줄은 그대로.
            # 한글 문단: 왼여백은 모든 줄, 음수 intent(내어쓰기)는 둘째 줄부터 |intent|만큼 더 들어간다(09-29 렌더 실측)
            margins = {"intent": -self.kit.metrics.space}
        breaks: dict = ({"keep_with_next": False, "keep_lines": False, "widow_orphan": True} if flow
                        else {"keep_with_next": keep, "keep_lines": True})
        condense = None
        if stem:  # 발문의 한글 줄 나눔 기준·공백 최소값(G5-8) — 한 모양으로 함께 정한다
            if self.kit.stem_word_break:
                breaks["break_non_latin_word"] = STEM_WORD_BREAKS[self.kit.stem_word_break]
            condense = self.kit.stem_condense
        pid = derive_para_pr(self.header, base, prev=self.kit.question_gap if gap else None,
                             align=align, break_setting=breaks, margins=margins, condense=condense,
                             tab_pr=self.tab_pr(list(tab_stops), tab_kind) if tab_stops
                             else self.tab_pr(self.slots(role)[1:]) if role == "choice1" else None)
        self._pp[key] = pid
        return pid

    def tab_pr(self, positions: list[int], kind: str | None = None) -> str:
        """왼쪽 탭 positions(단 왼끝 기준 HWPUNIT)의 tabPr id — 1행답항 스타일 tabPr을 본뜬다: 탭마다 hp:switch 하나,
        case 분기 = pos(unit HWPUNIT), default 분기 = 2배(양식 실측 6000 → 12000). 같은 모양이 있으면 재사용."""
        styles = self.doc.styles
        shape = styles.paragraph_property(self.style["choice1"][1])
        src = styles.tab_property(shape.tab_pr_id_ref) if shape is not None else None
        switch = None if src is None else src.version_switch
        if switch is None or switch.case is None or not switch.case.tab_stops \
                or switch.default is None or not switch.default.tab_stops:
            raise ValueError(f"양식이 바뀌었다: {self.kit.styles['choice1']} tabPr에 hp:switch case/default tabItem이 없다")
        item = switch.case.tab_stops[0]  # 탭 종류·채울 모양은 양식 탭 그대로
        return styles.ensure_tab_definition(
            tab_stops=[{"pos": pos, "type": kind or item.type or "LEFT", "leader": item.leader or "NONE"} for pos in positions],
            auto_tab_left=src.auto_tab_left, auto_tab_right=src.auto_tab_right)

    def underline(self, base: str) -> str:
        """base charPr와 밑줄(BOTTOM)만 다른 charPr — 있으면 재사용, 없으면 복제."""
        if base in self._ul:
            return self._ul[base]
        styles = self.doc.styles
        src = styles.char_property(base)
        if src is not None and "underline" not in src.child_attributes:
            # 옛 판처럼 밑줄 자식이 없으면 이미 있는 쌍둥이(밑줄만 BOTTOM·SOLID)만 다시 쓰고, 없으면 거부한다.
            def 모양(s) -> tuple:
                return s.attributes, {k: v for k, v in s.child_attributes.items() if k != "underline"}

            def 같다(s) -> bool:
                u = s.child_attributes.get("underline")
                return u is not None and u.get("type") == "BOTTOM" and u.get("shape") == "SOLID" and 모양(s) == 모양(src)

            cid = next((k for k, s in styles.char_properties.items() if 같다(s)), None)
            if cid is None:
                raise ValueError(f"charPr {base}에 hh:underline 자식이 없다 — 밑줄 모양을 복제할 수 없다")
            self._ul[base] = cid
            return cid
        cid = styles.ensure_run(base_char_pr_id_ref=base, underline=True, underline_shape="SOLID")
        self._ul[base] = cid
        return cid

    def code_char_pr(self, role: str, color: str | None = None) -> str:
        """코드 블록 글자 모양 — 역할 charPr 복제에서 글꼴만 킷 고정폭 글꼴(kit.code_font), 장평 100·자간 0(Task 30).
        양식 fontface에 그 글꼴이 없으면 언어마다 덧붙인다. 같은 모양이 있으면 재사용. color면 글자색도(줄 번호·주석 회색)."""
        key = ("코드", role, color)
        if key in self._ul:
            return self._ul[key]
        # 옛 code_font_ids와 같은 멈춤 — HANGUL fontface 블록 자체가 없는 양식(빈 블록이면 옛 판처럼 글꼴을 더해 간다).
        # 공개 읽기(styles.fonts)는 '블록 없음'과 '빈 블록'을 둘 다 {}로 내어 가르지 못해 헤더를 읽는다(CORE-ASK).
        if not self.doc.styles.fonts("HANGUL") and not any(
                ff.get("lang") == "HANGUL" for ff in self.doc.oxml.headers[0].element.iter(q("hh", "fontface"))):
            raise ValueError("양식이 바뀌었다: hh:fontface lang=HANGUL 없음")
        cid = self.doc.styles.ensure_run(base_char_pr_id_ref=self.style[role][2], font=self.kit.code_font,
                                         ratio=100, letter_spacing=0, color=color)
        self._ul[key] = cid
        return cid

    def table_width(self) -> int:
        """박스 밖 격자표·답항표 폭 — kit.box_fit = column이면 단 폭(박스와 같은 오른끝), 아니면 양식 견본 폭."""
        return self.kit.columns["width"] if self.kit.box_fit == "column" else self.kit.columns["body_table_width"]

    def code_segs(self, line: str, role: str, numbered: bool) -> list[tuple[str, str]]:
        """코드 한 줄 → 조각. plain = 한 조각. gutter = 줄 번호(회색) + 세로줄, 주석(회색) — 번호 있는 블록에서만(G5-2)."""
        line = line.replace("\t", "    ")
        cp = self.code_char_pr(role)
        if self.kit.code_style != "gutter" or not numbered:
            return [(line, cp)]
        grey = self.code_char_pr(role, self.kit.typeset.get("code_gray", "#666666"))  # 킷이 검정으로 둘 수 있다(인쇄에서 흐림)
        m = _코드_번호.match(line)
        if m:
            head, body = [(m.group(1) + " ", grey), ("│ ", grey)], m.group(2)
        elif line.startswith("    "):
            head, body = [("   ", cp), ("│ ", grey)], line[4:]
        else:
            return [(line, cp)]
        i = body.find("#")
        if i >= 0:
            return head + ([(body[:i], cp)] if body[:i] else []) + [(body[i:], grey)]
        return head + [(body, cp)]

    def code_overflow(self, lines: list[str], avail: int, role: str, where: str) -> None:
        """코드 줄이 한 줄 칸 수를 넘으면 notes(G5-3) — 고정폭이라 반각 한 칸 = 글자 크기의 절반, 전각 두 칸.
        한컴은 넘친 줄을 접어 들여쓰기·줄 번호가 흐트러진다. gutter면 번호 자리 '│'만큼 한 칸 더 센다."""
        cols = avail // (self.글자_크기(self.code_char_pr(role)) // 2)
        numbered = any(_코드_번호.match(x) for x in lines)
        for k, ln in enumerate(lines, 1):
            ln = ln.replace("\t", "    ").rstrip()
            w = sum(1 if ord(ch) < 0x1100 else 2 for ch in ln)
            if self.kit.code_style == "gutter" and numbered and (_코드_번호.match(ln) or ln.startswith("    ")):
                w += 1
            if w > cols:
                self.notes.append(f"{where} 코드 {k}째 줄 {w}칸 > 한 줄 {cols}칸 — 한컴이 줄을 접는다(주석을 윗줄로·줄 이음)")

    def code_para_pr(self, role: str) -> str:
        """코드 블록 문단 모양 — 역할 paraPr에서 왼쪽 정렬·들여쓰기 0(칸 안이면 여백도 그 역할 그대로)."""
        key = ("코드문단", role)
        if key not in self._pp:
            self._pp[key] = derive_para_pr(self.header, self.style[role][1], align="LEFT", margins={"intent": 0})
        return self._pp[key]

    def item_pr(self) -> str:
        """〈보기〉 항목 paraPr — 양식 스타일 복제에서 내어쓰기만 보기_내어쓰기로(case, default 2배). 왼여백은 스타일 그대로(0)."""
        if "보기항목" not in self._pp:
            self._pp["보기항목"] = derive_para_pr(self.header, self.style["box_guide"][1], margins={"intent": self.bogi_hanging})
        return self._pp["보기항목"]

    def hang(self, line: str, role: str) -> int | None:
        """박스 글 줄의 머리 기호(_줄_머리) 폭(HWPUNIT) — 킷 typeset.box_hanging이 아니거나 기호가 없으면 None.
        폭은 본문 글자 폭 추정(metrics)을 그 역할 글자 크기로 늘이고 줄인 값이다."""
        if not self.kit.typeset.get("box_hanging"):
            return None
        m = _줄_머리.match(line.replace("__", ""))
        if m is None:
            return None
        return round(_글폭(m.group(0), self.kit.metrics) * self.글자_크기(self.style[role][2]) / self.kit.metrics.char_height)

    def hang_pr(self, role: str, w: int) -> str:
        """역할 스타일 paraPr에서 내어쓰기만 −w로(case, default 2배) — 둘째 줄이 머리 기호 뒤 글자 자리에서 시작한다."""
        key = ("내어쓰기", role, w)
        if key not in self._pp:
            self._pp[key] = derive_para_pr(self.header, self.style[role][1], margins={"intent": -w})
        return self._pp[key]

    def cell_pr_aligned(self, role: str, align: str) -> str:
        """칸 문단 paraPr(cell_pr)에서 정렬만 바꾼 것 — 대각선 머리 칸의 오른쪽 위·왼쪽 아래 글."""
        key = ("칸", role, align)
        if key not in self._pp:
            self._pp[key] = self.header.ensure_paragraph_format(
                base_para_pr_id=self.style[role][1], alignment=align, margins={"left": 0, "right": 0, "intent": 0})
        return self._pp[key]

    def bf_backslash(self, base: str) -> str:
        """base borderFill에 왼쪽 위 → 오른쪽 아래 대각선(hh:backSlash CENTER + hh:diagonal 실선)을 더한 사본 — 공개 API에
        대각선이 없어 XML로 복제한다(같은 base는 한 번만). 선 굵기·색은 base의 위 테두리를 따른다."""
        key = ("backslash", base)
        if key in self._bf:
            return self._bf[key]
        hh = "{http://www.hancom.co.kr/hwpml/2011/head}"
        fills = self.header._border_fills_element(create=False)
        src = next(b for b in fills.findall(f"{hh}borderFill") if b.get("id") == str(base))
        new = copy.deepcopy(src)
        new_id = self.header._allocate_border_fill_id(fills)
        new.set("id", str(new_id))
        bs = new.find(f"{hh}backSlash")
        bs.set("type", "CENTER")
        top = new.find(f"{hh}topBorder")
        for old in new.findall(f"{hh}diagonal"):
            new.remove(old)
        diag = ET.Element(f"{hh}diagonal", {"type": "SOLID", "width": top.get("width", "0.12 mm"), "color": top.get("color", "#000000")})
        new.find(f"{hh}bottomBorder").addnext(diag)
        fills.append(new)
        if fills.get("itemCnt") is not None:
            fills.set("itemCnt", str(len(fills.findall(f"{hh}borderFill"))))
        self.header.mark_dirty()
        self._bf[key] = str(new_id)
        return self._bf[key]

    def cell_pr(self, role: str) -> str:
        """표 칸 문단 paraPr — 역할 스타일 paraPr를 가운데 정렬로, 왼·오른 여백과 들여쓰기는 0(두 분기 모두).

        역할 여백을 물려받으면 안 된다: 5행답항(왼 1000·내어쓰기 −1600)을 그대로 쓰면 1600 폭 원문자 칸에
        ①이 넘치고 넓은 칸의 가운데도 ≈5pt 오른쪽으로 밀린다. 문단 보호는 칸 안에서 뜻이 없어 건드리지 않는다.
        """
        key = ("칸", role)
        if key not in self._pp:
            self._pp[key] = self.header.ensure_paragraph_format(
                base_para_pr_id=self.style[role][1], alignment="CENTER",
                margins={"left": 0, "right": 0, "intent": 0})
        return self._pp[key]

    def plain_bf(self) -> str:
        """양식의 사방 SOLID 0.12 mm 검정·채움 없음 borderFill(격자표의 바탕)."""
        for b in self.doc.styles.border_fills.values():  # 정의 차례(id 두 꼴로 같은 값이 두 번 나올 수 있다 — 처음 것이 이긴다)
            if all((x.type, x.width_mm, x.color) == ("SOLID", 0.12, "#000000") for x in (b.left, b.right, b.top, b.bottom)) \
                    and b.fill_kinds == ():
                return b.id
        raise ValueError("양식이 바뀌었다: 사방 0.12 mm 실선 borderFill이 없다")

    def bf_variant(self, base: str, **sides: tuple[str, str]) -> str:
        """base borderFill에서 지정 변(top/bottom/left/right)만 (type, width)로 바꾼 것 — 같은 것이 있으면 재사용
        (doc.styles.ensure_border_fill(base_border_fill_id_ref=)). width는 "0.4 mm" 꼴."""
        key = (base, tuple(sorted(sides.items())))
        if key not in self._bf:  # NONE 면은 None(선 없음 — 한/글처럼 0.1 mm, A2)
            self._bf[key] = self.doc.styles.ensure_border_fill(
                base_border_fill_id_ref=base,
                sides={side: None if typ == "NONE" else {"type": typ, "width_mm": float(width.split()[0])}
                       for side, (typ, width) in sides.items()})
        return self._bf[key]

    def _수식(self, p, script: str, cp: str):
        """문단 끝에 한/글 수식 run을 붙인다(공개 API add_equation) — 그 자리 글자 크기, 글꼴은 킷 typeset.equation_font
        (없으면 수식_글꼴). 수식 개체를 돌려준다."""
        return p.add_equation(script, font_size=self.글자_크기(cp) / 100, char_pr_id_ref=cp,
                              font=self.kit.typeset.get("equation_font", 수식_글꼴))

    def 글자_크기(self, cp: str) -> int:
        """charPr의 글자 크기(height, HWPUNIT) — 수식 기준 크기(baseUnit)로 쓴다(한/글도 넣는 자리의 글자 크기로 만든다)."""
        style = self.doc.styles.char_property(cp)
        height = "" if style is None else style.attributes.get("height") or ""
        if not height.isdigit():
            raise ValueError(f"양식이 바뀌었다: charPr {cp}의 글자 크기(height)가 없다")
        return int(height)

    def grid(self, lines, width: int, where: str) -> ET._Element:
        """md 표 → 격자표(제출본 8번): 사방 0.12 mm, 머리행 아래·첫 본문행 위 겹선 0.4 mm, 칸은 가운데·바탕글."""
        header, body = parse_md_table(lines, where)
        rows = ([header] if header else []) + body
        pad = self.kit.grid["in_margin"]["left"] + self.kit.grid["in_margin"]["right"]
        # 칸 안 `<br>` = 원고가 정한 줄바꿈 — 열 폭은 가장 넓은 토막으로 잰다
        longest = [[max(_br(t), key=lambda s: _글폭(s.replace("__", ""), self.kit.metrics)) for t in r] for r in rows]
        widths = column_widths(longest, width, self.kit.grid["min_col"], pad, m=self.kit.metrics)
        base = self.plain_bf()
        pitch = self._line_pitch("normal")
        cells, heights = [], []
        for r, row in enumerate(rows):
            if header and r == 0:
                bf = self.bf_variant(base, bottom=("DOUBLE_SLIM", "0.4 mm"))
            elif header and r == 1:
                bf = self.bf_variant(base, top=("DOUBLE_SLIM", "0.4 mm"))
            else:
                bf = base
            wrapped = ["\n".join(wrap_words(s, w - pad, self.kit.metrics) for s in _br(text)) for text, w in zip(row, widths)]
            cells.append([(self._plan_cell(self._segs(text, "normal"), "normal"), bf) for text in wrapped])
            if header and r == 0 and (dg := _대각_머리.match(row[0])):
                # '행 이름＼열 이름' 머리 칸 → 대각선 칸: 열 이름은 오른쪽 위, 행 이름은 왼쪽 아래(학교 검토 의견 '대각선 사용')
                rows_name, cols_name = dg.group(1).strip(), dg.group(2).strip()
                아래 = _칸(tuple(self._segs(rows_name, "normal")), "normal", self.cell_pr_aligned("normal", "LEFT"))
                위 = _칸(tuple(self._segs(cols_name, "normal")), "normal", self.cell_pr_aligned("normal", "RIGHT"), then=아래)
                cells[-1][0] = (위, self.bf_backslash(bf))
                wrapped[0] = cols_name + "\n" + rows_name
            h = max(_칸_글_높이(text, w - pad, pitch, self.kit.metrics) for text, w in zip(wrapped, widths))
            heights.append(h + self.kit.metrics.char_height + self.kit.grid["in_margin"]["top"] + self.kit.grid["in_margin"]["bottom"])
        return _표(cells, widths, heights, base, dict(self.kit.grid["in_margin"]), dict(self.kit.grid["out_margin"]))

    def answer_table(self, qn: Question, block: Block) -> ET._Element:
        """:::답항표 → 무테 표: 머리행(기호 밑줄) + ①~⑤, 첫 열 원문자 폭 self.kit.metrics.mark_col, 나머지 균등, 모든 칸 가운데."""
        head = block.attrs.get("머리")
        if not head:
            raise ValueError(f"L{block.line_no} {qn.number}번 답항표에 머리 속성이 없다")
        rows = [[c.mark, *md_cells(c.text)] for c in qn.choices]
        if any(len(r) != len(head) + 1 for r in rows):
            raise ValueError(f"L{block.line_no} {qn.number}번 답항표 열 수 {[len(r) - 1 for r in rows]} ≠ 머리 {len(head)}")
        left = self._margins("choice5")["left"]
        room = self.table_width() - left - self.kit.metrics.mark_col  # 답지 자리(왼여백)에서 시작해 박스 오른끝까지
        texts = [list(head)] + [r[1:] for r in rows]
        need = [max(_글폭(t[c].replace("__", ""), self.kit.metrics) for t in texts) + 282 for c in range(len(head))]  # 칸 좌우 여백 141×2
        gap = self.kit.typeset.get("answer_table_gap")  # 킷 값이 있으면 왼쪽으로 모은 같은 폭 칸(가장 긴 칸 + gap)
        if gap is not None and (max(need) + gap) * len(head) <= room:  # 학교 검토 의견 '번호와 너무 멀다'
            widths = [self.kit.metrics.mark_col] + [max(need) + gap] * len(head)
        elif max(need) <= room // len(head):  # 균등 칸에 다 들어가면 균등(G2 판정 모양) — 아니면 글 길이에 맞춘다(Task 19)
            widths = [self.kit.metrics.mark_col] + [room // len(head)] * len(head)
            widths[-1] += room - sum(widths[1:])
        else:
            widths = [self.kit.metrics.mark_col] + column_widths(texts, room, min(self.kit.grid["min_col"], room // len(head)), 282, m=self.kit.metrics)
        none = self.bf_variant(self.plain_bf(), **{s: ("NONE", "0.1 mm") for s in ("left", "right", "top", "bottom")})
        pitch = self._line_pitch("choice5")
        v = (pitch - self.kit.metrics.char_height) // 2  # 행 높이 = 5행 답지 줄 피치 — 위아래 여백으로 채운다
        in_m = {"left": 141, "right": 141, "top": v, "bottom": v}
        ul = self.underline(self.style["choice5"][2])
        cells = [[(self._plan_cell([("", None)], "choice5"), none)]
                 + [(self._plan_cell([(x, ul) for x in equation.pieces(*equation.mask(h))] or [("", ul)], "choice5"), none)
                    for h in head]]
        for c, row in zip(qn.choices, rows):
            mark = c.mark if (c.correct and self.answer_key) else None
            cells.append([(self._plan_cell([(row[0], None)], "choice5", mark=mark), none)]
                         + [(self._plan_cell(self._segs(wrap_words(t, w - 282, self.kit.metrics), "choice5"), "choice5"), none)
                            for t, w in zip(row[1:], widths[1:])])
        heights = [self.kit.metrics.char_height + 2 * v]  # 머리행
        for row in rows:  # 칸 글이 접히면(wrap_words 줄 수) 그만큼 행이 높아진다 — grid()와 같다
            h = max(_칸_글_높이(wrap_words(t, w - 282, self.kit.metrics), w - 282, pitch, self.kit.metrics)
                    for t, w in zip(row[1:], widths[1:]))
            heights.append(h + self.kit.metrics.char_height + 2 * v)
        return _표(cells, widths, heights, none, in_m, dict.fromkeys(self.kit.grid["out_margin"], 0))

    def answer_lines(self, qn: Question, block: Block) -> list[_Para]:
        """:::답항표 → 표 없이 탭으로 열을 맞춘 답지 줄(킷 typeset.answer_table_style "tabs"): 머리 줄(기호 밑줄) + ①~⑤ 줄.
        5행 답지 문단 모양에 문단 자체 가운데 탭 — 열 가운데 = 왼여백 + 원문자 칸(mark_col) + (열 차례 + ½) × 열 폭, 머리 기호와
        칸 글이 열 가운데에 선다(owner 12-02 '가운데에 오도록'). 킷 answer_table_gap이 들어가면 첫 열 폭은 가장 긴 칸 + gap
        (번호 가까이), 열 가운데 사이는 2행 답지 칸 간격. 아니면 모두 균등. 칸 글이 열 폭을 넘으면 표로 짓는다(줄이 접힌다)."""
        head = block.attrs.get("머리")
        if not head:
            raise ValueError(f"L{block.line_no} {qn.number}번 답항표에 머리 속성이 없다")
        rows = [md_cells(c.text) for c in qn.choices]
        if any(len(r) != len(head) for r in rows):
            raise ValueError(f"L{block.line_no} {qn.number}번 답항표 열 수 {[len(r) for r in rows]} ≠ 머리 {len(head)}")
        m = self.kit.metrics
        left = self._margins("choice5")["left"]
        room = self.table_width() - left - m.mark_col
        texts = [list(head)] + rows
        wid = [[_글폭(t.replace("__", ""), m) for t in row] for row in texts]
        need = max(max(r) for r in wid)
        gap = self.kit.typeset.get("answer_table_gap")
        col = need + gap if gap is not None and (need + gap) * len(head) <= room else room // len(head)
        if need > col:
            self.notes.append(f"{qn.number}번 답항표 칸 글이 열 폭을 넘어 표로 지었다")
            return [_Para("choice5", [("", None)], obj=self.answer_table(qn, block))]
        if col != room // len(head) and len(head) > 1:
            # 첫 열은 번호 가까이(학교 검토 의견 '번호와 너무 멀다'), 나머지 열은 남은 폭에 고르게(owner 12-02 '나머지가 너무
            # 붙은 채로 왼쪽에 붙어 있다')
            # 열 가운데 사이 = 2행 답지 칸 간격(다른 문항 답지 ①→② 거리, owner 12-02 '다른 문항들 정도만큼만 벌려') — 첫 열
            # 가운데는 번호 가까이. 마지막 열이 오른끝(반 열 안쪽)을 넘으면 그 안에서 고르게
            two = self.slots("choice2", 2)
            step = two[1] - two[0]
            first, last = col // 2, room - col // 2
            if first + step * (len(head) - 1) > last:
                step = (last - first) // (len(head) - 1)
            centers = [first + step * i for i in range(len(head))]
        else:
            centers = [i * col + col // 2 for i in range(len(head))]
        stops = tuple(left + m.mark_col + c for c in centers)

        def 탭폭(x0: int, w: list[int]) -> list[int]:  # 한 줄의 hp:tab 폭 추정(한글이 다시 잰다) — x0 = 첫 탭 앞 글 끝
            out, x = [], x0
            for c, ww in zip(stops, w):
                out.append(max(1, c - ww // 2 - x))
                x = c + ww // 2
            return out
        ul = self.underline(self.style["choice5"][2])
        segs: list[tuple[str | equation.Math, str | None]] = []
        for h in head:
            segs.append(("\t", None))
            segs += [(x, ul) for x in equation.pieces(*equation.mask(h))] or [("", ul)]
        mark_w = _글폭(qn.choices[0].mark, m)
        # 왼쪽 정렬 — 양식 5행답지 문단은 양쪽 정렬이라 한컴이 탭 앞 긴 칸 글을 늘려 다음 칸을 민다(12-02 렌더 88 → 113pt)
        out = [_Para("choice5", segs, tabs=탭폭(left, wid[0]), tab_stops=stops, tab_kind="CENTER", align="LEFT")]
        for c, row, w in zip(qn.choices, rows, wid[1:]):
            s: list[tuple[str | equation.Math, str | None]] = [(c.mark, None)]
            for t in row:
                s.append(("\t", None))
                s += self._segs(t, "choice5")
            mark = c.mark if (c.correct and self.answer_key) else None
            out.append(_Para("choice5", s, mark=mark, tabs=탭폭(left + mark_w, w), tab_stops=stops, tab_kind="CENTER",
                             align="LEFT"))
        return out

    def picture(self, block: Block, avail: int) -> "_그림":
        """`![](경로){width=Ncm}` → 회색조 사본을 문서에 넣고 글자처럼 취급하는 그림(높이는 원본 비율)."""
        at = _picture_attrs(block)
        src, cm = at["src"], at["width_cm"]
        avail -= round(at["indent_cm"] * CM)  # 단 왼쪽에서 띄운 만큼 좁다
        if cm is None:
            raise ValueError(f"L{block.line_no} 그림 폭이 없다 — `![]({src}){{width=Ncm}}`")
        if self.image_root is None:
            raise ValueError(f"L{block.line_no} 그림 {src}: 그림 경로의 기준(image_root)이 없다")
        path = Path(self.image_root) / src
        if not path.is_file():
            raise ValueError(f"L{block.line_no} 없는 그림: {path}")
        w = round(cm * CM)
        with Image.open(path) as src_im:
            im = ImageOps.exif_transpose(src_im)  # 사진의 EXIF 회전을 픽셀에 반영(비율·방향이 보이는 대로)
            natural = natural_width_cm(im.width)
            if w > avail:  # 엔진은 그림을 줄여 넣지 않는다(Task 30) — 그림을 단 폭에 맞게 다시 만든다
                raise ValueError(f"L{block.line_no} 그림 {src} 폭 {cm}cm가 {'박스 안' if avail < self.kit.columns['width'] else '단'} 폭"
                                 f"({avail / CM:.1f}cm)보다 넓다(원래 크기 {natural:.1f}cm @ {그림_DPI}dpi) — 그림을 이 폭 안으로 다시 만든다")
            if cm < natural * 0.98:
                self.notes.append(f"그림 {src}: 원고 폭 {cm}cm < 원래 크기 {natural:.1f}cm({그림_DPI}dpi) — 줄여 넣으면 "
                                  f"그림 속 글자가 작아진다(규격 검사 W022)")
            h = round(w * im.height / im.width)
            if im.mode in ("RGBA", "LA", "P"):  # 투명한 곳은 흰 바탕으로(그대로 L로 바꾸면 검게 된다)
                bg = Image.new("RGBA", im.size, "white")
                im = Image.alpha_composite(bg, im.convert("RGBA"))
            buf = io.BytesIO()
            # 킷 typeset.grayscale_pictures(예: 원안지 칼라 인쇄 금지) — 회색조 사본을 넣는다
            im.convert("L" if self.kit.typeset["grayscale_pictures"] else "RGB").save(buf, "PNG")
        bid = str(self.doc.media.add_image(buf.getvalue(), "png"))
        return _그림(bid, w, h)

    def _plan_cell(self, segs, role: str, *, pid: str | None = None, mark: str | None = None) -> "_칸":
        """칸 문단 계획 — 문단 모양은 계획 때 정한다(정의가 만들어지는 차례를 옛 길과 같게)."""
        return _칸(tuple(segs), role, pid or self.cell_pr(role), mark)

    def _put_table(self, host, plan: "_표"):
        """표를 host 문단의 첫 자리에 공개 API로 짓는다 — add_table(안여백·칸 여백, A3) → move_to(offset=0) → 칸 폭·행 높이·
        바깥 여백·머리행 반복·가로 기준(문단) → 칸마다 테두리·세로 가운데·칸 문단(_fill_cell)."""
        m = plan.in_margin
        t = host.add_table(len(plan.cells), len(plan.widths), width=sum(plan.widths), border_fill_id_ref=plan.bf,
                           char_pr_id_ref=host.runs[0].char_pr_id_ref,
                           in_margins=CellMargins(left=m["left"], right=m["right"], top=m["top"], bottom=m["bottom"]))
        t.move_to(host, offset=0)  # 견본처럼 <hp:run><hp:tbl/><hp:t/></hp:run> — 첫 run 맨 앞
        t.set_column_widths(plan.widths)
        t.set_row_heights(plan.heights)
        t.set_out_margins(**plan.out_margin)
        t.repeat_header = True
        t.set_position(horizontal_relative_to="PARA")
        for r, row in enumerate(plan.cells):
            for c, (k, bf) in enumerate(row):
                cell = t.cell(r, c)
                cell.border_fill_id_ref = bf
                cell.vertical_alignment = "CENTER"
                self._fill_cell(cell.paragraphs[0], k)
                while k.then is not None:
                    k = k.then
                    self._fill_cell(cell.add_paragraph(""), k)
        return t

    def _fill_cell(self, cp, k: "_칸") -> None:
        """칸 문단 cp를 계획 k대로 — 문단 모양·스타일, 조각마다 run(수식은 문단 끝에 수식 run), 형광펜(add_highlight)."""
        sid, _, role_cp = self.style[k.role]
        cp.para_pr_id_ref = k.pid or self.cell_pr(k.role)
        cp.style_id_ref = sid
        first = cp.runs[0]
        for text, c in k.segs:
            if isinstance(text, equation.Math):
                self._수식(cp, text.script, c or role_cp)
            else:
                cp.add_run(text, char_pr_id_ref=c or role_cp)
        first.remove()
        if k.mark:
            _mark_first(cp, k.mark, list(k.segs))

    def _put_picture(self, host, pic: "_그림"):
        """그림을 host 문단의 첫 자리에 — 임시 문단에 공개 API(add_picture)로 그리고 move_to로 옮긴 뒤 임시 문단을 지운다
        (_put_frame과 같은 길)."""
        sec = self.doc.sections[0]
        tmp = sec.add_paragraph("", para_pr_id_ref="0", char_pr_id_ref="0", inherit_style=False)
        obj = tmp.add_picture(pic.bid, width=pic.width, height=pic.height, treat_as_char=True)
        obj.move_to(host, offset=0, keep_order=True)
        sec.remove_paragraph(tmp)
        return obj

    # ---- 문단 계획 -----------------------------------------------------------

    def _segs(self, text: str, role: str) -> list[tuple[str | equation.Math, str | None]]:
        """`__x__` → 밑줄 run, `$…$` → 수식(equation.Math — 밑줄 안이면 그 charPr run에). 나머지는 역할 스타일 charPr(None).
        밑줄은 수식 밖의 `__`로만 찾는다(가린 글)."""
        masked, maths = equation.mask(text)
        out: list[tuple[str | equation.Math, str | None]] = []

        def 붙이기(s: str, c: str | None) -> None:
            out.extend((x, c) for x in equation.pieces(s, maths))

        pos = 0
        for m in _밑줄.finditer(masked):
            if m.start() > pos:
                붙이기(masked[pos:m.start()], None)
            붙이기(m.group(1), self.underline(self.style[role][2]))
            pos = m.end()
        if pos < len(masked):
            붙이기(masked[pos:], None)
        return out

    def _case(self, role: str, child: str):
        """역할 스타일 paraPr의 hp:switch/hp:case 분기 값(margin·line_spacing) — 없으면 '양식이 바뀌었다'."""
        shape = self.doc.styles.paragraph_property(self.style[role][1])
        case = None if shape is None or shape.version_switch is None else shape.version_switch.case
        value = None if case is None else getattr(case, {"margin": "margin", "lineSpacing": "line_spacing"}[child])
        if value is None:
            raise ValueError(f"양식이 바뀌었다: {self.kit.styles[role]} paraPr에 hp:switch/hp:case/hh:{child}가 없다")
        return value

    def _margins(self, role: str) -> dict[str, int]:
        m = self._case(role, "margin")
        return {k: int(getattr(m, k)) for k in ("intent", "left", "right", "prev", "next") if getattr(m, k) is not None}

    def _widths(self, role: str, cell_width: int) -> tuple[int, int]:
        """셀 안 문단의 첫 줄·다음 줄 가용 폭 — 셀 폭 − 표 안여백(셀 hasMargin=0) − 문단 여백·들여쓰기."""
        m = self._margins(role)
        w = cell_width - m["left"] - m["right"]
        intent = m["intent"]
        return (w - intent, w) if intent >= 0 else (w, w + intent)  # 음수 = 내어쓰기: 둘째 줄부터 들어간다

    def slot_end(self, role: str) -> int:
        """답지 줄의 오른끝(단 왼끝 기준) = 단 폭 − 역할 오른여백."""
        return self.kit.columns["width"] - self._margins(role)["right"]

    def slots(self, role: str, need: int = 0) -> list[int]:
        """답지 칸 시작(단 왼끝 기준) = 왼여백 + 스타일 탭 자리(case 분기). need개보다 적으면 '양식이 바뀌었다'.

        탭 자리는 단 왼끝 기준이다 — 제출본 렌더에서 2행 ② 107.4~107.6pt·③ 203.4pt(탭 10772·20408).
        1행은 스타일 탭(50/50/60/60pt)을 쓰지 않고 가용 폭(왼여백 ~ slot_end)을 5등분한다(G2 판정) — para_pr가 이 자리로
        문단 자체 탭을 단다.
        """
        if role == "choice1":
            left = self._margins(role)["left"]
            w = (self.slot_end(role) - left) // 5
            return [left + i * w for i in range(5)]
        shape = self.doc.styles.paragraph_property(self.style[role][1])
        tab = None if shape.tab_pr_id_ref is None else self.doc.styles.tab_property(shape.tab_pr_id_ref)
        switch = None if tab is None else tab.version_switch  # 탭 자리는 case 분기(HWPUNIT)
        pos = [] if switch is None or switch.case is None else sorted(t.pos for t in switch.case.tab_stops)
        left = self._margins(role)["left"]
        out = [left] + [x for x in pos if x > left]
        if len(out) < need:
            raise ValueError(f"양식이 바뀌었다: {self.kit.styles[role]} 탭 자리 {pos} — 한 줄 답지 {need}개의 칸이 없다")
        return out

    def _line_pitch(self, role: str) -> int:
        ls = self._case(role, "lineSpacing")
        pct = ls.value if ls.spacing_type == "PERCENT" else None
        if pct not in self.kit.metrics.line_pitch:
            raise ValueError(f"양식이 바뀌었다: {self.kit.styles[role]} 줄간격 {ls.spacing_type} {ls.value}")
        return self.kit.metrics.line_pitch[pct]

    def _box(self, block: Block) -> _Para:
        """`:::보기`/`:::자료` → 견본 표 사본의 계획(_박스계획). 내용 셀을 비우고 줄마다 한 문단, 내용 행 높이를 줄 수에 맞춘다
        (짓기는 materialize — _put_box). 자료 안의 md 표·그림 줄은 가운데 정렬 문단 하나에 글자처럼 앉는다(표 폭 = 내용 셀
        가용 폭)."""
        kind_ = box_kind(self.kit, block)
        attr, (cc, cr), rails, role = _박스(self.kit, kind_)
        src = self.samples.source(attr)
        widen = self.kit.columns["width"] - src.width if self.kit.box_fit == "column" else None  # 단 폭 박스(G5-1)
        widths = _박스_넓힌_폭(src, rails, widen) if widen is not None else {}
        content = next(x.cell for x in src.iter_grid() if x.is_anchor and (x.column, x.row) == (cc, cr))
        in_m = src.in_margins
        content_w = widths.get((cr, cc), content.width)
        inner = content_w - int(in_m.left or 0) - int(in_m.right or 0)
        first, rest = self._widths(role, inner)
        # 표·그림 줄은 여백·들여쓰기 0인 가운데 정렬 문단(cell_pr)에 앉는다 — 글 문단의 첫 줄 폭이 아니라 칸 안 폭 전부를 쓴다
        # (박스 글 스타일에 왼여백·들여쓰기가 있는 서식에서 그림이 실제보다 좁은 자리로 재여 멈추던 것)
        pitch = self._line_pitch(role)
        _, pid, _ = self.style[role]
        h = 0  # 글 줄 높이 합 — 개체 줄(개체 높이 + 바깥 여백 + (피치 − 글자 높이))은 짓고 나서 더한다
        items = []
        for kind, part in _box_parts(block):
            if kind != "글" and block.kind in _항목_박스:
                raise ValueError(f"L{block.line_no} 〈{block.kind}〉 안의 {kind}는 조판하지 않는다 — 자료 박스로 옮긴다")
            if kind == "코드":  # 고정폭 글꼴·왼쪽 정렬, 줄마다 한 문단(공백 그대로) — 높이는 한 줄씩(렌더 뒤 resize_boxes가 맞춘다)
                numbered = any(_코드_번호.match(x) for x in part)
                self.code_overflow(part, first, role, f"L{block.line_no} :::{block.kind} 안")
                for code_line in part:
                    h += pitch
                    items.append(("글", self._plan_cell(self.code_segs(code_line, role, numbered), role,
                                                        pid=self.code_para_pr(role))))
                continue
            if kind == "글":
                if block.kind in _항목_박스 and "box_prose" in self.style and not _항목_머리.match(part.strip()):
                    # 〈보기〉 안 제시문(항목 기호 없는 글) — 양식의 제시문 스타일(킷 box_prose) 그대로(11-23 owner)
                    pf, pr = self._widths("box_prose", inner)
                    plain = part.replace("__", "")
                    h += (estimate_lines(plain, pf, pr, self.kit.metrics) * pitch
                          + estimate_extra(plain, pf, pr, self.kit.metrics))
                    items.append(("글", self._plan_cell(self._segs(part, "box_prose"), "box_prose",
                                                        pid=self.style["box_prose"][1])))
                    continue
                # 〈보기〉 항목은 앞 공백 없이 ㄱ을 x = 0에, 내어쓰기는 self.bogi_hanging(습관값 또는 양식 스타일, Task 29)
                w = None if block.kind == "보기" else self.hang(part, role)
                if w is not None:  # 자료·〈조건〉의 (가)·※·∘ 줄 — 둘째 줄을 기호 뒤 글자 자리에(킷 typeset.box_hanging)
                    mg = self._margins(role)
                    line_w = inner - mg["left"] - mg["right"]
                    first_, more, line_pid = line_w, line_w - w, self.hang_pr(role, w)
                elif block.kind in _항목_박스:
                    first_, more, line_pid = first, first + self.bogi_hanging, self.item_pr()
                else:
                    first_, more, line_pid = first, rest, pid
                plain = part.replace("__", "")
                h += (estimate_lines(plain, first_, more, self.kit.metrics) * pitch
                      + estimate_extra(plain, first_, more, self.kit.metrics))
                items.append(("글", self._plan_cell(self._segs(part, role), role, pid=line_pid)))
                continue
            obj = self.grid(part, inner, f"L{block.line_no} :::자료 안의") if kind == "표" else self.picture(part, inner)
            items.append(("개체", self._plan_cell([("", None)], role, pid=self.cell_pr(role)), obj))
        if not items:
            raise ValueError(f"L{block.line_no} :::{block.kind} 내용이 비었다")
        spec = self.kit.boxes[kind_]
        title = (self.kit.boxes[spec["from"]]["title"], spec["title"]) if spec.get("from") else None
        return _Para(self.role("box_anchor"), [("", None)], obj=_박스계획(src, (cc, cr), tuple(rails), role, items, h, pitch, widen, widths,
                                                      bool(spec.get("inline")), title))

    def _put_box(self, host, plan: "_박스계획"):
        """박스를 host 문단의 첫 자리에 — 견본 표를 copy_to(offset=0)로 복사(새 id, 줄 캐시 없음 — B14)하고, 넓히기·글자처럼
        취급을 맞춘 뒤 내용 칸의 문단을 계획대로 새로 짓고 옛 문단을 지운다. 내용 행 높이는 줄 높이 합(_set_box_row)."""
        t = plan.src.copy_to(host, offset=0)
        cc, cr = plan.content
        if plan.title is not None:  # 〈보기〉 견본을 빌린 〈조건〉 등 — 제목 칸 글만 바꾼다(칸 모양·테두리는 견본 그대로)
            old_t, new_t = plan.title
            n = sum(run.replace_text(old_t, new_t) for x in t.iter_grid() if x.is_anchor
                    for p in x.cell.paragraphs for run in p.runs)
            if not n:
                raise ValueError(f"양식이 바뀌었다: 빌린 견본에 제목 {old_t!r}이 없다")
        if plan.widen is not None:  # 단 폭 박스 — 표 폭 +widen, 칸 폭은 _박스_넓힌_폭대로
            cols = t.column_widths
            t.set_column_width(0, cols[0] + plan.widen)  # 표 폭을 넓히고(그 열을 지나는 칸도 함께 바뀐다) 칸 폭을 칸마다 맞춘다
            for x in t.iter_grid():
                if x.is_anchor and (x.row, x.column) in plan.widths:
                    x.cell.set_size(width=plan.widths[(x.row, x.column)])
        if plan.inline:  # 떠 있는 견본(학교 B 자료 상자) → 글자처럼 취급(다른 박스와 같게)
            # 엔진은 글자처럼 놓인 개체에 위치 값을 받지 않는다 — 떠 있는 동안 0으로 돌려놓고 나서 글자처럼 바꾼다
            t.set_position(vertical_relative_to="PARA", horizontal_relative_to="PARA",
                           vertical_offset=0, horizontal_offset=0, flow_with_text=True)
            t.set_position(treat_as_char=True)
        content = next(x.cell for x in t.iter_grid() if x.is_anchor and (x.column, x.row) == (cc, cr))
        old = list(content.paragraphs)
        h = plan.h
        last = None
        for item in plan.items:
            cp = content.add_paragraph("")
            self._fill_cell(cp, item[1])
            if item[0] == "개체":
                obj = self._put_table(cp, item[2]) if isinstance(item[2], _표) else self._put_picture(cp, item[2])
                om = obj.out_margins
                h += obj.height + int(om.top or 0) + int(om.bottom or 0) + plan.pitch - self.kit.metrics.char_height
                last = obj
            else:
                last = None
        for p in old:
            p.remove()
        if last is not None:  # 박스 끝의 표·그림은 아래 바깥 여백을 없앤다 — 있으면 아래 여백이 위보다 그만큼(2.8pt) 크다
            h -= int(last.out_margins.bottom or 0)
            last.set_out_margins(bottom=0)
        h += self.kit.metrics.box_extra - plan.pitch  # 마지막 줄은 줄간격을 뺀 자리 + 셀 여백(실측 (n − 1) × 피치 + box_extra)
        h = max(h, content.height)  # 견본 높이 밑으로 내리지 않는다 — 제출본 세 줄 박스도 견본 높이(한글은 늘리기만 한다, Task 29)
        _set_box_row(t, content, cc, cr, plan.rails, h)
        return t

    def _blocks(self, blocks, where: str) -> list[_Para]:
        """답지 앞 블록들 → 문단. 답항표는 답지 자리라 plan이 따로 다룬다."""
        out = []
        for b in blocks:
            if b.kind in self.kit.boxes:
                out.append(self._box(b))
                if b.attrs.get("이름"):  # 박스 이름 — 연수자료 '자료 제목은 < > 안에 써서 자료 하단(중앙)에'
                    name = self.kit.typeset.get("box_name", "〈{name}〉").format(name=b.attrs["이름"])
                    out.append(_Para("normal", self._segs(name, "normal"), align="CENTER"))
            elif b.kind == "표":
                out.append(_Para(self.role("figure"), [("", None)],
                                 obj=self.grid(b.lines, self.table_width(), f"L{b.line_no} {where}")))
            elif b.kind == "도형":  # 좌표로 그리는 그림 — 개체마다 따로(drawing)
                d = drawing.parse(b)
                if d.bad:
                    raise ValueError(f"L{b.line_no} {where} :::도형 — {d.bad[0]}")
                frame = self._frame(round(d.width_cm * CM), round(d.height_cm * CM))
                labels = self._drawing_labels(d)
                bulge = [Overlay("점", None, x, y) for a, bb, _, side in d.lengths
                         for x, y in drawing.length_arc(d.points[a], d.points[bb], side)[0][1:2]]
                room = self._overlay_room(frame, labels + bulge)
                self.notes += [f"[글자·선 겹침] {where} 도형 글자 {t} — 그린 선과 겹친다. 이름 놓을 쪽이나 좌표를 바꾼다"
                               for t in self._drawing_clash(d, labels)]
                out.append(_Para(self.role("figure"), [("", None)], obj=frame, align="CENTER", overlays=labels, room=room,
                                 drawing=d))
            elif b.kind == "그림":
                at = _picture_attrs(b)
                pic = self.picture(b, self.kit.columns["width"])
                over = figure_parts(b)[1] if b.attrs.get("src") is None else []  # 얹을 것은 `:::그림` 펜스에만
                room = self._overlay_room(pic, over)
                if over:  # [의미] — 엔진은 원고 좌표대로 얹을 뿐, 자리가 맞는지·그림 속 길이 표시는 사람이 본다
                    self.notes += [f"[글자·선 겹침] {where} 그림 위 {t} — 그림의 선·글자와 겹친다. 좌표를 옮긴다"
                                   for t in self._overlay_clash(at, over)]
                    n_dot = sum(o.kind == "점" for o in over)
                    self.notes.append(f"{where} 그림 위 얹기(글자 {len(over) - n_dot}·점 {n_dot}): 글자·점이 꼭짓점·선분 "
                                      "자리에 앉았는지, 그림 속 길이가 점선 호 + 숫자인지 렌더에서 사람이 본다")
                if at["align"] == "left":  # 단 왼쪽(+ 띄움) — 글자처럼 취급한 그림을 왼쪽 정렬 문단에, 띄움은 문단 왼여백
                    out.append(_Para(self.role("figure"), [("", None)], obj=pic, align="LEFT", left=round(at["indent_cm"] * CM),
                                     overlays=over, room=room))
                else:
                    out.append(_Para(self.role("figure"), [("", None)], obj=pic, align="CENTER", overlays=over, room=room))
            elif b.kind == "코드":  # 문항·세트의 코드 블록 — 줄마다 고정폭·왼쪽 정렬 문단(Task 30)
                numbered = any(_코드_번호.match(x) for x in b.lines)
                mg = self._margins("normal")
                self.code_overflow(b.lines, self.kit.columns["width"] - mg.get("left", 0) - mg.get("right", 0), "normal",
                                   f"L{b.line_no} {where}")
                out += [_Para("normal", self.code_segs(ln, "normal", numbered), align="LEFT") for ln in b.lines]
            elif b.kind == "주":  # 〈보기〉 뒤 참고 줄 — 바탕글 문단, 발문 글자 모양, 발문 이음 줄 자리(09-29 결정)
                cp = self.style["number"][2]
                out += [_Para("normal", [(t, c or cp) for t, c in self._segs(ln, "number")], left=발문_이음_왼여백, stem=True)
                        for ln in b.lines]
            elif b.kind != "답항표":
                raise ValueError(f"L{b.line_no} {where} 모르는 블록 {b.kind}")
        return out

    def _head(self, qn: Question) -> list[_Para]:
        """머리 문단(번호 + 발문 첫 문단) + 발문 이음 문단들. 원고에서 빈 줄로 나눈 발문 문단은 교사가 나눈 줄 그대로 문단을
        나눈다(10-01 결정) — 둘째 문단부터는 발문 이음 줄 자리(〈보기〉 참고 줄과 같은 모양). 배점은 마지막 발문 문단 끝에."""
        if qn.points is None:
            raise ValueError(f"{qn.number}번 배점이 없다")
        stems = [s for s in qn.stem if s] or [""]
        score = self.kit.typeset["score_suffix"].format(points=qn.points)
        suffix = "" if qn.points_line else score  # {배점=줄바꿈}: 배점은 발문 뒤 오른쪽 정렬 문단 하나로(아래)
        segs = self._segs(stems[0] + (suffix if len(stems) == 1 else ""), "number")
        if self.kit.number["mode"] == "literal":  # 스타일에 자동번호가 없다 — 견본 번호 글자 모양으로 `N. `을 쓴다
            segs = [(self.kit.number["format"].format(n=qn.number), self.samples.번호_charpr)] + segs
        out = [_Para("number", segs, gap=True, stem=True)]
        cp = self.style["number"][2]
        for k, text in enumerate(stems[1:], 2):
            text += suffix if k == len(stems) else ""
            out.append(_Para("normal", [(t, c or cp) for t, c in self._segs(text, "number")], left=발문_이음_왼여백, stem=True))
        if qn.points_line:  # 학교 연수자료 '배점이 줄을 넘으면 다음 줄 오른쪽' — 발문 글자 모양, 오른쪽 정렬
            out.append(_Para("normal", [(t, c or cp) for t, c in self._segs(score.strip(), "number")], align="RIGHT"))
        return out

    def _choices(self, qn: Question) -> tuple[str, list[_Para]]:
        """답지 → (배치형, 줄 문단들). 들어가는 가장 촘촘한 자동 형(2행부터 — 원고 머리 `답항: 1행부터`면 1행부터),
        `{답항=N행}`이면 그 형(넘치면 notes에 남긴다)."""
        texts = [f"{c.mark} {c.text}" for c in qn.choices]
        widths = [_글폭(t.replace("__", ""), self.kit.metrics) for t in texts]

        def 칸(kind: str) -> tuple[list[int], int]:
            role, rows = 배치형[kind]
            return self.slots(role, max(rows)), self.slot_end(role)

        def 들어감(kind: str) -> bool:
            return kind == "5행" or fits(widths, 배치형[kind][1], *칸(kind), self.kit.metrics.full)

        kind = qn.override or next(k for k in self.자동 if 들어감(k))
        if not 들어감(kind):
            self.notes.append(f"{qn.number}번 {{답항={kind}}} — 추정 폭이 칸을 넘는다(렌더에서 칸 어긋남·줄 접힘을 본다)")
        role, rows = 배치형[kind]
        starts = 칸(kind)[0] if kind != "5행" else []
        out, i = [], 0
        for n in rows:
            segs: list[tuple[str | equation.Math, str | None]] = []
            for k in range(n):
                s = self._segs(texts[i + k], role)
                if k:  # 답지 글은 원문자로 시작한다(첫 조각이 글)
                    s[0] = ("\t" + str(s[0][0]), s[0][1])
                segs += s
            tabs = [max(1, starts[k] - starts[k - 1] - widths[i + k - 1]) for k in range(1, n)]
            mark = next((c.mark for c in qn.choices[i:i + n] if c.correct and self.answer_key), None)
            out.append(_Para(role, segs, mark=mark, tabs=tabs))
            i += n
        return kind, out

    def _set_head(self, s: QuestionSet) -> list[_Para]:
        a, b = s.rng
        segs: list[tuple[str | equation.Math, str | None]] = [(self.kit.typeset["set_head"].format(a=a, b=b), self.samples.세트_charpr)]
        head, body = self.role("set_head"), self.role("passage")  # 양식에 세트 지시문·지문 스타일이 있으면 그 스타일(11-23)
        if s.passage:
            segs += self._segs(" " + s.passage[0], head)
        return [_Para(head, segs, gap=True, stem=True)] + [_Para(body, self._segs(line, body), stem=True, flow=True)
                                                           for line in s.passage[1:]]

    @staticmethod
    def _keep(paras: list[_Para]) -> None:
        """한 보호 묶음: 마지막을 뺀 전부 keepWithNext. keepLines는 para_pr가 늘 켠다."""
        for p in paras[:-1]:
            p.keep = not p.flow  # 지문 문단은 묶음에 넣지 않는다 — 세트 머리만 첫 지문 문단과 함께
        paras[-1].keep = False

    @staticmethod
    def _flow_points(paras: list[_Para], choices_at: int) -> None:
        """flow — 묶음 안에서 단이 넘어가도 되는 자리를 연다(앞 문단 keepWithNext 끔): 개체 블록(박스·표·그림) 문단 앞,
        단 첫 개체 블록 앞(발문과 첫 자료는 붙인다)과 답지 앞(답지는 앞 블록과 붙인다)은 빼고. 쪽을 넘는지는 layout이 본다
        (학교 검토 의견 '한 문항이 두 쪽에 걸치지 않도록, 같은 쪽 다른 단은 OK')."""
        objs = [j for j in range(choices_at) if paras[j].obj is not None]
        for j in objs[1:]:
            paras[j - 1].keep = False

    def plan(self, scan: Scan) -> list[_Para]:
        if scan.errors:
            raise ValueError("스캔 오류: " + "; ".join(f"L{e.line_no} {e.reason}" for e in scan.errors))
        self.자동 = 자동_배치형_1행부터 if scan.front.답항 == "1행부터" else 자동_배치형
        sets = {s.rng: s for s in scan.sets}
        done_sets: set[tuple[str, str]] = set()
        out: list[_Para] = []
        for k, qn in enumerate(scan.questions, 1):
            if qn.number != str(k):
                raise ValueError(f"문항 번호 {qn.number} ≠ 차례 {k} — 자동번호와 어긋난다")
            boxes = self._blocks(qn.blocks, f"{qn.number}번")
            tables = [b for b in qn.blocks if b.kind == "답항표"]
            if len(tables) > 1:
                raise ValueError(f"{qn.number}번 답항표가 {len(tables)}개")
            if len(qn.choices) != 5:
                raise ValueError(f"{qn.number}번 답지 {len(qn.choices)}개(5개여야 한다)")
            correct = [c.mark for c in qn.choices if c.correct]
            if len(correct) > 1:
                raise ValueError(f"{qn.number}번 정답 표시 {len(correct)}개(1개여야 한다)")
            if correct:
                self.answers[qn.number] = correct[0]
            else:  # 정답 표시 없는 초안(최종판은 원고 규칙 E005가 막는다) — 답 표시본에 이 문항 형광펜이 없다
                self.notes.append(f"{qn.number}번 정답 표시 없음 — 답 표시본에 형광펜이 없다(최종판 전에 원고에 `*`)")
            if tables:
                self.layouts[qn.number] = "답항표"
                if qn.override:
                    self.notes.append(f"{qn.number}번 {{답항={qn.override}}} — 답항표 문항이라 무시했다")
                if self.kit.typeset.get("answer_table_style") == "tabs":  # 학교 검토 의견: 답지에 표를 쓰지 않는다
                    choices = self.answer_lines(qn, tables[0])
                else:
                    choices = [_Para("choice5", [("", None)], obj=self.answer_table(qn, tables[0]))]
            else:
                self.layouts[qn.number], choices = self._choices(qn)
            group = self._head(qn) + boxes + choices
            if qn.set_rng is not None and qn.set_rng not in done_sets:
                done_sets.add(qn.set_rng)
                s = sets[qn.set_rng]
                group = self._set_head(s) + self._blocks(s.blocks, self.kit.typeset["set_head"].format(a=s.rng[0], b=s.rng[1]) + " 세트의") + group  # 세트 머리 ~ 첫 문항 끝까지 한 묶음
            group[0].brk = qn.brk  # 나눔 지시는 묶음 첫 문단(세트 첫 문항이면 세트 머리)에
            self._keep(group)
            if self.flow:
                self._flow_points(group, len(group) - len(choices))
            out += group
        if out:
            out[0].gap = False  # 첫 문단은 관리박스 바로 아래(제출본도 빈 줄 없음)
            if self.kit.typeset.get("first_question_gap"):
                self._gap_below_admin()
        return out

    def _gap_below_admin(self):
        """킷 first_question_gap(학교 검토 의견 '줄간격 주기'): 관리 구역 맨 아래 떠 있는 상자(위아래 배치) 바깥 아래 여백에
        문항 간격만큼 더한다. 첫 문항 머리의 prev 간격은 한컴이 떠 있는 상자 밑으로 밀어 내리며 먹어 버린다(12-02 렌더)."""
        floats = [t for p in admin_paragraphs(self.doc, self.kit) for run in p.runs for t in run.element.iter(q("hp", "tbl"))
                  if t.get("textWrap") == "TOP_AND_BOTTOM" and (pos := t.find(q("hp", "pos"))) is not None
                  and pos.get("treatAsChar") == "0"]
        if not floats:
            raise ValueError("first_question_gap: 관리 구역에 떠 있는 위아래 배치 상자가 없다 — 간격을 줄 자리를 못 찾았다")
        om = floats[-1].find(q("hp", "outMargin"))
        om.set("bottom", str(int(om.get("bottom", "0")) + self.kit.question_gap))
        self.doc.sections[0].mark_dirty()

    # ---- 문서에 쓰기 ---------------------------------------------------------

    def materialize(self, spec: _Para):
        sid, _, cp = self.style[spec.role]
        pid = self.para_pr(spec.role, keep=spec.keep, gap=spec.gap, align=spec.align, left=spec.left, room=spec.room,
                           stem=spec.stem, tab_stops=spec.tab_stops, tab_kind=spec.tab_kind, flow=spec.flow)
        sec = self.doc.sections[0]
        p = sec.add_paragraph("", para_pr_id_ref=pid, char_pr_id_ref=cp, inherit_style=False)
        p.style_id_ref = sid
        if spec.brk:
            p.column_break, p.page_break = spec.brk == "column", spec.brk == "page"
        for run in p.runs:
            run.remove()
        texts = [t for t, _ in spec.segs if not isinstance(t, equation.Math)]
        # 공개 API — 조각마다 run(탭은 잰 폭으로 hp:tab, 줄바꿈은 hp:lineBreak — 둘 다 hp:t 안), 수식은 문단 끝에 수식 run
        for t in texts:
            _xml_글(t)
        tabs = iter(spec.tabs)
        for text, c in spec.segs:
            if isinstance(text, equation.Math):
                self._수식(p, text.script, c or cp)
            elif "\t" in text:
                p.add_run(text, char_pr_id_ref=c or cp, tab_widths=[next(tabs) for _ in range(text.count("\t"))])
            else:
                p.add_run(text, char_pr_id_ref=c or cp)
        if spec.mark:
            _mark_first(p, spec.mark, spec.segs)
        obj = spec.obj
        if isinstance(obj, _틀):
            obj = self._put_frame(p, obj)
        elif isinstance(obj, _그림):
            obj = self._put_picture(p, obj)
        elif isinstance(obj, _표):
            obj = self._put_table(p, obj)
        elif isinstance(obj, _박스계획):
            obj = self._put_box(p, obj)
        elif obj is not None:  # 계획 밖 요소를 끼우던 길은 3단계(B14)에서 걷혔다
            raise TypeError(f"모르는 개체 계획: {type(obj).__name__}")
        if spec.drawing is not None:
            self._draw(p, pid, obj, spec.drawing)
        if spec.overlays:
            self._overlay(p, pid, obj, spec.overlays)
        return p

    # ---- 좌표로 그리는 도형(:::도형) ------------------------------------------------------------------

    def _frame(self, w: int, h: int) -> "_틀":
        """도형 자리를 잡는 보이지 않는 틀(글자처럼 취급한 선·채움 없는 사각형, 그림 자리와 같은 구실)의 계획 — 그리기는
        materialize가 한다(_put_frame)."""
        return _틀(w, h)

    def _put_frame(self, p, frame: "_틀"):
        """틀을 p의 첫 자리에 — 임시 문단에 공개 API(add_rectangle)로 그리고 move_to로 옮긴 뒤 임시 문단을 지운다."""
        sec = self.doc.sections[0]
        tmp = sec.add_paragraph("", para_pr_id_ref="0", char_pr_id_ref="0", inherit_style=False)  # 앞 문단을 물려받으면 나눔 뺀 paraPr를 새로 만든다
        rect = tmp.add_rectangle(frame.width, frame.height, line_width_mm=0, treat_as_char=True)
        rect.line_style = "NONE"
        rect.move_to(p, offset=0, keep_order=True)
        sec.remove_paragraph(tmp)
        return rect

    def _drawing_labels(self, d) -> list[Overlay]:
        """얹을 글자·점 — 점 이름(정자, 이름 놓을 쪽으로 글자 반 크기 + 틈만큼), 길이 숫자(호 꼭대기 바깥), 점 찍기, 자유 글자."""
        out: list[Overlay] = []
        gap = 0.12  # 꼭짓점·호와 글자 가장자리 사이(cm) — 0.06이면 선 끝에 닿아 보였다(10-29 렌더)
        for n, dr in d.label_dir.items():
            if not dr:
                continue
            o = Overlay("글자", f"\\mathrm{{{n}}}", 0, 0)
            bw, bh = (v / CM for v in self._overlay_box(o))
            ux, uy = drawing.unit(*drawing.방향[dr])
            off = gap + abs(ux) * bw * 0.45 + abs(uy) * bh * 0.35
            x, y = d.points[n]
            out.append(Overlay("글자", o.latex, round(x + ux * off, 3), round(y + uy * off, 3)))
        for a, b, label, side in d.lengths:
            (_, top, _), (nx, ny) = drawing.length_arc(d.points[a], d.points[b], side)
            o = Overlay("글자", label, 0, 0)
            bw, bh = (v / CM for v in self._overlay_box(o))
            off = gap + abs(nx) * bw * 0.45 + abs(ny) * bh * 0.35
            out.append(Overlay("글자", label, round(top[0] + nx * off, 3), round(top[1] + ny * off, 3)))
        out += [Overlay("점", None, x, y) for x, y in d.dots]
        return out + list(d.labels)

    def _drawing_clash(self, d, labels: list[Overlay]) -> list[str]:
        """[기계] 얹은 글자의 글자 자리(수식 상자 가운데 80%×60%)가 그린 선분과 만나는가."""
        segs = drawing.segments(d)
        out = []
        for o in labels:
            if o.kind != "글자":
                continue
            bw, bh = (v / CM for v in self._overlay_box(o))
            box = (o.x_cm - bw * 0.4, o.y_cm - bh * 0.3, o.x_cm + bw * 0.4, o.y_cm + bh * 0.3)
            if any(drawing.hits_box(sg, box) for sg in segs):
                out.append(f"${o.latex}$")
        return out

    def _origin(self, pid: str, w: int) -> tuple[int, int]:
        """그림·틀 왼쪽 위의 (가로 단 기준, 세로 문단 기준) 자리 — 문단 기준 세로 원점은 문단 앞 간격(prev) 위, 가운데 문단의
        그림 왼끝은 줄 시작 + (줄 폭 − 그림 폭) / 2(실한컴 렌더 실측 10-26: 원점·그림 위끝 오차 0.2pt 안)."""
        shape = self.doc.styles.paragraph_property(pid)  # 여백은 case 분기, 없으면 바로 아래 margin
        m = {k: int(getattr(shape.margin, k)) for k in ("intent", "left", "right", "prev", "next")
             if getattr(shape.margin, k) is not None}
        start = m.get("left", 0) + m.get("intent", 0)
        line_w = self.kit.columns["width"] - m.get("left", 0) - m.get("right", 0) - m.get("intent", 0)
        center = shape.alignment is not None and shape.alignment.horizontal == "CENTER"
        return start + ((line_w - w) // 2 if center else 0), m.get("prev", 0)

    @staticmethod
    def _float(obj, x: int, y: int):
        """떠 있는 개체로 — 글 앞, 문단 기준 세로·단 기준 가로 (x, y), 쪽 영역 안으로 제한, 겹침 허용(obj.set_position).
        음수 오프셋은 한/글처럼 부호 없는 32비트 꼴로 적힌다(compose-x float-negative-offset)."""
        obj.set_position(treat_as_char=False, text_wrap="IN_FRONT_OF_TEXT", flow_with_text=True, allow_overlap=True,
                         vertical_relative_to="PARA", horizontal_relative_to="COLUMN", vertical_alignment="TOP",
                         horizontal_alignment="LEFT", vertical_offset=y, horizontal_offset=x)
        return obj

    def _draw(self, p, pid: str, frame: ET._Element, d) -> None:
        """도형을 개체마다 따로 — 면(채운 다각형, 테두리 없음) → 선·점선 → 곡선 → 길이 점선 호 → 직각 표시. 글자·점은 _overlay가
        뒤에 얹는다(문단 안 차례 = 위에 그려지는 차례)."""
        x0, y0 = self._origin(pid, frame.box_width)

        def hw(pts):  # cm 좌표들 → (단 기준 왼쪽 위, 그 기준의 상대 좌표들) HWPUNIT
            xs, ys = [round(x * CM) for x, _ in pts], [round(y * CM) for _, y in pts]
            mx, my = min(xs), min(ys)
            return (x0 + mx, y0 + my), [(x - mx, y - my) for x, y in zip(xs, ys)]

        def style(shape, kind: str, dash: bool) -> None:
            # 선 굵기는 HWPUNIT 그대로 — line_width_mm은 mm × 283을 자른 값을 쓰므로 반 단위를 더해 넘긴다
            shape.line_width_mm = (선_굵기[kind] + 0.5) / 283
            if dash:
                shape.line_style = "DASH"

        for ns, color in d.faces:
            (x, y), pts = hw([d.points[n] for n in ns])
            el = p.add_polygon(pts, line_width_mm=0, fill_color=color, treat_as_char=False)
            el.line_style = "NONE"
            self._float(el, x, y)
        for a, b, dash in d.lines:
            (x, y), [(ax, ay), (bx, by)] = hw([d.points[a], d.points[b]])
            el = p.add_line(ax, ay, bx, by, treat_as_char=False)
            style(el, "점선" if dash else "선", dash)
            self._float(el, x, y)
        for pts_cm, dash in d.curves:
            (x, y), pts = hw(pts_cm)
            el = p.add_curve(pts, treat_as_char=False)
            style(el, "점선" if dash else "선", dash)
            self._float(el, x, y)
        for a, b, _, side in d.lengths:
            (x, y), pts = hw(drawing.length_arc(d.points[a], d.points[b], side)[0])
            el = p.add_curve(pts, treat_as_char=False)
            style(el, "호", True)
            self._float(el, x, y)
        for h, a, b in d.rights:
            for seg in drawing.right_mark(d.points[h], d.points[a], d.points[b]):
                (x, y), [(ax, ay), (bx, by)] = hw(list(seg))
                el = p.add_line(ax, ay, bx, by, treat_as_char=False)
                style(el, "직각", False)
                self._float(el, x, y)

    def _overlay_box(self, o: Overlay) -> tuple[int, int]:
        """얹을 것의 상자 (폭, 높이) HWPUNIT — 점은 점_지름, 글자는 발문 수식 크기의 수식 상자."""
        if o.kind == "점":
            return 점_지름, 점_지름
        return equation.box(equation.to_script(o.latex), self.글자_크기(self.style["number"][2]))

    def _overlay_clash(self, at: dict, overlays: list[Overlay]) -> list[str]:
        """얹은 글자 중 그림의 선·글자와 겹치는 것 — 글자 자리(수식 상자 가운데 폭 80%·높이 60%, 글자 모양이 찍히는 곳) 밑
        원본 그림 픽셀의 어두운 점 비율이 겹침_비율보다 크면. [기계] 픽셀 셈이다(겹쳐도 되는지는 보지 않는다)."""
        with Image.open(Path(self.image_root) / at["src"]) as src:
            im = ImageOps.exif_transpose(src).convert("L")
        wcm = at["width_cm"]
        hcm = wcm * im.height / im.width
        out = []
        for o in overlays:
            if o.kind == "점":
                continue
            bw, bh = (v / CM for v in self._overlay_box(o))
            x0, x1 = (o.x_cm - bw * 0.4) / wcm * im.width, (o.x_cm + bw * 0.4) / wcm * im.width
            y0, y1 = (o.y_cm - bh * 0.3) / hcm * im.height, (o.y_cm + bh * 0.3) / hcm * im.height
            box = (max(0, round(x0)), max(0, round(y0)), min(im.width, round(x1)), min(im.height, round(y1)))
            if box[2] <= box[0] or box[3] <= box[1]:
                continue  # 그림 밖 — 겹칠 것이 없다
            hist = im.crop(box).histogram()
            if sum(hist[:110]) / max(1, sum(hist)) > 겹침_비율:
                out.append(f"${o.latex}$ {{x={o.x_cm}cm y={o.y_cm}cm}}")
        return out

    def _overlay_room(self, pic, overlays: list[Overlay]) -> tuple[int, int]:
        """얹은 것이 그림 위끝보다 위로, 아래끝보다 아래로 나가는 만큼(HWPUNIT). 한/글은 문단 기준 음수 세로 오프셋을 0으로
        자른다(실한컴 렌더 10-26: 그림 위로 0.3cm 나간 글자가 문단 위끝에 붙었다) — 위로 나가는 만큼 문단 앞 간격을 둔다."""
        h = int(pic.find(q("hp", "sz")).get("height")) if isinstance(pic, ET._Element) else pic.height  # 그림 요소 · 틀 계획
        above = below = 0
        for o in overlays:
            bh = self._overlay_box(o)[1]
            cy = round(o.y_cm * CM)
            above, below = max(above, bh // 2 - cy), max(below, cy + (bh - bh // 2) - h)
        return max(0, above), max(0, below)

    def _overlay(self, p, pid: str, pic: ET._Element, overlays: list[Overlay]) -> None:
        """그림 위에 글자(한/글 수식)·점(채운 원)을 같은 문단의 떠 있는 개체로 얹는다 — 교사가 한/글에서 얹는 방식 그대로
        (10-26 수학 교사 답: 글자를 지운 그림 + 문제와 같은 글꼴·크기의 수식, 점도 따로).

        자리: 개체는 문단 기준(vertRelTo=PARA) 세로, 단 기준(COLUMN) 가로다. 문단 기준 세로 원점은 문단 앞 간격(prev)
        **위**이고, 글자처럼 취급한 그림 혼자인 문단에서 그림 위끝은 원점 + prev다. 가운데 문단의 그림 왼끝은 줄 시작 +
        (줄 폭 − 그림 폭) / 2(실한컴 렌더 실측 10-26: 원점·그림 위끝 오차 0.2pt 안). 원고 좌표는 그림 왼쪽 위에서 잰
        얹을 것의 중심이다. 수식 글자는 상자 + 바깥 여백 안쪽에 찍힌다(hp:outMargin)."""
        x0, y0 = self._origin(pid, int(pic.find(q("hp", "sz")).get("width")) if isinstance(pic, ET._Element) else pic.box_width)
        cp = self.style["number"][2]  # 발문 수식과 같은 글자 크기(발문 = 문항 번호 스타일 문단)
        for o in overlays:
            cx, cy = x0 + round(o.x_cm * CM), y0 + round(o.y_cm * CM)
            bw, bh = self._overlay_box(o)
            if o.kind == "점":
                el = p.add_ellipse(점_지름, 점_지름, line_color="#000000", fill_color="#000000", treat_as_char=False)
            else:
                el = self._수식(p, equation.to_script(o.latex), cp)
            om = el.out_margins
            ol, ot = (int(om.left or 0), int(om.top or 0)) if om is not None else (0, 0)
            left, top = cx - bw // 2, cy - bh // 2
            if left < 0 or left + bw > self.kit.columns["width"]:
                what = "점" if o.kind == "점" else f"${o.latex}$"
                raise ValueError(f"그림 위 {what} {{x={o.x_cm}cm y={o.y_cm}cm}}이 단 밖으로 나간다 — 좌표를 고친다")
            self._float(el, left - ol, top - ot)


_낱말 = re.compile(r"((?:__.+?__|[^\s_]|_(?!_))+)(\s*)")  # 낱말 = 공백 없는 덩어리, 밑줄 `__…__`은 공백이 있어도 한 덩어리


def wrap_words(text: str, avail: int, m: Metrics) -> str:
    """칸 글이 avail(HWPUNIT)에 한 줄로 들어가지 않으면 낱말 사이 공백을 줄바꿈(\\n → hp:lineBreak)으로 바꾼다 — 낱말 단위로
    앞에서부터 채운다(추정 글자 폭). 한글은 표 칸에서 KEEP_WORD여도 낱말 한가운데서 접는다(Task 19 렌더: `가나다`가
    `가나/다`로) — 접을 자리를 조판이 정한다. 밑줄 `__…__`은 안에 공백이 있어도 한 낱말로 다룬다(가운데서 끊으면 밑줄이
    풀린다). 접지 않는 자리의 공백은 원고 그대로(두 칸이면 두 칸). 한 낱말이 avail보다 길면 그 낱말은 그대로 둔다.
    수식 `$…$`은 안에 공백이 있어도 한 덩어리다(가린 글에서 나눈다)."""
    masked, 폭, maths = _가림(text, m)
    if 폭(masked.replace("__", "")) <= avail:
        return text
    parts = [(x.group(1), x.group(2)) for x in _낱말.finditer(masked.strip())]
    if len(parts) < 2:
        return text
    out, cur, sep = [], parts[0][0], parts[0][1]
    for word, nxt in parts[1:]:
        cand = cur + sep + word
        if 폭(cand.replace("__", "")) > avail:
            out.append(cur)
            cur = word
        else:
            cur = cand
        sep = nxt
    out.append(cur)
    return equation.unmask("\n".join(out), maths)


_XML_밖 = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def _xml_글(text: str) -> None:
    """XML에 쓸 수 없는 글자가 든 글이면 run을 직접 쓸 때(lxml)와 같은 예외로 멈춘다 — add_run은 그 글자를 걸러 쓰지만 조판은
    옛 길처럼 멈춘다. 탭·줄바꿈으로 나눈 조각마다 본다(옛 길이 hp:t 글에 넣던 단위 — 짝 없는 대리 글자 오류의 자리가 같게)."""
    for piece in re.split(r"[\t\n]", text):
        if _XML_밖.search(piece):
            raise ValueError("All strings must be XML compatible: Unicode or ASCII, no NULL bytes or control characters")
        piece.encode("utf-8")  # 짝 없는 대리 글자 — UnicodeEncodeError


def _mark_first_ok(segs, mark: str) -> bool | None:
    """조각 첫머리(조각 시작·탭 뒤·줄바꿈 뒤) 정답 원문자 자리가 있으면, 원문자가 처음 나오는 곳이 그 자리인가(add_highlight가
    칠할 곳이 옛 길이 칠할 곳과 같은가). 자리가 없으면 None."""
    texts = [t for t, _ in segs if not isinstance(t, equation.Math)]
    spot = next((k for k, t in enumerate(texts) if any(x.startswith(mark) for x in re.split(r"[\t\n]", t))), None)
    if spot is None:
        return None
    first = next(k for k, t in enumerate(texts) if mark in t)
    at = texts[first].index(mark)
    return first == spot and (at == 0 or texts[first][at - 1] in "\t\n")


def _mark_first(p, mark: str, segs) -> None:
    """문단의 조각 첫머리 정답 원문자에 형광펜(paragraph.add_highlight) — 자리가 없으면 멈춘다. 원문자가 그 자리보다 앞에도
    있는 문단은 그 자리를 글자 자리로 칠한다(_mark_offset)."""
    ok = _mark_first_ok(segs, mark)
    if ok is None:
        raise ValueError(f"형광펜 {mark}를 칠할 자리가 없다: {_글(segs)!r}")
    if ok:
        _paint_answer(p, mark)
        return
    at = _mark_offset(p, mark, "\t\n")  # 조각 첫머리(조각 시작·탭 뒤·줄바꿈 뒤) 가운데 처음 — 옛 길이 칠하던 곳
    _paint_answer(p, mark, at)


def _paint_answer(p, mark: str, at: int | None = None) -> None:
    """정답 원문자 칠하기 — 글자 음영(charPr shadeColor, format_range)을 먼저, 그 위에 형광펜(add_highlight).

    형광펜은 한/글 인쇄 설정 '형광펜'(HPrint.PrintMarkPen, 기본 꺼짐)을 따라 PDF·종이에서 빠지지만 글자 음영은 늘 찍힌다
    (Windows 한/글 2024 실측 2026-12-09). 형광펜은 남긴다 — 학교 원안지 관례이고 원고 되돌리기(reverse)가 읽는다.
    at이 없으면 문단에서 처음 나오는 곳(add_highlight(match=)이 칠하는 곳)."""
    start = p.text.index(mark) if at is None else at
    p.format_range(start, start + len(mark), highlight=형광)  # 런을 나눠 원문자만 제 런으로 — 형광펜은 그 런 안에 든다
    if at is None:
        p.add_highlight(color=형광, match=mark)
    else:
        p.add_highlight(color=형광, start=at, end=at + len(mark))


def _mark_offset(p, mark: str, seps: str) -> int | None:
    """문단에서 칠할 자리의 글자 자리 — 런 글의 첫머리나 seps(탭·줄바꿈) 바로 뒤가 원문자로 시작하는 첫 곳(런 차례).
    런 글을 이은 것이 문단 글이다(수식·컨트롤은 글자를 차지하지 않는다)."""
    off = 0
    for r in p.runs:
        t = r.text
        for i in [0] + [k + 1 for k, ch in enumerate(t) if ch in seps]:
            if t.startswith(mark, i):
                return off + i
        off += len(t)
    return None


def _box_parts(block: Block) -> list[tuple[str, object]]:
    """박스 줄들 → [("글", 줄) | ("표", md 표 줄들) | ("그림", Block) | ("코드", 줄들)] — 이어진 표 줄은 한 표.
    ``` … ``` 사이 줄은 코드(앞 공백·빈 줄 그대로)."""
    out: list[tuple[str, object]] = []
    code: list[str] | None = None
    for raw in block.lines:
        ln = raw.strip()
        if code is not None:
            if ln == "```":
                out.append(("코드", code))
                code = None
            else:
                code.append(raw.rstrip())
            continue
        if ln.startswith("```"):
            code = []
            continue
        m = IMG_RE.match(ln)
        if TABLE_ROW_RE.match(ln):
            if out and out[-1][0] == "표":
                out[-1][1].append(ln)
            else:
                out.append(("표", [ln]))
        elif m:
            if m.group("align") or m.group("indent"):  # 박스 안 그림은 칸 가운데 — 단 왼쪽 정렬은 문항 블록 그림만
                raise ValueError(f"L{block.line_no} 박스 안 그림 {m.group('src')}에 align·indent를 쓸 수 없다(칸 가운데)")
            out.append(("그림", Block("그림", (ln,), img_attrs(m), block.line_no)))
        elif OVERLAY_RE.match(ln):  # 박스 안 그림에는 아직 얹지 않는다(원고 규칙 E027) — 글로 찍히게 두지 않는다
            raise ValueError(f"L{block.line_no} :::{block.kind} 안의 그림 위 얹기 줄 {ln[:24]!r} — 박스 안 그림에는 아직 얹지 않는다")
        elif ln:
            out.append(("글", ln))
    if code is not None:
        raise ValueError(f"L{block.line_no} :::{block.kind} 안의 코드 블록이 닫히지 않았다(```)")
    return out


def compose(doc: HwpxDocument, scan: Scan, kit: Kit, *, answer_key: bool, image_root: Path | None = None,
            flow: bool = False) -> ComposeResult:
    """prepare_form(+fill_slots+refresh)을 거친 문서의 샘플 구역을 견본 채집 뒤 문항으로 바꾼다.
    flow(단 나눔 flow)면 문항 안 블록 사이에 단 넘김 자리를 연다(_flow_points)."""
    samples = harvest_samples(doc, kit)
    scan = 물결_원고(scan, [tuple(x) for x in kit.typeset["text_replace"]])
    c = _Composer(doc, kit, samples, answer_key=answer_key, image_root=image_root)
    c.flow = flow
    specs = c.plan(scan)
    if not specs:
        raise ValueError("조판할 문항이 없다")
    sec = doc.sections[0]
    start, end = _body_region(doc, kit)
    paras = list(sec.paragraphs)
    old = paras[start:end + 1]
    temp = [c.materialize(s) for s in specs]  # 꼬리 뒤에 임시로 붙였다가
    new = sec.insert_paragraphs(start, temp)   # 샘플 구역 자리로 복제하고
    for w in reversed(temp):                   # 임시본과 샘플 구역을 지운다
        sec.remove_paragraph(w)
    for w in reversed(old):
        sec.remove_paragraph(w)
    after = start + len(new) - 1  # 보존 블록(서술형·논술형 등)은 문항 뒤·꼬리 박스 앞에 원본 모양 그대로(preserve)
    for k, b in enumerate(scan.preserved, 1):
        after = preserve.insert_region(doc, (Path(image_root) if image_root else Path(".")) / b.attrs["src"], after,
                                       f"보존_{k:02d}")
    sec.mark_dirty()
    return ComposeResult(answers=dict(c.answers), layouts=dict(c.layouts), notes=list(c.notes))


LOOSER = {"1행": "2행", "2행": "3행", "3행": "5행"}  # 답지가 접히면 한 단계 느슨한 형으로(렌더 루프)


def _문단_글(paragraph) -> str:
    """문단의 글(hp:t의 글자)을 문서 차례로 — 표가 있는 자리에는 그 칸 문단의 글이(같은 방식으로), 글상자 따위 도형 안 문단의
    글도 그 자리에 든다. 수식은 그 한/글 수식 문자열로(수식 설명 글 '수식입니다.'는 넣지 않는다). 탭·줄바꿈 같은 글자 요소는
    글로 세지 않는다."""
    out = []
    for r in paragraph.runs:
        for it in r.content:
            if it.kind == "equation":
                out.append(it.object.script or "")
            elif it.container == "t" and it.kind == "text":
                out.append(it.text)
            elif it.kind == "table":
                cap = it.object.caption  # 캡션은 표 XML에서 칸보다 앞
                out += [_문단_글(cp) for cp in (cap.paragraphs if cap is not None else ())]
                out += [_문단_글(cp) for row in it.object.rows for cell in row.cells for cp in cell.paragraphs]
            elif it.container == "ctrl" and hasattr(it.object, "paragraphs"):  # 메모 누름틀·각주·미주의 문단
                out += [_문단_글(cp) for cp in it.object.paragraphs]
            elif it.container == "run" and not hasattr(it.object, "iter_paragraphs") \
                    and getattr(it.object, "caption", None) is not None:  # 그림 따위의 캡션
                out += [_문단_글(cp) for cp in it.object.caption.paragraphs]
            elif it.container == "run" and hasattr(it.object, "iter_paragraphs"):
                out += ["".join(x.object.script or "" if x.kind == "equation" else x.text
                                for rr in pl.paragraph.runs for x in rr.content
                                if x.kind == "equation" or (x.container == "t" and x.kind == "text"))
                        for pl in it.object.iter_paragraphs()]
    return "".join(out)


def _원고_글(text: str) -> str:
    """원고 글 → _문단_글과 견줄 글 — 수식 `$…$`은 한/글 수식 문자열로, `\\$`는 `$`로."""
    masked, maths = equation.mask(text)
    return "".join(maths[k].script if (k := equation.자리_번호(ch)) is not None else ch for ch in masked)


def choice_paragraphs(doc: HwpxDocument, kit: Kit, number: int) -> list[int]:
    """number번 문항의 답지 줄 문단 인덱스(답항 스타일 4종) — 머리부터 다음 머리(또는 꼬리) 앞까지."""
    ids = style_ids(doc)
    roles = {ids[kit.styles[r]][0] for r in ("choice1", "choice2", "choice3", "choice5")}
    heads = question_heads(doc)
    ps = list(doc.sections[0].paragraphs)
    start = heads[number - 1]
    end = heads[number] if number < len(heads) else len(ps) - 1
    return [i for i in range(start, end) if str(ps[i].style_id_ref) in roles]


def relayout_choices(doc: HwpxDocument, kit: Kit, qn: Question, kind: str, *, answer_key: bool) -> None:
    """조판이 끝난 문서에서 qn의 답지 줄 문단만 kind 배치형으로 다시 쓴다(보호 묶음·정답 형광펜 유지)."""
    qn = _물결_문항(qn, [tuple(x) for x in kit.typeset["text_replace"]])  # 조판 때처럼 — 문서의 답지는 이미 바뀐 글이다
    old = choice_paragraphs(doc, kit, int(qn.number))
    if not old:
        raise ValueError(f"{qn.number}번 답지 줄 문단이 없다")
    sec = doc.sections[0]
    ps = list(sec.paragraphs)
    victims = [ps[i] for i in old]
    have = re.sub(r"\s", "", "".join(_문단_글(ps[i]) for i in old))
    want = re.sub(r"\s", "", "".join(_원고_글(f"{c.mark}{c.text}".replace("__", "")) for c in qn.choices))
    if have != want:  # 원고가 이 문서와 다르다 — 다른 문항의 답지로 덮어쓰지 않게 멈춘다
        raise ValueError(f"{qn.number}번 답지가 원고와 다르다: 문서 {have!r} ≠ 원고 {want!r}")
    c = _Composer(doc, kit, Samples(None, None, None), answer_key=answer_key)  # 답지 조판은 견본을 쓰지 않는다
    _, specs = c._choices(dataclasses.replace(qn, override=kind))
    last_pp = doc.styles.paragraph_property(victims[-1].para_pr_id_ref)
    last_bs = None if last_pp is None else last_pp.break_setting
    for s in specs[:-1]:
        s.keep = True  # 묶음 안 답지 줄은 keepWithNext
    specs[-1].keep = bool(last_bs is not None and last_bs.keep_with_next)  # 마지막 줄은 원래 줄을 따른다
    temp = [c.materialize(s) for s in specs]
    sec.insert_paragraphs(old[0], temp)
    for w in reversed(temp):
        sec.remove_paragraph(w)
    for w in reversed(victims):
        sec.remove_paragraph(w)
    sec.mark_dirty()


def _mark_eligible(run, mark: str) -> bool:
    """런 글(hp:t)이 정답 원문자로 시작하거나 탭 바로 뒤 글이 정답 원문자로 시작하는가 — 형광펜 표지 뒤(이미 칠한 자리)는 아니다."""
    items = [it for it in run.content if it.container == "t"]
    if items and items[0].kind == "text" and items[0].text.startswith(mark):
        return True
    return any(a.kind == "tab" and b.kind == "text" and b.text.startswith(mark) for a, b in zip(items, items[1:]))


def _mark_spot(paragraphs, mark: str):
    """정답 형광펜을 칠할 문단 — 칠할 자리(_mark_eligible)가 있는 런이 든 첫 문단. 그 문단에서 원문자가 처음 나오는 런이 그
    런이어야 하고 그 런에서 처음 나오는 곳이 그 자리여야 한다(paragraph.add_highlight는 처음 나오는 곳을 칠한다)."""
    for p in paragraphs:
        for r in p.runs:
            if not _mark_eligible(r, mark):
                continue
            first = next(x for x in p.runs if mark in x.text)
            at = first.text.index(mark)
            return p, first == r and (at == 0 or first.text[at - 1] == "\t")
    return None, False


def add_answer_marks(doc: HwpxDocument, kit: Kit, answers: dict[str, str], *, draft: bool = False) -> None:
    """굳힌 문항지에 정답 칠(글자 음영 + 형광펜, _paint_answer)만 더한다(답 표시본) — 조판의 answer_key와 같은 자리·모양,
    글자·나눔은 그대로(칠한 문단은 런이 나뉘고 줄 캐시가 비어 한/글이 다시 잰다).

    자리 = 그 문항 답지 줄 문단(답항표면 그 표의 칸)에서 조각 첫머리가 정답 원문자인 곳(줄 첫머리 또는 탭 뒤).
    draft(초안)면 정답 표시 없는 문항은 칠하지 않고 넘어간다(한/글 초안을 되돌린 원고 — 10-01). 최종판은 멈춘다.
    칠하기는 공개 API(paragraph.add_highlight — <markpenBegin/>①<markpenEnd/>, 자리가 앞에 또 있으면 start=·end=)로.
    """
    from .fit import inner_paragraphs

    ps = list(doc.sections[0].paragraphs)
    inner = inner_paragraphs(doc)
    n = len(question_heads(doc))
    missing = [k for k in range(1, n + 1) if not answers.get(str(k))]
    if missing and not draft:  # 칠하기 전에 — 반쯤 칠한 문서를 남기지 않게
        raise ValueError(f"{', '.join(f'{k}번' for k in missing)} 정답이 없다 — answers에 없다(원고의 * 표시를 본다)")
    for k in range(1, n + 1):
        if k in missing:
            continue
        mark = answers[str(k)]
        rows = choice_paragraphs(doc, kit, k)
        spot, first = _mark_spot((x for i in rows for x in (ps[i], *inner[i])), mark)
        if spot is None:
            raise ValueError(f"{k}번 정답 {mark}를 칠할 자리가 답지 줄에 없다")
        if first:
            _paint_answer(spot, mark)
        else:  # 원문자가 칠할 자리보다 앞에도 있다 — 그 자리를 글자 자리로 칠한다(본체 #782)
            _paint_answer(spot, mark, _mark_offset(spot, mark, "\t"))


def _set_box_row(tbl, content, cc: int, cr: int, rails, h: int) -> None:
    """박스 내용 행 높이를 h로 — 표 높이는 h − (내용 칸 옛 높이)만큼, 내용 칸과 내용 행에 앵커가 있는 레일 칸은 h로, 다른 칸은
    그대로(양식의 행 높이와 칸 높이가 어긋나도 그 꼴을 지킨다). table.set_row_height가 표 높이를 그만큼 바꾸게 행 높이를 주고,
    그 행을 지나며 함께 바뀐 칸을 칸마다 되돌린다."""
    delta = h - content.height
    # 표 높이를 delta만큼 — 내용 행부터, 줄일 때 한 행이 다 받지 못하면(행 높이는 1 이상) 높은 행부터 나눠 받는다
    rows = tbl.row_heights
    for r in [cr] + sorted((x for x in range(len(rows)) if x != cr), key=lambda x: -rows[x]):
        if not delta:
            break
        rows = tbl.row_heights
        take = delta if delta > 0 else max(delta, 1 - rows[r])
        if not take:
            continue
        crossing = [x.cell for x in tbl.iter_grid() if x.is_anchor and x.row <= r < x.row + x.cell.span[0]]
        before = [x.height for x in crossing]
        tbl.set_row_height(r, rows[r] + take)
        for cell, was in zip(crossing, before):
            cell.set_size(height=was)
        delta -= take
    if delta:
        raise ValueError(f"박스 표 높이를 줄일 행 높이가 모자란다(남은 {delta}, 행 높이 {list(tbl.row_heights)})")
    anchors = {(x.column, x.row): x.cell for x in tbl.iter_grid() if x.is_anchor}
    for col in (cc, *rails):
        if (col, cr) in anchors:
            anchors[(col, cr)].set_size(height=h)


def resize_boxes(doc: HwpxDocument, kit: Kit, lines: dict) -> int:
    """〈보기〉·자료 박스의 내용 행 높이를 한컴이 잰 실제 줄 수(lines: fit.Lines, 키 = (최상위 문단, 안 문단 차례))로
    다시 맞춘다 — 바뀐 박스 수. 조판은 추정 줄 수로 셀 높이를 잡는데 한글은 셀을 늘리기만 하고 줄이지 않는다. 그래서
    자간 맞춤이 줄을 당긴 항목(또는 추정이 넘친 항목)이 있으면 박스 아래가 한 줄 빈다(Task 29 발견, 아랫여백 20.4 vs 11.6pt).
    높이 식은 _box와 같다: 글 줄 = 줄 수 × 피치(+ 수식이 든 줄은 한컴 줄 높이 − 글자 높이), 개체 줄 = 개체 높이 + 바깥 여백
    + (피치 − 글자 높이), 끝에 kit.metrics.box_extra − 피치.
    내용 셀 글 문단 가운데 하나라도 lines에 없으면 그 박스는 그대로 둔다. 높이는 kit.box_min_height(양식 견본 내용 셀)
    밑으로 내리지 않는다 — 교사도 양식 박스에서 시작하고 한글은 셀을 늘리기만 해서 제출본 세 줄 박스는 모두 이 높이다.
    """
    from .fit import inner_paragraphs

    ids = style_ids(doc)
    c = _Composer(doc, kit, Samples(None, None, None), answer_key=False)
    shapes = {tuple(int(n) for n in spec["shape"]): k for k, spec in kit.boxes.items() if isinstance(spec, dict)}
    changed = 0
    paras = list(doc.sections[0].paragraphs)
    inner = inner_paragraphs(doc)
    for i, p in enumerate(paras):
        if i == 0 or i == len(paras) - 1:  # 관리박스·꼬리 박스 문단의 표는 박스가 아니다(학교 B 꼬리 박스도 1×1)
            continue
        subs = inner[i]  # 키의 둘째 값 = 이 목록의 차례(fit.read_lines와 같다)
        for tbl in p.tables:
            kind = shapes.get((tbl.row_count, tbl.column_count))
            if kind is None:
                continue
            _, (cc, cr), rails, role = _박스(kit, kind)
            content = next((x.cell for x in tbl.iter_grid() if x.is_anchor and (x.column, x.row) == (cc, cr)), None)
            if content is None:
                continue
            cell_ps = content.paragraphs
            if not cell_ps or ids[kit.styles[role]][0] not in {str(x.style_id_ref) for x in cell_ps}:
                continue  # 박스 모양이지만 우리 박스가 아니다(양식 견본 등)
            pitch, h, ok = c._line_pitch(role), 0, True
            for para in cell_ps:
                obj = next((it.object for r in para.runs for it in r.content if it.kind in ("table", "picture")), None)
                if obj is not None:
                    om = obj.out_margins
                    h += obj.height + om.top + om.bottom + pitch - kit.metrics.char_height
                    continue
                j = next((n for n, e in enumerate(subs) if e == para), None)
                got = None if j is None else lines.get((i, j))
                if got is None:
                    ok = False
                    break
                h += got.n * pitch + got.extra(kit.metrics.char_height)  # 수식이 든 줄은 한컴이 잰 만큼 더 높다
            if not ok:
                continue
            h += kit.metrics.box_extra - pitch
            if kit.box_min_height is not None:
                h = max(h, kit.box_min_height)  # 양식 견본 내용 셀 높이 밑으로 내리지 않는다
            old = content.height
            if old == h:
                continue
            _set_box_row(tbl, content, cc, cr, rails, h)
            changed += 1
    if changed:
        doc.sections[0].mark_dirty()
    return changed
