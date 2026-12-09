"""md v2 스캐너 — 검사 전용 IR. 조판 IR은 upstream(office/exam)이 만든다."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from .equation import split_pipes
from .frontmatter import FrontMatter, parse_front_matter

# 배점: [3.5점] · [20점] · [ 20 점 ] · (4점) · 20점 — 선생님이 자연스럽게 쓰는 표기를 다 받는다.
# 대괄호·맨 숫자는 [N.N점]으로 맞춰 적고(points_raw), 소괄호는 W003(권장 표기 안내)이 보도록 그대로 둔다.
_수 = r"\d+(?:\.\d+)?"
_배점 = (rf"(?:\[\s*(?P<p1>{_수})\s*점\s*\]|\(\s*(?P<p2>{_수})\s*점\s*\)|(?P<p3>{_수})\s*점(?![^\s{{]))?"
       r"(?:\[[^\]]*\])?")
_덮 = r"(?P<opts>(?:\s*\{[^{}]*\})*)"  # 문항 지시: {답항=N행} · {단나눔} · {쪽나눔}(Task 29) — _지시가 푼다
_지시_답항 = re.compile(r"^답항=(1행|2행|3행|5행)$")
나눔_지시 = {"단나눔": "column", "쪽나눔": "page"}
Q_RE = re.compile(r"^##\s+(?P<n>\d+)\.\s*" + _배점 + _덮 + r"\s*$")
PRESERVE_RE = re.compile(r"^##\s+보존\s*$")  # 서술형·논술형 등 아직 조판하지 않는 구간 — 원본 그대로 옮겨 심는다(:::보존)
SET_RE = re.compile(r"^##\s+(?P<a>\d+)\s*[~∼]\s*(?P<b>\d+)\.\s*세트\s*$")
MEMBER_RE = re.compile(r"^###\s+(?P<n>\d+)\.\s*" + _배점 + _덮 + r"\s*$")
CHOICE_RE = re.compile(r"^(?P<star>\*?)(?P<mark>[①②③④⑤])\s*(?P<t>.*)$")
FENCE_OPEN_RE = re.compile(r"^:::(?P<name>\S+)(?:\s+(?P<attrs>.*))?$")
FENCE_CLOSE_RE = re.compile(r"^:::\s*$")
CODE_FENCE_RE = re.compile(r"^```(?P<lang>\S*)\s*$")  # 코드 블록(Task 30) — 문항·세트 블록으로, 또는 :::자료 안에서
# 그림 줄: `![](경로){width=Ncm}` — 단 왼쪽에 둘 때는 `{width=Ncm align=left indent=Ncm}`(indent는 단 왼쪽에서 띄울 거리, 선택).
# 속성 차례는 width → align → indent로 고정(역변환이 이 차례로 쓴다). align을 안 쓰면 가운데.
IMG_RE = re.compile(r"^!\[\]\((?P<src>[^)]+)\)(?:\{width=(?P<w>[\d.]+)cm(?:\s+align=(?P<align>left|center))?"
                    r"(?:\s+indent=(?P<indent>[\d.]+)cm)?\})?\s*$")


def img_attrs(m: re.Match) -> dict:
    """그림 줄 매치 → Block attrs(src·width_cm·align·indent_cm)."""
    return {"src": m.group("src"), "width_cm": float(m.group("w")) if m.group("w") else None,
            "align": m.group("align") or "center", "indent_cm": float(m.group("indent")) if m.group("indent") else 0.0}


# 그림 위 얹기(10-26 수학 교사 답): `:::그림` 펜스 안, 그림 줄 아래 한 줄에 하나. 좌표는 그림 왼쪽 위에서 잰 얹을 것의
# 중심(cm, 음수 가능 — 그림 밖 가장자리 글자). 글자 `$LaTeX$ {x=1.3cm y=-0.09cm}`는 발문 수식과 같은 한/글 수식으로,
# 점 `● {x=1.5cm y=2cm}`는 채운 원으로 그림 위에 따로 얹는다(교사가 한/글에서 지우고 옮길 수 있게).
OVERLAY_RE = re.compile(r"^(?P<what>\$.+\$|●)\s*\{x=(?P<x>-?\d+(?:\.\d+)?)cm\s+y=(?P<y>-?\d+(?:\.\d+)?)cm\}\s*$")


@dataclass(frozen=True)
class Overlay:
    kind: str           # "글자" · "점"
    latex: str | None   # 글자의 `$…$` 안
    x_cm: float
    y_cm: float


def overlay_line(o: Overlay) -> str:
    """Overlay → 원고 줄(역변환이 쓴다). 좌표는 0.01cm까지."""
    what = "●" if o.kind == "점" else f"${o.latex}$"
    return f"{what} {{x={_cm(o.x_cm)}cm y={_cm(o.y_cm)}cm}}"


def _cm(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def figure_parts(block: Block) -> tuple[list[str], list[Overlay], list[str]]:
    """`:::그림` 펜스 → (그림 줄들, 얹을 것들, 귀속 불가 줄들). 그림 한 줄짜리 블록(펜스 없이)은 얹을 것이 없다."""
    pics, overlays, bad = [], [], []
    for ln in block.lines:
        s = ln.strip()
        if IMG_RE.match(s):
            pics.append(s)
        elif m := OVERLAY_RE.match(s):
            w = m.group("what")
            overlays.append(Overlay("점", None, float(m.group("x")), float(m.group("y"))) if w == "●"
                            else Overlay("글자", w[1:-1].strip(), float(m.group("x")), float(m.group("y"))))
        elif s:
            bad.append(s)
    return pics, overlays, bad
TABLE_ROW_RE = re.compile(r"^\|.*\|\s*$")
_ATTR_RE = re.compile(r'(\w+)=(?:"([^"]*)"|(\S+))')
펜스_이름 = ("자료", "보기", "조건", "답항표", "그림", "보존", "도형")  # 조건: 〈조건〉 박스(학교 B 결정표 29) — 킷에 견본이 있어야 조판된다. 도형: 좌표로 그리는 그림(drawing)


@dataclass(frozen=True)
class Choice:
    mark: str
    text: str
    correct: bool
    line_no: int


@dataclass(frozen=True)
class Block:
    kind: str
    lines: tuple[str, ...]
    attrs: dict
    line_no: int


@dataclass(frozen=True)
class Question:
    number: str
    points: float | None
    points_raw: str | None
    override: str | None
    stem: tuple[str, ...]
    blocks: tuple[Block, ...]
    choices: tuple[Choice, ...]
    line_no: int
    set_rng: tuple[str, str] | None = None
    brk: str | None = None  # 나눔 지시 — "column"({단나눔}) · "page"({쪽나눔}): 이 문항 묶음이 새 단·새 쪽에서 시작한다
    points_line: bool = False  # {배점=줄바꿈} — 배점을 발문 끝 대신 다음 줄 오른쪽 끝 문단에(학교 연수자료: 배점이 줄을 넘으면 다음 줄 오른쪽)


@dataclass(frozen=True)
class QuestionSet:
    rng: tuple[str, str]
    passage: tuple[str, ...]
    blocks: tuple[Block, ...]
    line_no: int


@dataclass(frozen=True)
class ScanError:
    line_no: int
    text: str
    reason: str


@dataclass(frozen=True)
class Scan:
    front: FrontMatter
    questions: tuple[Question, ...]
    sets: tuple[QuestionSet, ...]
    errors: tuple[ScanError, ...]
    preserved: tuple[Block, ...] = ()  # `## 보존` 아래의 :::보존 블록(src = 원본 구간 hwpx, 줄 = 읽기용 미리보기)


def _attrs(s: str | None) -> dict:
    out: dict = {}
    for k, v1, v2 in _ATTR_RE.findall(s or ""):
        v = v1 if v1 != "" else v2
        out[k] = split_pipes(v) if k == "머리" else v  # 수식 `$…$` 안의 `|`로는 나누지 않는다
    return out


def _한자리(v: str) -> str:
    """'20' → '20.0', '3.5' → '3.5', '3.25' → '3.25' — 정수만 소수 1자리로 채운다."""
    return f"{v}.0" if "." not in v else v


class _Buf:
    def __init__(self, number: str, m: re.Match, line_no: int, set_rng=None):
        self.number = number
        p1, p2 = m.group("p1") or m.group("p3"), m.group("p2")
        self.points = float(p1) if p1 else (float(p2) if p2 else None)
        self.points_raw = f"[{_한자리(p1)}점]" if p1 else (f"({p2}점)" if p2 else None)
        self.override, self.brk, self.bad = None, None, []
        self.points_line = False
        for opt in re.findall(r"\{([^{}]*)\}", m.group("opts") or ""):
            opt = opt.strip()
            ov = _지시_답항.match(opt)
            if ov and self.override is None:
                self.override = ov.group(1)
            elif opt in 나눔_지시 and self.brk is None:
                self.brk = 나눔_지시[opt]
            elif opt == "배점=줄바꿈" and not self.points_line:
                self.points_line = True
            else:
                self.bad.append(opt)
        self.line_no = line_no
        self.set_rng = set_rng
        self.stem: list[str] = []  # 발문 문단들 — 이어 쓴 줄은 한 문단, 빈 줄은 새 문단(10-01 결정)
        self.stem_open = False     # 마지막 발문 문단에 다음 줄을 이을 수 있는가(빈 줄을 만나면 닫힌다)
        self.blocks: list[Block] = []
        self.choices: list[Choice] = []

    def freeze(self) -> Question:
        return Question(self.number, self.points, self.points_raw, self.override, tuple(self.stem),
                        tuple(self.blocks), tuple(self.choices), self.line_no, self.set_rng, self.brk, self.points_line)


_개체 = re.compile(r"&(?:lt|gt|amp|quot|apos|nbsp|#\d+|#[xX][0-9a-fA-F]+);")


def _풀기(lines: list[str]) -> list[str]:
    """마크다운처럼 `&lt;`·`&gt;`·`&amp;`·`&#9312;` 같은 HTML 문자 표기를 글자로 푼다 — 코드 블록(```) 안은 그대로.
    원고를 웹 편집기나 AI 채팅에서 옮겨 오면 `<보기>`가 `&lt;보기&gt;`로 오는 일이 흔하다."""
    out, code = [], False
    for ln in lines:
        if CODE_FENCE_RE.match(ln.strip()):
            code = not code
        elif not code and "&" in ln:
            ln = _개체.sub(lambda m: html.unescape(m.group(0)).replace("\xa0", " "), ln)
        out.append(ln)
    return out


def scan_markdown(md: str, front_schema: dict | None = None) -> Scan:
    """front_schema = 킷 front_matter(필수·선택 키) — 없으면 기본 필수만."""
    front, body = parse_front_matter(md, front_schema)
    lines = _풀기(body.splitlines())
    offset = len(md.splitlines()) - len(lines)  # front-matter가 차지한 줄 수 → 오류 줄 번호는 원문 기준
    errors: list[ScanError] = []
    questions: list[Question] = []
    sets: list[QuestionSet] = []
    cur: _Buf | None = None
    set_open: dict | None = None  # {"rng","passage","blocks","line_no"}
    fence: dict | None = None    # {"kind","attrs","lines","line_no"}
    table: list[str] | None = None
    table_line = 0

    def err(i: int, text: str, reason: str) -> None:
        errors.append(ScanError(i + offset + 1, text, reason))

    def target_blocks() -> list[Block] | None:
        if cur is not None:
            return cur.blocks
        if set_open is not None:
            return set_open["blocks"]
        return None

    def flush_table() -> None:
        nonlocal table
        if table:
            tb = target_blocks()
            if tb is not None:
                tb.append(Block("표", tuple(table), {}, table_line))
            else:
                errors.append(ScanError(table_line, table[0], "문항 앞에 표가 있다"))
        table = None

    def flush_q() -> None:
        nonlocal cur
        if cur is not None:
            questions.append(cur.freeze())
            cur = None

    def flush_set() -> None:
        nonlocal set_open
        if set_open is not None:
            sets.append(QuestionSet(set_open["rng"], tuple(set_open["passage"]), tuple(set_open["blocks"]), set_open["line_no"]))
            set_open = None

    code: dict | None = None  # 문항·세트 블록인 ``` 코드 블록 {"lines","lang","line_no"}
    preserved: list[Block] = []
    in_preserve = False  # `## 보존` 아래 — :::보존 블록만 둔다
    for i, raw in enumerate(lines):
        line = raw.rstrip()
        if code is not None:  # 코드 안의 줄은 그대로(앞 공백·빈 줄 포함) — 다른 문법으로 읽지 않는다
            if CODE_FENCE_RE.match(line.strip()) and not line.strip()[3:]:
                tb = target_blocks()
                if tb is not None:
                    tb.append(Block("코드", tuple(code["lines"]), {"lang": code["lang"]}, code["line_no"]))
                code = None
            else:
                code["lines"].append(line)
            continue
        if fence is not None:
            if fence.get("in_code"):  # :::자료 안의 ``` — 빈 줄까지 그대로 싣는다(여는·닫는 줄도 싣어 compose가 가른다)
                fence["lines"].append(line)
                fence["line_nos"].append(i + offset + 1)
                if line.strip() == "```":
                    fence["in_code"] = False
                continue
            if CODE_FENCE_RE.match(line.strip()):
                fence["lines"].append(line)
                fence["line_nos"].append(i + offset + 1)
                fence["in_code"] = True
                continue
            if FENCE_CLOSE_RE.match(line):
                kind = fence["kind"]
                if kind == "답항표":
                    for ln, lno in zip(fence["lines"], fence["line_nos"]):
                        m = CHOICE_RE.match(ln.strip())
                        if m and cur is not None:
                            cur.choices.append(Choice(m.group("mark"), m.group("t").strip(), m.group("star") == "*", lno))
                if kind == "보존":
                    preserved.append(Block(kind, tuple(fence["lines"]), fence["attrs"], fence["line_no"]))
                else:
                    tb = target_blocks()
                    if tb is not None:
                        tb.append(Block(kind, tuple(fence["lines"]), fence["attrs"], fence["line_no"]))
                fence = None
            elif line.strip():
                fence["lines"].append(line)
                fence["line_nos"].append(i + offset + 1)
            continue
        m = CODE_FENCE_RE.match(line.strip())
        if m:
            flush_table()
            if cur is None and set_open is None:
                err(i, line, "문항 앞에 코드 블록이 있다")
            code = {"lines": [], "lang": m.group("lang"), "line_no": i + offset + 1}
            continue
        if not line.strip():
            flush_table()
            if cur is not None:
                cur.stem_open = False
            continue
        if TABLE_ROW_RE.match(line):
            if table is None:
                table, table_line = [], i + offset + 1
            table.append(line)
            continue
        flush_table()
        if PRESERVE_RE.match(line):
            flush_q(); flush_set()
            in_preserve = True
            continue
        if in_preserve:
            m = FENCE_OPEN_RE.match(line)
            if m and m.group("name") == "보존":
                attrs = _attrs(m.group("attrs"))
                if not attrs.get("src"):
                    err(i, line, ":::보존에 src(원본 구간 hwpx)가 없다")
                fence = {"kind": "보존", "attrs": attrs, "lines": [], "line_nos": [], "line_no": i + offset + 1}
            else:
                err(i, line, "`## 보존` 아래에는 :::보존 블록만 둔다(문항은 그 앞에)")
            continue
        m = SET_RE.match(line)
        if m:
            flush_q(); flush_set()
            set_open = {"rng": (m.group("a"), m.group("b")), "passage": [], "blocks": [], "line_no": i + offset + 1}
            continue
        m = MEMBER_RE.match(line)
        if m:
            if set_open is None:
                err(i, line, "'### N.' 문항이 세트 밖에 있다")
                continue
            flush_q()
            cur = _Buf(m.group("n"), m, i + offset + 1, set_open["rng"])
            for opt in cur.bad:
                err(i, line, f"모르는 문항 지시 {{{opt}}}(겹친 지시 포함) — {{답항=N행}} · {{단나눔}} · {{쪽나눔}} · {{배점=줄바꿈}}")
            continue
        m = Q_RE.match(line)
        if m:
            flush_q(); flush_set()
            cur = _Buf(m.group("n"), m, i + offset + 1)
            for opt in cur.bad:
                err(i, line, f"모르는 문항 지시 {{{opt}}}(겹친 지시 포함) — {{답항=N행}} · {{단나눔}} · {{쪽나눔}} · {{배점=줄바꿈}}")
            continue
        m = FENCE_OPEN_RE.match(line)
        if m:
            name = m.group("name")
            if name not in 펜스_이름:
                err(i, line, f"모르는 펜스 이름: {name}")
            elif name == "보존":
                err(i, line, ":::보존은 `## 보존` 아래에만 둔다")
            if cur is None and set_open is None:
                err(i, line, "문항 앞에 펜스가 있다")
            fence = {"kind": name, "attrs": _attrs(m.group("attrs")), "lines": [], "line_nos": [], "line_no": i + offset + 1}
            continue
        m = IMG_RE.match(line)
        if m:
            tb = target_blocks()
            if tb is None:
                err(i, line, "문항 앞에 그림이 있다")
            else:
                tb.append(Block("그림", (line,), img_attrs(m), i + offset + 1))
            continue
        m = CHOICE_RE.match(line)
        if m:
            if cur is None:
                err(i, line, "문항 밖의 답지")
            else:
                cur.choices.append(Choice(m.group("mark"), m.group("t").strip(), m.group("star") == "*", i + offset + 1))
            continue
        if cur is not None:
            if cur.choices:
                err(i, line, "답지 뒤에 본문 줄이 있다")
            elif cur.blocks:
                # 블록 뒤 본문 줄 = 발문 이음 줄(Block '주') — 〈보기〉 뒤 참고 줄("※ 단, …", 09-29 결정)과, 그림·표·자료 뒤에
                # 이어지는 발문(10-01 결정, 수학 "그림과 같이 … → 그림 → …의 값은?"). 블록 바로 아래·답지 앞, 줄마다 한 문단
                last = cur.blocks[-1]
                if last.kind == "주":
                    cur.blocks[-1] = Block("주", last.lines + (line.strip(),), {}, last.line_no)
                else:
                    cur.blocks.append(Block("주", (line.strip(),), {}, i + offset + 1))
            elif cur.stem_open:
                cur.stem[-1] += " " + line.strip()  # 이어 쓴 줄 = 같은 문단
            else:
                cur.stem.append(line.strip())
                cur.stem_open = True
        elif set_open is not None:
            set_open["passage"].append(line.strip())
        else:
            err(i, line, "문항 앞에 본문이 있다")
    if fence is not None:
        err(len(lines) - 1, "", f"닫히지 않은 펜스: {fence['kind']}")
    if code is not None:
        err(code["line_no"] - offset - 1, "```", "닫히지 않은 코드 블록")
    flush_table(); flush_q(); flush_set()
    return Scan(front, tuple(questions), tuple(sets), tuple(errors), tuple(preserved))
