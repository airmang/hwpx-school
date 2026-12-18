"""전년도 문서 갱신 — 작년 한/글 문서(.hwp/.hwpx)를 올해 것으로 고친다.

1. ``survey``  : 문서를 읽고 **바꿀 목록 초안**을 짠다 — 학년도, 날짜(작년과 같은 주·같은 요일), 해만 적힌 말,
   관련 공문 번호. 올해 공휴일에 걸리는 날짜를 표시하고, 사람 이름·회차처럼 선생님만 아는 것은 `물어볼것`으로 둔다.
   내용(새 활동, 예산, 담당자)은 짓지 않는다 — 선생님이 표를 보고 고치거나 더한다.
2. ``renew``   : 확인받은 목록대로 본문·표·글상자·머리말까지 바꾸고(한/글 "모두 바꾸기"처럼), 요일을 달력으로 맞추고,
   예산표의 금액·합계를 산출 근거로 다시 계산해 고친다. 그 뒤 다시 읽어 남은 작년 해·옛 값·글이 길어져 줄이 는
   표 칸을 보고하고, 바뀐 곳에 형광펜을 칠한 **확인본**을 따로 만든다(제출본에는 형광펜이 없다).

    규칙 = {"바꾸기": [{"찾기": "2026학년도", "바꿀글": "2027학년도"},
                     {"찾기": "2026\\.\\s*3\\.\\s*2\\.", "바꿀글": "2027. 3. 2.", "정규식": true}],
           "옛값": ["김○○"],        # 다 바꾼 뒤에도 남아 있으면 알릴 글
           "그대로": ["2025. 12. 개정"],  # 작년 해가 남아도 되는 말(근거 법령 등) — 남은 해 검사에서 뺀다
           "기준해": 2027, "요일": "맞춤", "예산": "맞춤", "확인본": true}
"""

from __future__ import annotations

import ast
import datetime as dt
import json
import operator
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import open_form
from .alias import ALIAS, NOT_ALIAS_NO, without

WEEKDAYS = "월화수목금토일"
# 2027. 3. 15.(월) · 2027.3.15(월) · 2027년 3월 15일(월요일) · 해 없는 3. 25.(목) · 3월 25일(목)
DATE_WITH_DAY = re.compile(
    r"(?<![\d.])(?:(?P<y>\d{4})\s*(?:\.|년)\s*)?(?P<m>\d{1,2})\s*(?:\.|월)\s*(?P<d>\d{1,2})\s*(?:\.|일)?\s*"
    r"\(\s*(?P<w>[월화수목금토일])(?:요일)?\s*\)")
# 해가 있는 날짜(요일은 있어도 없어도) 또는 해 없이 요일이 붙은 날짜. 해 없고 요일도 없는 "3. 9."는 번호와 헷갈려 잡지 않는다.
DATE_ANY = re.compile(
    r"(?<![\d.])(?:(?P<y>(?:19|20)\d{2})\s*(?P<ys>\.|년)\s*)?(?P<m>1[0-2]|0?[1-9])\s*(?P<ms>\.|월)\s*"
    r"(?P<d>3[01]|[12]\d|0?[1-9])\s*(?P<ds>\.|일)?(?:\s*\(\s*(?P<w>[월화수목금토일])(?P<wy>요일)?\s*\))?(?![\d])")
