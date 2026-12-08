"""에듀파인 기안 본문 — 공문서 작성 규칙대로 맞춘 붙여 넣을 글(.txt)과 같은 글의 한/글 파일(.hwpx).

규칙(행정업무의 운영 및 혁신에 관한 규정 시행규칙 제2조, 행정업무운영 편람):
- 항목 기호는 1. → 가. → 1) → 가) → (1) → (가) → ① → ㉮ 차례. 한 단계에 항목이 하나뿐이면 기호를 달지 않는다.
- 첫째 항목은 왼쪽 기본선에서 시작하고, 둘째 항목부터는 바로 위 항목보다 2타(한글 한 글자)씩 들여 쓴다. 기호와 내용 사이 1타.
- 붙임: 본문 다음 줄 왼쪽 기본선에 "붙임" 2타 띄우고 이름과 수량. 둘 이상이면 1. 2.로 나누고 이름 줄을 맞춘다.
- 끝 표시: 마지막 글자(붙임이 있으면 붙임 마지막 줄)에서 2타 띄우고 "끝."
- 날짜는 "2027. 4. 15."(연·월·일 글자를 빼고 마침표), 요일은 괄호 "(목)", 시각은 24시각제 쌍점 "14:00",
  금액은 아라비아 숫자 뒤 괄호에 한글 "금113,560원(금일십일만삼천오백육십원)".

글은 바꾸지 않고 꼴만 맞춘다. 날짜·시각·금액은 적힌 값을 표기만 바꾸고, 적힌 요일이 날짜와 맞지 않으면 알린다.
입력(JSON): {"제목": "…", "본문": ["글", {"글": "…", "아래": ["글", …]}, …], "붙임": ["이름 1부", …]}
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from hwpx.document import HwpxDocument

_GA = "가나다라마바사아자차카타파하"
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_CIRCLED_GA = "㉮㉯㉰㉱㉲㉳㉴㉵㉶㉷㉸㉹㉺㉻"
WEEKDAYS = "월화수목금토일"
INDENT = "  "  # 2타


def _ga(i: int) -> str:
    return _GA[i] if i < len(_GA) else _GA[i % len(_GA)] + str(i // len(_GA))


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


def tidy(text: str, notes: list[str]) -> str:
    def date(m: re.Match) -> str:
        y, mo, d, wd = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        try:
            real = WEEKDAYS[dt.date(y, mo, d).weekday()]
        except ValueError:
            notes.append(f"없는 날짜: {m.group(0)}")
            return m.group(0)
        if wd and wd != real:
            notes.append(f"{y}. {mo}. {d}.은 {real}요일인데 ({wd})로 적혀 있습니다 — 그대로 두었습니다.")
        return f"{y}. {mo}. {d}." + (f"({wd})" if wd else "")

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
        n = int(m.group(1).replace(",", ""))
        return f"금{n:,}원(금{won_words(n)}원)"

    text = _DATE.sub(date, text)
    text = _TIME.sub(time, text)
    return _WON.sub(won, text)


# ── 본문 ─────────────────────────────────────────────────────────────────

def _items(items: list[Any], level: int, notes: list[str]) -> list[str]:
    lines: list[str] = []
    one = len(items) == 1
    for i, it in enumerate(items):
        if isinstance(it, str):
            it = {"글": it}
        body = tidy(str(it.get("글", "")).strip(), notes)
        head = INDENT * level + ("" if one else label(level, i) + " ")
        lines.append(head + body)
        if it.get("아래"):
            lines += _items(it["아래"], level + 1, notes)
    return lines


def _attach(names: list[str], notes: list[str]) -> list[str]:
    names = [tidy(n.strip().rstrip("."), notes) + "." for n in names if n.strip()]
    for n in names:
        if not re.search(r"\d+\s*(부|매|권|개|건|장)\.$", n):
            notes.append(f"붙임 '{n}'에 수량(1부 등)이 없습니다.")
    if not names:
        return []
    if len(names) == 1:
        return ["붙임" + INDENT + names[0]]
    pad = " " * 6  # 둘째 줄부터 '붙임'(4타) + 2타 만큼 띄워 번호를 맞춘다
    return [("붙임" + INDENT if i == 0 else pad) + f"{i + 1}. {n}" for i, n in enumerate(names)]


def compose(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    notes: list[str] = []
    lines = _items(data.get("본문", []), 0, notes)
    if not lines:
        return [], ["본문이 비어 있습니다."]
    lines += _attach(data.get("붙임", []), notes)
    lines[-1] = lines[-1].rstrip() + INDENT + "끝."
    if any("○○" in ln for ln in lines):
        notes.append("○○로 남긴 곳이 있습니다 — 기안 전에 채워 주세요.")
    return lines, notes


def build(data_file: str | Path, out_dir: str | Path) -> dict[str, Any]:
    data = json.loads(Path(data_file).read_text(encoding="utf-8"))
    lines, notes = compose(data)
    if not lines:
        return {"ok": False, "까닭": "본문 없음"}
    title = str(data.get("제목", "")).strip()
    stem = "기안_" + (re.sub(r"[\\/:*?\"<>|\s]+", "_", title)[:40] or "본문")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    txt, hwpx = out / f"{stem}.txt", out / f"{stem}.hwpx"
    txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    doc = HwpxDocument.new()
    for ln in lines:
        doc.add_paragraph(ln)
    doc.save(str(hwpx))
    return {"ok": True, "제목": title, "본문": "\n".join(lines), "글파일": str(txt), "한글파일": str(hwpx), "확인할곳": notes}
