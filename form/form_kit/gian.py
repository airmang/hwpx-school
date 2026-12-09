"""에듀파인 기안 공문 — K-에듀파인 기안기에 그대로 붙여 넣을 제목과 본문 글(일반 텍스트, 공백 들여쓰기).

기안기에서 붙여 넣기를 시험한 결과 서식 없는 일반 텍스트(공백 들여쓰기)가 가장 정확했고, 파일 불러오기(ODT)는 기안기가
꺼졌다. 그래서 결과는 파일이 아니라 **글**이다(.txt는 보관용). 수신·경유(두문)와 발신 명의·결재란(결문)은 기안기 서식에
이미 있으므로 넣지 않는다.

규칙(행정업무의 운영 및 혁신에 관한 규정 시행규칙 제2조, 행정업무운영 편람):
- 항목 기호는 1. → 가. → 1) → 가) → (1) → (가) → ① → ㉮ 차례. 가나다는 하 다음 거, 너, 더…로 잇는다.
  한 단계에 항목이 하나뿐이면 기호를 달지 않는다.
- 들여쓰기는 단계마다 반각 공백 2칸(1.=0, 가.=2, 1)=4 …). 탭·전각 공백을 쓰지 않는다. 기호와 내용 사이 1칸.
- 한 항목은 한 줄(줄바꿈은 기안기가 한다), 빈 줄 없음.
- 붙임: 본문 다음 줄에 "붙임" + 공백 2칸 + 이름과 수량. 둘 이상이면 1. 2.로 나누고 둘째 줄부터 공백 6칸.
- 끝 표시: 마지막 글자(붙임이 있으면 붙임 마지막 줄)에서 공백 2칸 띄우고 "끝."
- 날짜는 "2027. 4. 15."(마침표 뒤 한 칸, 앞 0 없음), 요일은 괄호 "(목)", 시각은 24시각제 쌍점 "14:00",
  물결표는 앞뒤를 붙이고, 금액은 "금113,560원(금일십일만삼천오백육십원)".

여기 있는 것:
- compose/build: 구조(JSON) → 규칙대로 맞춘 본문. 글은 바꾸지 않고 꼴만 맞춘다. 적힌 요일이 틀리면 알린다
  ("요일": "맞춤"이면 맞는 요일로 고치고 고친 곳을 알린다 — 작년 공문을 새로 쓸 때).
- check: 다 쓴 본문 글을 검사(기호 차례·들여쓰기 칸 수·붙임·끝·날짜·요일·시각·금액·쌍점·물결표 + 표기규칙.json).
- read: 작년 공문(에듀파인 화면에서 복사한 글, 기안기 'PC저장' 파일 .hwp/.hwpx/.odt/.html, .txt)을 읽어 구조(JSON)로.
입력(JSON): {"제목": "…", "본문": ["글", {"글": "…", "아래": ["글", …]}, …], "붙임": ["이름 1부", …]}
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from hwpx.document import HwpxDocument

_GA = "가나다라마바사아자차카타파하거너더러머버서어저처커터퍼허"
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_CIRCLED_GA = "㉮㉯㉰㉱㉲㉳㉴㉵㉶㉷㉸㉹㉺㉻"
WEEKDAYS = "월화수목금토일"
INDENT = "  "  # 2타


def _ga(i: int) -> str:
    return _GA[i] if i < len(_GA) else f"{i + 1}"


def label(level: int, i: int) -> str:
    """level 0부터, i 0부터."""
    return [
        lambda: f"{i + 1}.", lambda: f"{_ga(i)}.", lambda: f"{i + 1})", lambda: f"{_ga(i)})",
        lambda: f"({i + 1})", lambda: f"({_ga(i)})",
        lambda: _CIRCLED[i] if i < len(_CIRCLED) else f"({i + 1})",
        lambda: _CIRCLED_GA[i] if i < len(_CIRCLED_GA) else f"({_ga(i)})",
    ][min(level, 7)]()


# ── 표기 ─────────────────────────────────────────────────────────────────

_DATE = re.compile(r"(?<!\d)(20\d{2})\s*(?:년\s*|[-./]\s*)(\d{1,2})\s*(?:월\s*|[-./]\s*)(\d{1,2})\s*(?:일|\.)?(?!\d)"
                   r"(?:\s*\(\s*([월화수목금토일])(?:요일)?\s*\))?")
_TIME = re.compile(r"(오전|오후)?\s*(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분)?(?!간|대|각|기|작|행|청|설|도|점|민)")
_WON = re.compile(r"(?<![\d,금])(\d{1,3}(?:,\d{3})+|\d+)\s*원(?!\s*\(\s*금)")

_DIGIT = "영일이삼사오육칠팔구"


def won_words(n: int) -> str:
    """113560 → 일십일만삼천오백육십 (공문 금액 한글 표기는 '일십'처럼 '일'을 붙여 쓴다)."""
    if n == 0:
        return "영"
    out = ""
    for unit, size in (("조", 10**12), ("억", 10**8), ("만", 10**4), ("", 1)):
        part, n = divmod(n, size)
        if not part:
            continue
        s = ""
        for d, u in zip(f"{part:04d}", ("천", "백", "십", "")):
            if d != "0":
                s += _DIGIT[int(d)] + u
        out += s + unit
    return out


def weekday(y: int, m: int, d: int) -> str:
    return WEEKDAYS[dt.date(y, m, d).weekday()]


def amount(n: int) -> str:
    """113560 → 금113,560원(금일십일만삼천오백육십원)"""
    return f"금{n:,}원(금{won_words(n)}원)"


# 물결표 뒤 해 없는 날짜: '~4. 16.(금)' — 앞에 나온 해로 센다
_SHORT = re.compile(r"(~\s*)(\d{1,2})\.\s*(\d{1,2})\.\s*\(\s*([월화수목금토일])\s*\)")


def tidy(text: str, notes: list[str], fix_weekday: bool = False) -> str:
    """날짜·시각·금액·물결표의 꼴을 맞춘다. 요일이 틀리면 알린다(fix_weekday면 고치고 알린다)."""
    last_year: list[int] = []

    def day(y: int, mo: int, d: int, wd: str | None, shown: str) -> str | None:
        try:
            real = weekday(y, mo, d)
        except ValueError:
            notes.append(f"없는 날짜: {shown}")
            return None
        if wd and wd != real:
            if fix_weekday:
                notes.append(f"요일 고침: {shown} → ({real})")
                return real
            notes.append(f"{y}. {mo}. {d}.은 {real}요일인데 ({wd})로 적혀 있습니다 — 그대로 두었습니다.")
        return wd

    def date(m: re.Match) -> str:
        y, mo, d, wd = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        last_year[:] = [y]
        if not 1 <= mo <= 12:
            notes.append(f"없는 날짜: {m.group(0)}")
            return m.group(0)
        wd = day(y, mo, d, wd, m.group(0).strip())
        return f"{y}. {mo}. {d}." + (f"({wd})" if wd else "")

    def short(m: re.Match) -> str:
        if not last_year:
            return m.group(0)
        mo, d = int(m.group(2)), int(m.group(3))
        wd = day(last_year[0], mo, d, m.group(4), m.group(0).lstrip("~ "))
        return f"{m.group(1)}{mo}. {d}." + (f"({wd})" if wd else "")

    def time(m: re.Match) -> str:
        ampm, h, mi = m.group(1), int(m.group(2)), int(m.group(3) or 0)
        if ampm == "오후" and h < 12:
            h += 12
        if ampm == "오전" and h == 12:
            h = 0
        if h > 24 or mi > 59:
            return m.group(0)
        return f"{h:02d}:{mi:02d}"

    def won(m: re.Match) -> str:
        return amount(int(m.group(1).replace(",", "")))

    text = _DATE.sub(date, text)
    text = _SHORT.sub(short, text)
    text = _TIME.sub(time, text)
    text = re.sub(r"\s*~\s*", "~", text)
    return _WON.sub(won, text)


# ── 본문 만들기 ──────────────────────────────────────────────────────────

def _items(items: list[Any], level: int, notes: list[str], fix: bool) -> list[str]:
    lines: list[str] = []
    one = len(items) == 1
    for i, it in enumerate(items):
        if isinstance(it, str):
            it = {"글": it}
        body = tidy(re.sub(r"\s+", " ", str(it.get("글", ""))).strip(), notes, fix)
        head = INDENT * level + ("" if one else label(level, i) + " ")
        lines.append(head + body)
        if it.get("아래"):
            lines += _items(it["아래"], level + 1, notes, fix)
    return lines


def _attach(names: list[str], notes: list[str], fix: bool) -> list[str]:
    names = [tidy(n.strip().rstrip("."), notes, fix) + "." for n in names if n.strip()]
    for n in names:
        if not re.search(r"\d+\s*(부|매|권|개|건|장)\.$", n):
            notes.append(f"붙임 '{n}'에 수량(1부 등)이 없습니다.")
    if not names:
        return []
    if len(names) == 1:
        return ["붙임" + INDENT + names[0]]
    pad = " " * 6  # 둘째 줄부터 '붙임'(4칸) + 2칸 만큼 띄워 번호를 맞춘다
    return [("붙임" + INDENT if i == 0 else pad) + f"{i + 1}. {n}" for i, n in enumerate(names)]


def compose(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    notes: list[str] = []
    fix = data.get("요일") == "맞춤"
    lines = _items(data.get("본문", []), 0, notes, fix)
    if not lines:
        return [], ["본문이 비어 있습니다."]
    lines += _attach(data.get("붙임", []), notes, fix)
    lines[-1] = lines[-1].rstrip() + INDENT + "끝."
    if any("○○" in ln for ln in lines):
        notes.append("○○로 남긴 곳이 있습니다 — 기안 전에 채워 주세요.")
    return lines, notes


def long_lines(lines: list[str], width: int = 70) -> bool:
    """기안기에서 두 줄로 넘어갈 만한 항목이 있는가(한글 2칸·나머지 1칸으로 센 너비)."""
    return any(sum(2 if ord(c) > 0x2E80 else 1 for c in ln) > width for ln in lines)


# ── 검사 ─────────────────────────────────────────────────────────────────

_K = f"[{_GA}]"
_MARK = (rf"\d{{1,2}}\.(?!\s?\d{{1,2}}\.)|{_K}\.|\d{{1,2}}\)|{_K}\)|\(\d{{1,2}}\)|\({_K}\)|[①-⑳]|[㉮-㉻]")
_ITEM = re.compile(rf"^( *)({_MARK}) (\S.*)$")
_ITEM_LOOSE = re.compile(rf"^([ \t\u3000\u00a0]*)({_MARK})[ \t\u3000\u00a0]*(\S.*)$")


def _kind(mark: str) -> int:
    """기호 꼴 → 단계(0부터)."""
    if mark[0] in _CIRCLED:
        return 6
    if mark[0] in _CIRCLED_GA:
        return 7
    num = bool(re.search(r"\d", mark))
    if mark.startswith("("):
        return 4 if num else 5
    if mark.endswith(")"):
        return 2 if num else 3
    return 0 if num else 1


def check(text: str, notation_rules: dict[str, Any] | None = None) -> dict[str, Any]:
    """다 쓴 본문 글을 검사한다. 고치지 않는다. 형식(고쳐야 함)과 표기(표기규칙.json — 고쳐야 함·권함)를 따로 낸다."""
    probs: list[dict[str, Any]] = []

    def add(no: int, msg: str) -> None:
        probs.append({"줄": no, "까닭": msg})

    lines = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n").split("\n")
    if not lines or not lines[0].strip():
        return {"ok": False, "형식": [{"줄": 1, "까닭": "본문이 비어 있습니다."}], "표기": []}

    # 1) 기호·들여쓰기
    att = next((i for i, ln in enumerate(lines) if ln.startswith("붙임")), len(lines))
    rows: list[tuple[int, int, str | None]] = []  # (줄 번호, 단계, 기호)
    for no, line in enumerate(lines[:att], 1):
        if not line.strip():
            add(no, "빈 줄이 있습니다. 빈 줄 없이 이어 씁니다.")
            continue
        if re.search(r"\*\*|^#|`|^\s*[-*•] ", line):
            add(no, "마크다운 기호(**, #, `, - )가 들어 있습니다.")
        if "\t" in line or "\u3000" in line or "\u00a0" in line:
            add(no, "탭이나 전각 공백이 있습니다. 반각 공백만 씁니다.")
        if line != line.rstrip() and not line.endswith("  끝."):
            add(no, "줄 끝에 필요 없는 공백이 있습니다.")
        indent = len(line) - len(line.lstrip(" "))
        if indent % 2:
            add(no, f"들여쓰기가 {indent}칸입니다. 단계마다 2칸이어야 합니다.")
        m = _ITEM.match(line)
        if not m and _ITEM_LOOSE.match(line):
            add(no, "기호 뒤에는 공백 1칸을 둡니다.")
        rows.append((no, indent // 2, m.group(2) if m else None))

    # 같은 부모 아래 형제끼리 묶어 번호를 센다. 형제가 하나뿐이면 기호 없이 써도 된다.
    prev = -1
    stack: list[list[tuple[int, str | None]]] = []
    groups: list[tuple[int, list[tuple[int, str | None]]]] = []
    for no, level, mk in rows:
        if level > prev + 1:
            add(no, f"{prev + 2}단계를 건너뛰었습니다(들여쓰기 {level * 2}칸).")
            level = prev + 1
        while len(stack) > level + 1:
            groups.append((len(stack) - 1, stack.pop()))
        if len(stack) == level + 1:
            stack[level].append((no, mk))
        else:
            stack.append([(no, mk)])
        prev = level
    while stack:
        groups.append((len(stack) - 1, stack.pop()))
    for level, sibs in groups:
        if len(sibs) == 1 and sibs[0][1] is None:
            continue
        for i, (no, mk) in enumerate(sibs):
            want = label(min(level, 7), i)
            if mk is None:
                add(no, f"항목 기호가 없습니다. 이 자리는 '{want}'입니다.")
            elif mk != want:
                add(no, f"기호가 '{mk}'입니다. 이 자리({level + 1}단계 {i + 1}번째, 들여쓰기 {level * 2}칸)는 '{want}'여야 합니다.")

    # 2) 붙임
    tail = [ln for ln in lines[att:] if ln.strip() != "끝."]
    if len(tail) == 1:
        if not re.match(r"^붙임  (?!\d+\. )\S.*\d+\s*(부|매|권|개|건|장)\.(  끝\.)?$", tail[0]):
            add(att + 1, "붙임이 하나면 '붙임  이름 1부.' 꼴입니다(붙임 뒤 공백 2칸, 번호 없음, 수량).")
    elif tail:
        for k, line in enumerate(tail, 1):
            pre = "붙임  " if k == 1 else "      "
            if not re.match(rf"^{re.escape(pre)}{k}\. \S.*\d+\s*(부|매|권|개|건|장)\.(  끝\.)?$", line):
                add(att + k, f"붙임 {k}번째 줄은 '{pre}{k}. 이름 1부.' 꼴입니다"
                             f"({'붙임 뒤 공백 2칸' if k == 1 else '앞에 공백 6칸'}).")

    # 3) 끝 표시
    if not lines[-1].endswith("  끝.") or lines[-1].endswith("   끝."):
        add(len(lines), "마지막 줄 끝에 공백 2칸과 '끝.'이 있어야 합니다.")
    for no, line in enumerate(lines[:-1], 1):
        if re.search(r"\s끝\.$", line):
            add(no, "'끝.'은 마지막 줄에만 씁니다.")

    # 4) 날짜·요일·시각·금액·쌍점·물결표
    year = None
    for no, line in enumerate(lines, 1):
        if re.search(r"\d{4}\s*년\s*\d{1,2}\s*월|(?<!\d)\d{1,2}\s*월\s*\d{1,2}\s*일", line):
            add(no, "날짜는 '2026. 12. 8.'처럼 마침표로 씁니다.")
        if re.search(r"(?<![\d.])\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{4}\.\d", line):
            add(no, "날짜는 '2026. 12. 8.'처럼 마침표 뒤를 한 칸 띄웁니다.")
        if re.search(r"\d{4}\. 0\d\.|\d{4}\. \d{1,2}\. 0\d\.", line):
            add(no, "월·일 앞에 0을 쓰지 않습니다.")
        for m in re.finditer(r"(?:(\d{4})\. )?(\d{1,2})\. (\d{1,2})\.\(([월화수목금토일])\)", line):
            if m[1]:
                year = int(m[1])
            elif year is None or (m.start() and line[m.start() - 1].isdigit()):
                continue
            try:
                real = weekday(year, int(m[2]), int(m[3]))
            except ValueError:
                add(no, f"{year}. {m[2]}. {m[3]}.은 없는 날짜입니다.")
                continue
            if real != m[4]:
                add(no, f"{year}. {int(m[2])}. {int(m[3])}.은 ({m[4]})가 아니라 ({real})입니다.")
        if re.search(r"(오전|오후)\s*\d{1,2}\s*시|\d{1,2}\s*시\s*\d{1,2}\s*분", line):
            add(no, "시각은 '14:30'처럼 24시각제와 쌍점으로 씁니다.")
        for m in re.finditer(r"(?<![\d,(])(금)?(\d{1,3}(?:,\d{3})+|\d{2,})\s*원(\(금([가-힣]+)원\))?", line):
            n = int(m[2].replace(",", ""))
            if not m[3]:
                add(no, f"금액은 '{amount(n)}'처럼 한글을 함께 씁니다.")
            elif m[4] != won_words(n):
                add(no, f"금액 한글이 틀렸습니다: '{m[4]}' → '{won_words(n)}'.")
            elif not m[1]:
                add(no, f"금액 앞에 '금'을 붙입니다: '{amount(n)}'.")
            elif "," not in m[2] and n >= 1000:
                add(no, f"금액에 쉼표를 찍습니다: '{amount(n)}'.")
        for m in re.finditer(r"[ \t]*:[ \t]*", line):
            before = line[m.start() - 1] if m.start() else ""
            after = line[m.end()] if m.end() < len(line) else ""
            if (before.isdigit() or before == "○") and (after.isdigit() or after == "○"):
                continue
            if before and after and m[0] != ": ":
                add(no, "쌍점은 앞말에 붙이고 뒤에 한 칸 띄웁니다(예: '관련: …').")
        if re.search(r"\s~|~\s", line):
            add(no, "물결표(~)는 앞뒤를 붙여 씁니다.")

    probs.sort(key=lambda p: p["줄"])
    words: list[dict[str, Any]] = []
    if notation_rules is not None:
        from .notation import notation

        words = notation([ln.strip() for ln in lines], notation_rules, official=True)
    return {"ok": not probs, "형식": probs, "표기": words}


# ── 작년 공문 읽기 ───────────────────────────────────────────────────────

# 기안기 서식이 이미 가진 두문·결문 줄 — 본문으로 가져오지 않는다
_HEAD = re.compile(r"^(수신|수신자|경유|\(경유\)|참조)\s*[:：]?")
_TITLE = re.compile(r"^제\s*목\s*[:：]?\s*(.*)$")
_FOOT = re.compile(r"^(수신자\s|기안자|검토자|결재권자|협조자|전결|대결|시행\s|접수\s|우\s*\d|우편번호|전화|전송|팩스|"
                   r"홈페이지|/\s*공개|부분공개|비공개|발신|직인생략|관인생략)")


def _text_of(src: Path) -> str:
    suf = src.suffix.lower()
    if suf in (".txt", ".md", ""):
        raw = src.read_bytes()
        for enc in ("utf-8-sig", "cp949"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "replace")
    if suf in (".hwp", ".hwpx"):
        from . import open_form

        doc = open_form(src)
        return "\n".join(p.text or "" for p in doc.paragraphs)
    if suf == ".odt":
        import zipfile
        import xml.etree.ElementTree as ET

        ns = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
        root = ET.fromstring(zipfile.ZipFile(src).read("content.xml"))

        def flat(el) -> str:
            out = el.text or ""
            for ch in el:
                tag = ch.tag
                if tag == ns + "s":
                    out += " " * int(ch.get(ns + "c", "1"))
                elif tag == ns + "tab":
                    out += "\t"
                elif tag == ns + "line-break":
                    out += "\n"
                elif tag not in (ns + "p", ns + "h"):
                    out += flat(ch)
                out += ch.tail or ""
            return out

        return "\n".join(flat(el) for el in root.iter() if el.tag in (ns + "p", ns + "h"))
    if suf in (".html", ".htm", ".mht"):
        import html as h

        raw = src.read_bytes()
        t = raw.decode("utf-8", "ignore") if b"charset=utf-8" in raw.lower() or not raw[:4096].lower().count(b"euc-kr") \
            else raw.decode("cp949", "ignore")
        t = re.sub(r"(?is)<(script|style).*?</\1>", "", t)
        t = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", t)
        return h.unescape(re.sub(r"<[^>]+>", "", t))
    raise ValueError(f"읽을 수 없는 파일 꼴: {suf}")


def parse(text: str) -> dict[str, Any]:
    """붙여 넣은 공문 글 → {"제목", "본문"(항목 나무), "붙임"}. 들여쓰기가 흐트러져도 기호 꼴로 단계를 정한다.
    기호 없는 줄은 앞 항목이 화면에서 줄바뀜된 것으로 보고 이어 붙인다."""
    title = ""
    body: list[dict[str, Any]] = []
    attach: list[str] = []
    path: list[tuple[int, dict[str, Any]]] = []  # (단계, 항목) — 지금 이어 쓰는 곳까지의 길
    in_attach = False
    ended = False
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if ended:
            break
        line = re.sub(r"[\t\u3000\u00a0]", " ", raw).strip()
        if not line:
            continue
        ended = bool(re.search(r"(^|\s)끝\s*\.$", line)) and bool(body or attach)
        line = re.sub(r"(^|\s*)끝\s*\.$", "", line).strip()
        if not line:
            continue
        t = _TITLE.match(line)
        if t and not body:
            title = t.group(1).strip()
            continue
        if _HEAD.match(line) and not body:
            continue
        if _FOOT.match(line) and (body or attach):
            break
        a = re.match(r"^붙\s*임\s*(.*)$", line)
        if a:
            in_attach = True
            line = a.group(1).strip()
            if not line:
                continue
        if in_attach:
            m = re.match(r"^\d+\.\s*(.+)$", line)
            if m:
                attach.append(m.group(1).strip())
            elif attach:
                attach[-1] += " " + line
            else:
                attach.append(line)
            continue
        m = _ITEM_LOOSE.match(line)
        if not m:
            if path:
                path[-1][1]["글"] += " " + line
            else:
                it = {"글": line}
                body.append(it)
                path = [(0, it)]
            continue
        kind = _kind(m.group(2))
        it = {"글": m.group(3).strip()}
        while path and path[-1][0] >= kind:
            path.pop()
        if path:
            path[-1][1].setdefault("아래", []).append(it)
        else:
            body.append(it)
        path.append((kind, it))
    attach = [x.strip().rstrip(".") for x in attach]
    return {"제목": title, "본문": body, "붙임": attach}


def read(src: str | Path | None = None, text: str | None = None) -> dict[str, Any]:
    """작년 공문을 읽어 구조와 바꿀거리(해·날짜·금액)를 낸다 — 무엇으로 바꿀지는 스킬이 선생님께 묻는다."""
    if text is None:
        text = _text_of(Path(src))
    data = parse(text)
    if not data["본문"]:
        return {"ok": False, "까닭": "본문 못 찾음", "글": text[:2000]}
    flat = "\n".join(_walk(data["본문"])) + "\n" + "\n".join(data["붙임"])
    years: dict[str, int] = {}
    for m in re.finditer(r"(?<!\d)(19|20)\d{2}(?!\d)", data["제목"] + "\n" + flat):
        years[m.group(0)] = years.get(m.group(0), 0) + 1
    dates = sorted({m.group(0).strip() for m in _DATE.finditer(flat)} | {m.group(0).lstrip("~ ") for m in _SHORT.finditer(flat)})
    money = sorted({m.group(0) for m in re.finditer(r"(?:금)?\d{1,3}(?:,\d{3})+원|\d{4,}원", flat)})
    return {"ok": True, **data, "바꿀거리": {"해": dict(sorted(years.items())), "날짜": dates, "금액": money}}


def _walk(items: list[Any]) -> list[str]:
    out: list[str] = []
    for it in items:
        it = {"글": it} if isinstance(it, str) else it
        out.append(str(it.get("글", "")))
        out += _walk(it.get("아래", []))
    return out


# ── 만들기 ───────────────────────────────────────────────────────────────

def build(data_file: str | Path, out_dir: str | Path, before: str | Path | None = None,
          notation_rules: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.loads(Path(data_file).read_text(encoding="utf-8"))
    lines, notes = compose(data)
    if not lines:
        return {"ok": False, "까닭": "본문 없음"}
    title = tidy(re.sub(r"\s+", " ", str(data.get("제목", ""))).strip(), [])
    body = "\n".join(lines)
    checked = check(body, notation_rules)
    stem = "기안_" + (re.sub(r"[\\/:*?\"<>|\s]+", "_", title)[:40] or "본문")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    txt = out / f"{stem}.txt"
    txt.write_text(body + "\n", encoding="utf-8")
    res: dict[str, Any] = {"ok": True, "제목": title, "본문": body, "글파일": str(txt), "확인할곳": notes,
                           "검사": checked, "두줄넘는항목": long_lines(lines)}
    if before:
        import difflib

        old = compose(json.loads(Path(before).read_text(encoding="utf-8")))[0]
        old_title = str(json.loads(Path(before).read_text(encoding="utf-8")).get("제목", "")).strip()
        changed = []
        if old_title and old_title != title:
            changed.append({"전": old_title, "후": title, "곳": "제목"})
        sm = difflib.SequenceMatcher(a=old, b=lines, autojunk=False)
        for op, a1, a2, b1, b2 in sm.get_opcodes():
            if op != "equal":
                changed.append({"전": "\n".join(x.strip() for x in old[a1:a2]),
                                "후": "\n".join(x.strip() for x in lines[b1:b2]), "곳": "본문"})
        res["바뀐곳"] = changed
    return res