# 2026. 3. (달까지만) · 2026년 3월 (일 없이)
MONTH_ONLY = re.compile(r"(?<![\d.])(?P<y>(?:19|20)\d{2})(?P<sep>\.\s*|년\s*)(?P<m>1[0-2]|0?[1-9])(?P<ms>\.|월)(?!\s*\d)")
YEAR_ONLY = re.compile(r"(?<![\d.])(?P<y>(?:19|20)\d{2})년(?!\s*\d)")
SCHOOL_YEAR = re.compile(r"(?<!\d)(?P<y>(?:19|20)\d{2})\s*학년도")
DOC_NO = re.compile(r"(?P<who>[가-힣A-Za-z]{2,}(?:과|부|팀|실|교|원|청|센터)?)-(?P<no>\d{2,6})")
ROUND = re.compile(r"제\s*(?P<n>\d{1,3})\s*회")
NTH_YEAR = re.compile(r"(?P<n>\d{1,2})\s*년\s*차")
PERSON = re.compile(r"(?P<role>교장|교감|행정실장|(?:\d학년)?[가-힣]{0,4}부장|담당|담임|팀장)\s+(?P<name>" + ALIAS + r"|[가-힣○]{2,4}(?![가-힣]))")
ROLE_WORDS = {"교장", "교감", "부장", "담당", "담임", "교사", "위원", "위원장", "부위원장", "팀장", "실장", "주무관"}
ADD = ""  # 바꾸는 동안 잠시 쓰는 표(글에 나올 일이 없는 사용자 영역 글자)
END = ""


def _snippet(text: str, start: int, end: int, pad: int = 18) -> str:
    return text[max(0, start - pad):end + pad].replace("\n", " ").replace("\t", " ").strip()


@lru_cache(maxsize=1)
def holidays() -> dict[str, str]:
    """대한민국 공휴일·대체공휴일 {"2027-02-09": "설날 대체 휴일"} — form_kit/공휴일.json(scripts/공휴일_받기.py)."""
    data = json.loads((Path(__file__).with_name("공휴일.json")).read_text(encoding="utf-8"))
    return dict(data["날"])


def day_note(day: dt.date, extra: dict[str, str] | None = None) -> str | None:
    """그날이 쉬는 날이면 까닭 — 공휴일, 학교가 알려 준 재량휴업일 등, 토·일."""
    key = day.isoformat()
    if extra and key in extra:
        return extra[key]
    if key in holidays():
        return holidays()[key]
    if day.weekday() >= 5:
        return WEEKDAYS[day.weekday()] + "요일"
    return None


def weekday_mismatches(text: str, year: int | None = None) -> list[dict[str, Any]]:
    """날짜와 괄호 속 요일이 맞지 않는 곳 — 해를 바꾸면 요일이 하루~이틀 밀린다.

    해 없는 날짜(일정표의 '3. 25.(목)')는 바로 앞에 나온 해 있는 날짜의 해로 본다. 앞 날짜보다 달이 작아지면
    (12월 다음 1월) 다음 해로 넘긴다. 앞에 해 있는 날짜가 없으면 *year*(없으면 문서에 가장 많이 나온 해)로 본다.
    """
    if year is None:
        years = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", text)
        year = int(max(set(years), key=years.count)) if years else None
    out = []
    cur_year, cur_month = year, 0
    for m in DATE_WITH_DAY.finditer(text):
        month, day_no = int(m["m"]), int(m["d"])
        if m["y"]:
            cur_year, cur_month = int(m["y"]), month
            y = cur_year
        else:
            if cur_year is None:
                continue
            if cur_month and month < cur_month:
                cur_year += 1
            cur_month = month
            y = cur_year
        try:
            day = dt.date(y, month, day_no)
        except ValueError:
            out.append({"글": m.group(0), "까닭": "없는 날짜", "앞뒤": _snippet(text, m.start(), m.end())})
            continue
        right = WEEKDAYS[day.weekday()]
        if right != m["w"]:
            at = m.start("w") - m.start()
            out.append({"글": m.group(0), "까닭": f"{right}요일이어야 함", "맞는요일": right,
                        "고친글": m.group(0)[:at] + right + m.group(0)[at + 1:],
                        "해": str(y) + ("" if m["y"] else "(앞 날짜로 짐작)"),
                        "앞뒤": _snippet(text, m.start(), m.end())})
    return out


def leftovers(text: str, olds: list[str]) -> list[dict[str, Any]]:
    out = []
    for old in olds:
        hits = [m for m in re.finditer(re.escape(old), text)]
        if hits:
            out.append({"글": old, "개수": len(hits), "앞뒤": [_snippet(text, m.start(), m.end()) for m in hits[:5]]})
    return out


def old_years_left(text: str, old_year: int, keep: list[str]) -> list[dict[str, Any]]:
    """바꾼 뒤에도 남은 작년 해(2026학년도·2026. 3.·2026년). *keep*에 든 말 안의 해는 일부러 둔 것으로 본다."""
    masked = text
    for k in keep:
        if k:
            masked = masked.replace(k, "⁣" * len(k))
    pat = re.compile(rf"(?<![\d.]){old_year}(?:\s*학년도|\s*\.\s*\d{{1,2}}\.?|년)")
    hits = list(pat.finditer(masked))
    seen: dict[str, dict[str, Any]] = {}
    for m in hits:
        word = text[m.start():m.end()]
        e = seen.setdefault(word, {"글": word, "개수": 0, "앞뒤": []})
        e["개수"] += 1
        if len(e["앞뒤"]) < 3:
            e["앞뒤"].append(_snippet(text, m.start(), m.end()))
    return list(seen.values())


# ── 바꿀 목록 초안 ─────────────────────────────────────────────────────────

def _shift(day: dt.date, years: int) -> dt.date:
    """작년과 같은 주, 같은 요일 — 52주(364일)씩 옮기고, 해가 맞지 않으면 한 주 더."""
    new = day + dt.timedelta(days=364 * years)
    target = day.year + years
    while new.year < target:
        new += dt.timedelta(days=7)
    while new.year > target:
        new -= dt.timedelta(days=7)
    return new


def _same_date(day: dt.date, years: int) -> dt.date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 2월 29일
        return day.replace(year=day.year + years, day=28)


def _write_date(m: re.Match, new: dt.date, with_year: bool) -> str:
    """찾은 날짜의 꼴(마침표·년월일·띄어쓰기·요일 꼴)을 지키며 새 날짜로 쓴다."""
    g = m.group(0)
    out = g
    spans = [("d", str(new.day)), ("m", str(new.month))]
    if with_year:
        spans.append(("y", str(new.year)))
    if m["w"]:
        spans.insert(0, ("w", WEEKDAYS[new.weekday()]))
    # 뒤에서부터 바꿔야 앞 자리가 밀리지 않는다.
    for name, value in sorted(spans, key=lambda s: m.start(s[0]), reverse=True):
        a, b = m.start(name) - m.start(), m.end(name) - m.start()
        old = out[a:b]
        if name in ("m", "d") and len(old) == 2 and old.startswith("0"):
            value = value.zfill(2)
        out = out[:a] + value + out[b:]
    return out


def _blank_day(m: re.Match, new: dt.date, with_year: bool) -> str:
    """해·달은 새로, 일과 요일은 ○ — '2027. 3. ○.(○)'."""
    g = m.group(0)
    out = g
    spans = [("d", "○"), ("m", str(new.month))] + ([("y", str(new.year))] if with_year else [])
    if m["w"]:
        spans.append(("w", "○"))
    for name, value in sorted(spans, key=lambda x: m.start(x[0]), reverse=True):
        a, b = m.start(name) - m.start(), m.end(name) - m.start()
        out = out[:a] + value + out[b:]
    return out


def _main_year(text: str) -> int | None:
    sy = Counter(int(m["y"]) for m in SCHOOL_YEAR.finditer(text))
    if sy:
        return sy.most_common(1)[0][0]
    ys = Counter(int(m["y"]) for m in DATE_ANY.finditer(text) if m["y"])
    return ys.most_common(1)[0][0] if ys else None


def propose(src: str | Path, year: int | None = None, off_days: dict[str, str] | None = None) -> dict[str, Any]:
    """작년 문서에서 기계로 바꿀 수 있는 것만 골라 바꿀 목록 초안을 짠다(날짜를 짓지 않고 작년 날짜를 옮긴다).

    *year*: 올해(새 문서)의 학년도. 없으면 문서의 학년도 + 1. *off_days*: 학사일정의 재량휴업일 {"2027-05-04": "재량휴업일"}.
    """
    text = open_form(src).text.plain(include_tables=True)
    old = _main_year(text)
    if old is None:
        return {"ok": False, "까닭": "문서에서 해(2026학년도, 2026. 3. 2. 같은 것)를 찾지 못했습니다.", "글": text}
    new = int(year) if year else old + 1
    gap = new - old
    items: dict[str, dict[str, Any]] = {}
    keep: list[dict[str, str]] = []
    ask: list[dict[str, Any]] = []

    def add(find: str, repl: str, kind: str, at: int, note: str | None = None) -> None:
        if find == repl:
            return
        it = items.get(find)
        if it is None:
            items[find] = {"찾기": find, "바꿀글": repl, "종류": kind, "곳": 1, "앞뒤": _snippet(text, at, at + len(find))}
            if note:
                items[find]["확인"] = note
        else:
            it["곳"] += 1

    # 학년도
    for m in SCHOOL_YEAR.finditer(text):
        y = int(m["y"])
        word = m.group(0)
        if y == old:
            add(word, word.replace(str(old), str(new)), "학년도", m.start())
        elif y == old - 1 and gap == 1:
            add(word, word.replace(str(y), str(old)), "전년도", m.start(),
                "작년(전년도) 결과를 가리키는 말입니다. 그 아래 숫자·내용도 작년 결과로 바꿔야 합니다.")

    # 관련 공문(교무기획부-1234, 2026. 2. 20.) — 올해 번호와 날짜는 알 수 없다.
    cited: set[int] = set()
    for m in DOC_NO.finditer(text):
        tail = text[m.end():m.end() + 20]
        d = DATE_ANY.match(tail.lstrip(", "), 0)
        if d and d["y"] and int(d["y"]) == old:
            add(m.group(0), f"{m['who']}-○○○○", "관련 공문", m.start(),
                "올해 관련 공문 번호와 날짜를 알려 주세요. 모르면 ○○로 둡니다.")
            off = m.end() + (len(tail) - len(tail.lstrip(", ")))
            cited.add(off)
            add(d.group(0), f"{new}. ○. ○.", "관련 공문", off)

    # 날짜 — 해 있는 날짜는 그 해로, 해 없이 요일 붙은 날짜는 앞 날짜의 해로 본다.
    cur_year, cur_month = None, 0
    for m in DATE_ANY.finditer(text):
        month, day_no = int(m["m"]), int(m["d"])
        if m["y"]:
            if not m["ds"] and not m["w"] and m["ys"] == ".":
                continue  # "2026. 3" 처럼 일 자리가 없는 꼴은 아래 달까지만에서 본다
            cur_year, cur_month = int(m["y"]), month
            y = cur_year
        else:
            if not m["w"] or not m["ds"]:
                continue
            y = cur_year if cur_year is not None else old
            if cur_month and month < cur_month:
                y += 1
                cur_year = y
            cur_month = month
        if m.start() in cited:
            continue
        try:
            day = dt.date(y, month, day_no)
        except ValueError:
            continue
        if y < old or y > old + 1:
            if m["y"]:
                keep.append({"글": m.group(0), "까닭": f"{y}년 날짜 — 작년을 가리키는 말(근거 법령·지난 결과)이면 그대로 둡니다."})
            continue
        if m["w"]:
            moved = _shift(day, gap)
            note = None
        else:
            moved = _same_date(day, gap)
            note = "요일이 없는 날짜라 달·일은 그대로 두고 해만 바꿨습니다."
        rest = day_note(moved, off_days)
        written = _write_date(m, moved, bool(m["y"]))
        if rest:
            # 쉬는 날에 걸린 날짜는 규칙에 넣지 않고 자리(○)로 둔다 — 선생님이 날짜를 정해 주면 바꿀글을 고친다.
            note = (note + " " if note else "") + (f"작년과 같은 주로 옮기면 {written}인데 올해 {moved.month}. {moved.day}.은 "
                                                   f"{rest}입니다. 다른 날을 알려 주세요(그때까지 ○로 둡니다).")
            written = _blank_day(m, moved, bool(m["y"]))
        add(m.group(0), written, "날짜", m.start(), note)

    # 달까지만(2026. 3.) · 해만(2026년)
    for m in MONTH_ONLY.finditer(text):
        if int(m["y"]) == old:
            add(m.group(0), str(new) + m.group(0)[4:], "해", m.start())
        elif int(m["y"]) < old:
            keep.append({"글": m.group(0), "까닭": f"{m['y']}년 — 작년을 가리키는 말(근거 법령·지난 결과)이면 그대로 둡니다."})
    for m in YEAR_ONLY.finditer(text):
        if int(m["y"]) == old:
            add(m.group(0), f"{new}년", "해", m.start())

    # 선생님만 아는 것 — 목록에는 넣지 않고 묻는다.
    people = sorted({f"{m['role']} {m['name']}" for m in PERSON.finditer(text) if m["name"] not in ROLE_WORDS})
    if people:
        ask.append({"무엇": "사람", "글": people, "물음": "올해 바뀐 분이 있으면 알려 주세요(전보·업무 분장)."})
    rounds = sorted({m.group(0) for m in ROUND.finditer(text)} | {m.group(0) for m in NTH_YEAR.finditer(text)})
    if rounds:
        ask.append({"무엇": "회차", "글": rounds, "물음": "해마다 하나씩 느는 회차(제12회, 3년 차)이면 올려 드릴까요?"})
    if re.search(r"금액|예산|산출", text):
        ask.append({"무엇": "예산", "물음": "올해 예산(단가·인원·총액)이 달라졌으면 알려 주세요. 금액과 합계는 산출 근거로 다시 계산합니다."})
    if re.search(r"결과|실적|성과|반성|개선", text):
        ask.append({"무엇": "작년 결과", "물음": "작년 결과보고서가 있으면 주세요. 참여 인원·만족도·개선점을 옮겨 적습니다."})

    rows = sorted(items.values(), key=lambda it: -len(it["찾기"]))
    rules = {"바꾸기": [{"찾기": it["찾기"], "바꿀글": it["바꿀글"]} for it in rows],
             "그대로": [k["글"] for k in keep], "기준해": new, "작년": old,
             "요일": "맞춤", "예산": "맞춤", "확인본": True}
    order = {"학년도": 0, "전년도": 1, "날짜": 2, "해": 3, "관련 공문": 4}
    table = sorted(items.values(), key=lambda it: (order.get(it["종류"], 9), text.find(it["찾기"])))
    return {"ok": True, "작년": old, "올해": new, "바꿀목록": table, "그대로둠": keep, "물어볼것": ask,
            "규칙": rules, "보일표": _table(table)}


def _table(rows: list[dict[str, Any]]) -> str:
    lines = ["| 작년 | 올해 | 곳 | 확인 |", "|---|---|---|---|"]
    for it in rows:
        lines.append(f"| {it['찾기']} | {it['바꿀글']} | {it['곳']} | {it.get('확인', '')} |")
    return "\n".join(lines)


# ── 예산표: 산출 근거로 금액·합계 다시 계산 ───────────────────────────────

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def _calc(basis: str) -> int | None:
    """'4,000원 × 150명 × 2회' → 1200000. 곱셈·덧셈 기호가 없거나 숫자가 아닌 것이 섞이면(○○원) None."""
    basis = without(re.sub(r"\([^)]*[가-힣][^)]*\)", "", basis))  # (식비) 같은 풀이 괄호와 가명(번호·글자를 셈에 넣지 않게)
    if "○" in basis or not re.search(r"[×xX*✕]|\+", basis):
        return None
    s = re.sub(r"(?<=\d),(?=\d{3})", "", basis)
    s = re.sub(r"[×xX✕]", "*", s)
    s = re.sub(r"[^\d.+\-*/()]", " ", s)
    s = re.sub(r"(?<=\d)\s+(?=\d)", "*", s.strip())
    try:
        tree = ast.parse(s, mode="eval")
    except SyntaxError:
        return None

    def ev(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        raise ValueError

    try:
        v = ev(tree)
    except (ValueError, ZeroDivisionError):
        return None
    return int(round(v))


def _money(s: str) -> int | None:
    t = s.replace(",", "").replace("원", "").strip()
    return int(t) if re.fullmatch(r"\d+", t) else None


def _money_text(n: int, like: str) -> str:
    """적힌 금액의 꼴(쉼표·'원')을 따라 쓴다. 빈칸이었으면 쉼표를 넣는다."""
    digits = re.sub(r"\D", "", like)
    out = f"{n:,}" if "," in like or not digits else str(n)
    return out + ("원" if like.strip().endswith("원") else "")


def _set_cell(cell: Any, old: str, new: str) -> bool:
    for p in cell.paragraphs:
        if old in p.text:
            value = p.text.replace(old, new, 1)
            try:
                p.set_text_preserving_runs(value)
            except Exception:  # noqa: BLE001 — 서식이 섞인 칸은 문단 글을 통째로 쓴다
                p.text = value
            return True
    return False


def budget_tables(doc: Any, fix: bool) -> list[dict[str, Any]]:
    """머리 행에 '금액'과 '산출'(근거·내역)이 있는 표에서 금액 = 산출 근거 계산값, 합계 = 금액의 합을 확인한다."""
    out: list[dict[str, Any]] = []
    for ti, t in enumerate(doc.tables):
        try:
            head = [t.cell(0, c).text.replace(" ", "") for c in range(t.column_count)]
        except Exception:  # noqa: BLE001
            continue
        amt = next((i for i, h in enumerate(head) if "금액" in h or h.startswith("예산")), None)
        basis = next((i for i, h in enumerate(head) if "산출" in h or "근거" in h or "내역" in h), None)
        if amt is None or basis is None:
            continue
        scale = 1000 if "천원" in head[amt] else 1
        items: list[int] = []
        total_row: tuple[int, Any, str] | None = None
        for r in range(1, t.row_count):
            first = t.cell(r, 0).text.replace(" ", "")
            cell = t.cell(r, amt)
            if cell.address != (r, amt):
                continue
            shown = cell.text.strip()
            if first in ("합계", "계", "총계", "총액") or first.startswith("합계"):
                total_row = (r, cell, shown)
                continue
            b = t.cell(r, basis).text.strip()
            want = _calc(b)
            have = _money(shown)
            if want is None:
                if have is not None:
                    items.append(have)
                continue
            want = want // scale if scale > 1 and want % scale == 0 else (round(want / scale) if scale > 1 else want)
            if have != want:
                e = {"표": ti, "행": r, "항목": t.cell(r, 0).text.strip(), "산출근거": b, "적힌금액": shown,
                     "계산금액": _money_text(want, shown), "고침": False}
                if fix:
                    if shown:
                        e["고침"] = _set_cell(cell, shown, e["계산금액"])
                    else:
                        try:
                            cell.paragraphs[0].text = e["계산금액"]
                            e["고침"] = True
                        except Exception:  # noqa: BLE001
                            pass
                out.append(e)
                items.append(want)
            elif have is not None:
                items.append(have)
        if total_row and items:
            r, cell, shown = total_row
            total = sum(items)
            if _money(shown) != total:
                e = {"표": ti, "행": r, "항목": "합계", "적힌금액": shown, "계산금액": _money_text(total, shown),
                     "고침": False}
                if fix:
                    e["고침"] = _set_cell(cell, shown, e["계산금액"]) if shown else False
                out.append(e)
    return out


# ── 표 칸 줄 수 ────────────────────────────────────────────────────────────

def _cells(doc: Any):
    for ti, t in enumerate(doc.tables):
        seen = set()
        for r in range(t.row_count):
            for c in range(t.column_count):
                try:
                    cell = t.cell(r, c)
                except Exception:  # noqa: BLE001
                    continue
                if cell.address in seen:
                    continue
                seen.add(cell.address)
                yield ti, cell


def cell_lines(doc: Any) -> dict[tuple[int, tuple[int, int]], tuple[int, str]]:
    """표 칸마다 글이 차지할 줄 수(추정) — python-hwpx form-fit 측정기(hwpx.form_fit). 잴 수 없는 칸은 뺀다."""
    try:
        from dataclasses import replace

        from hwpx.form_fit.measure import measure, resolve_slot_metrics
    except ImportError:  # pragma: no cover — python-hwpx가 바뀌면 줄 검사만 건너뛴다
        return {}
    out = {}
    for ti, cell in _cells(doc):
        try:
            slot = replace(resolve_slot_metrics(cell, doc, max_lines=1), max_lines=100_000)
            lines = 0
            for p in cell.paragraphs:
                for line in (p.text.split("\n") or [""]):
                    lines += max(1, measure(line, slot).lines) if line else 1
        except Exception:  # noqa: BLE001
            continue
        out[(ti, cell.address)] = (lines, cell.text)
    return out


# ── 바꾸기 ─────────────────────────────────────────────────────────────────

def _apply(doc: Any, rules: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """목록을 한꺼번에 바꾼다 — 먼저 찾은 곳을 모두 표로 바꾼 뒤 표를 새 글로 바꿔, 바꾼 글이 다음 줄에 다시
    걸리지 않게 한다('2025학년도→2026학년도'와 '2026학년도→2027학년도'가 함께 있어도 한 번씩만)."""
    done: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    marks: list[tuple[str, str]] = []
    for i, rule in enumerate(rules):
        find, repl = rule.get("찾기", ""), rule.get("바꿀글", "")
        if not find:
            continue
        mark = f"{ADD}{i}{END}"
        try:
            if rule.get("정규식"):
                n = doc.text.replace(find, repl, regex=True, everywhere=True)
            else:
                # 숫자로 시작·끝나는 말은 더 긴 숫자의 한 조각을 바꾸지 않는다('3. 8.(월)'이 '13. 8.'에 걸리지 않게).
                # 가명의 번호([학생1]의 1)와 더 긴 글자 가명(교사A가 교사AA에)도 바꾸지 않는다.
                end = r"(?!\d)" if find[-1].isdigit() else r"(?![A-Za-z])" if find[-1].isascii() and find[-1].isalpha() else ""
                pat = (r"(?<![\d.])" + NOT_ALIAS_NO if find[0].isdigit() else "") + re.escape(find) + end
                n = doc.text.replace(pat, mark, regex=True, everywhere=True)
                if n:
                    marks.append((mark, repl))
        except Exception as e:  # noqa: BLE001 — 잘못된 정규식 등은 그 규칙만 실패로 보고한다
            failed.append({"찾기": find, "까닭": str(e)})
            continue
        done.append({"찾기": find, "바꿀글": repl, "개수": n})
    for mark, repl in marks:
        doc.text.replace(mark, repl, everywhere=True)
    return done, failed


def _fix_weekdays(doc: Any, year: int | None) -> list[dict[str, Any]]:
    fixed = []
    for _ in range(3):  # 고친 뒤 다시 읽어 남은 것이 없을 때까지(보통 한 번)
        bad = [b for b in weekday_mismatches(doc.text.plain(include_tables=True), year) if "고친글" in b]
        if not bad:
            break
        for b in {b["글"]: b for b in bad}.values():
            n = doc.text.replace(r"(?<![\d.])" + re.escape(b["글"]), b["고친글"], regex=True, everywhere=True)
            if n:
                fixed.append({"글": b["글"], "고친글": b["고친글"], "개수": n})
    return fixed


def _highlight(path: Path, out: Path, words: list[str]) -> dict[str, Any]:
    """바뀐 글에 형광펜(한/글 형광펜 그대로)을 칠한 확인본."""
    doc = open_form(path)
    painted, skipped = 0, 0
    for w in sorted({w for w in words if w and w.strip()}, key=len, reverse=True):
        for m in doc.text.find(w):
            try:
                doc.text.highlight(m.paragraph, start=m.start, end=m.end)
            except Exception as e:  # noqa: BLE001
                if "overlap" not in str(e):  # 더 긴 바뀐 글 안에 이미 칠해졌으면 그대로 둔다
                    skipped += 1  # 서식이 다른 글자에 걸치면 칠하지 않는다
                continue
            painted += 1
    doc.save(out)
    return {"확인본": str(out), "칠한곳": painted, "못칠한곳": skipped}


def renew(src: str | Path, rules: dict[str, Any], output: str | Path) -> dict[str, Any]:
    doc = open_form(src)
    year = rules.get("기준해")
    before = cell_lines(doc)
    done, failed = _apply(doc, list(rules.get("바꾸기", [])))
    days = _fix_weekdays(doc, year) if rules.get("요일") == "맞춤" else []
    money = budget_tables(doc, fix=rules.get("예산") == "맞춤")
    after = cell_lines(doc)
    grown = []
    for key, (lines, text) in after.items():
        if key in before and lines > before[key][0]:
            grown.append({"표": key[0], "행": key[1][0], "열": key[1][1], "글": text.replace("\n", " / ")[:60],
                          "줄": f"{before[key][0]}→{lines}"})
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    text = open_form(out).text.plain(include_tables=True)
    old_year = rules.get("작년") or (int(year) - 1 if year else None)
    result: dict[str, Any] = {
        "ok": not failed,
        "output": str(out),
        "바꿈": done,
        "못찾음": [d["찾기"] for d in done if d["개수"] == 0],
        "실패": failed,
        "요일고침": days,
        "예산확인": money,
        "줄늘어난칸": grown,
        "남은옛값": leftovers(text, list(rules.get("옛값", []))),
        "남은작년해": old_years_left(text, int(old_year), [*rules.get("그대로", []), *(d["바꿀글"] for d in done)])
        if old_year else [],
        "요일확인": weekday_mismatches(text, year),
        "visualComplete": None,
    }
    if rules.get("확인본", True):
        words = [d["바꿀글"] for d in done if d["개수"] and not re.search(r"\\\d|\\g<", d["바꿀글"])]
        words += [d["고친글"] for d in days] + [m["계산금액"] for m in money if m["고침"]]
        result.update(_highlight(out, out.with_name(out.stem + "_확인본" + out.suffix), words))
    return result


def survey(src: str | Path, year: int | None = None, off_days: dict[str, str] | None = None) -> dict[str, Any]:
    """바꿀 목록을 짜기 위한 읽기 — 문서 글, 나오는 해(4자리)와 횟수, 날짜·요일 불일치, 바꿀 목록 초안."""
    text = open_form(src).text.plain(include_tables=True)
    years: dict[str, int] = {}
    for m in re.finditer(r"(?<!\d)(19|20)\d{2}(?!\d)", text):
        years[m.group(0)] = years.get(m.group(0), 0) + 1
    draft = propose(src, year, off_days)
    return {"ok": True, "해": dict(sorted(years.items())), "요일확인": weekday_mismatches(text),
            "초안": {k: v for k, v in draft.items() if k != "글"}, "글": text}
