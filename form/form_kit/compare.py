"""두 문서 맞춰 보기와 공문 읽기 — 한/글 문서(.hwp/.hwpx)를 **읽기만** 한다. 고치지 않는다.

`compare(가, 나)`: 계획서↔결과보고서, 공문↔붙임처럼 같은 일을 적은 두 문서에서 날짜·인원·금액·이름이 어긋난 곳을 찾는다.
- 같은 이름표(기간·인원·금액, 표의 '강사료 · 금액' 같은 행·열 이름) 아래 값이 서로 다르면 '어긋남'.
- 한쪽 문서에만 나오는 날짜·인원·금액은 '한쪽에만'(살펴볼 곳 — 계획과 결과는 원래 다를 수 있다).
- 이름은 이름 칸(성명·담당자…)과 '홍길동 교사'처럼 직함이 붙은 이름만 본다. 보고에는 가린 이름(김○○)만 쓰고,
  한 글자만 다른 이름은 '오타일 수 있음'으로 알린다.

`gist(공문)`: 공문 요약(무엇을·언제까지·누가)을 스킬이 쓰도록 제목·수신·발신·기한·붙임·본문을 골라 낸다.
기한(날짜 + '까지'·'제출'…)은 기계가 찾아 두어, 요약하는 쪽이 날짜를 지어내지 않게 한다. 개인정보는 가린다.

어떤 이름표를 같은 것으로 볼지(기간=일시=일정, 금액=예산=집행액…)는 킷 데이터(`kits/문서대조/대조규칙.json`)에 있다.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hwpx_automation.office.compliance.pii import detect_pii, mask_value

from . import open_form
from .review import _grid

RULES_FILE = Path(__file__).resolve().parents[1] / "kits" / "문서대조" / "대조규칙.json"
WEEKDAYS = "월화수목금토일"

_FULL = re.compile(r"(?<!\d)(?P<y>20\d{2})\s*(?:\.\s*(?P<m>\d{1,2})\s*\.\s*(?P<d>\d{1,2})(?!\d)\.?"
                   r"|년\s*(?P<m2>\d{1,2})\s*월\s*(?P<d2>\d{1,2})\s*일"
                   r"|[-/](?P<m3>\d{1,2})[-/](?P<d3>\d{1,2})(?!\d))")
# 해 없이 쓴 날짜 '3. 26.'·'3월 26일' — 앞이 숫자·점이면 다른 날짜·숫자의 일부다. 문단 맨 앞 '1. 2.'는 항목 기호라 뺀다.
_SHORT = re.compile(r"(?<![\d.,])(?P<m>\d{1,2})\s*\.\s*(?P<d>\d{1,2})\s*\.(?!\d)|(?<!\d)(?P<m2>\d{1,2})\s*월\s*(?P<d2>\d{1,2})\s*일")
_COUNT = re.compile(r"(?<![\d,.])(\d[\d,]*)\s*명(?!단|칭|의|부|함|시|예)")
_MONEY = re.compile(r"(?<![\d,.])((?:\d[\d,]*(?:\.\d+)?\s*(?:억|천만|백만|만|천)?\s*)+)원")
_MONEY_PART = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(억|천만|백만|만|천)?")
_MULT = {"": 1, "천": 1_000, "만": 10_000, "백만": 1_000_000, "천만": 10_000_000, "억": 100_000_000}
_BARE = re.compile(r"\s*(\d[\d,]*(?:\.\d+)?)\s*")
_MARK = re.compile(r"^[\s□■ㅇ○◦●∘·\-–※▶►◎◇◆❍]*(?:\(?\d+[.)]|\(?[가-하][.)]|\(\d+\)|\([가-하]\))?\s*")
_PAREN = re.compile(r"\([^)]*\)|\[[^]]*\]|<[^>]*>")
KINDS = ("날짜", "인원", "금액")


def load_rules(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or RULES_FILE).read_text(encoding="utf-8"))


@dataclass
class Fact:
    kind: str          # 날짜·인원·금액
    value: Any         # 날짜는 (해|None, 월, 일), 인원·금액은 int
    label: str         # 맞춰 볼 이름표(같은이름표로 묶은 뒤) — 없으면 ""
    shown_label: str   # 문서에 적힌 이름표
    where: str         # '본문' / '2번째 표 3행'
    text: str          # 앞뒤 글


# ── 이름표 ───────────────────────────────────────────────────────────────────

def _squash(s: str) -> str:
    return re.sub(r"\s+", "", _PAREN.sub("", s or ""))


def _canon(part: str, rules: dict[str, Any]) -> str:
    p = _squash(_MARK.sub("", part)).strip(":：·")
    groups = rules["같은이름표"]
    for name, words in groups.items():
        if p in words:
            return name
    for name, words in groups.items():  # '운영 기간', '소요 예산'처럼 끝이 같은 말
        if any(len(w) >= 2 and p.endswith(w) and len(p) - len(w) <= 4 for w in words):
            return name
    return p


def _label(parts: list[str], rules: dict[str, Any]) -> tuple[str, str]:
    shown = [re.sub(r"\s+", " ", _PAREN.sub("", p)).strip() for p in parts if p and p.strip()]
    canon = [c for c in (_canon(p, rules) for p in parts if p and p.strip()) if c]
    return " · ".join(canon), " · ".join(shown)


# ── 값 읽기 ──────────────────────────────────────────────────────────────────

def _money(raw: str) -> int | None:
    total = 0
    for num, unit in _MONEY_PART.findall(raw):
        try:
            total += round(float(num.replace(",", "")) * _MULT[unit or ""])
        except ValueError:
            return None
    return total or None


def _values(text: str, year: int | None, *, money_head: bool = False, count_head: bool = False,
            mult: int = 1, para_start: bool = True) -> tuple[list[tuple[str, Any, int, int]], int | None]:
    """글 하나에서 (종류, 값, 시작, 끝). 해 없는 날짜는 앞에 나온 해로 센다 — 앞에 해가 없으면 해를 비워 둔다(짐작하지 않는다)."""
    out: list[tuple[str, Any, int, int]] = []
    taken: list[tuple[int, int]] = []
    for m in _FULL.finditer(text):
        y = int(m["y"])
        mo, d = int(m["m"] or m["m2"] or m["m3"]), int(m["d"] or m["d2"] or m["d3"])
        if 1 <= mo <= 12 and 1 <= d <= 31:
            out.append(("날짜", (y, mo, d), m.start(), m.end()))
            taken.append((m.start(), m.end()))
            year = y
    lead = _MARK.match(text)
    lead_end = lead.end() if lead and para_start else 0
    for m in _SHORT.finditer(text):
        if any(a <= m.start() < b for a, b in taken) or m.start() < lead_end:
            continue
        mo, d = int(m["m"] or m["m2"]), int(m["d"] or m["d2"])
        if 1 <= mo <= 12 and 1 <= d <= 31:
            prev = [v[1][0] for v in out if v[0] == "날짜" and v[2] < m.start() and v[1][0]]
            out.append(("날짜", (prev[-1] if prev else year, mo, d), m.start(), m.end()))
            taken.append((m.start(), m.end()))
    for m in _MONEY.finditer(text):
        v = _money(m.group(1))
        if v:
            out.append(("금액", v, m.start(), m.end()))
            taken.append((m.start(), m.end()))
    for m in _COUNT.finditer(text):
        if not any(a <= m.start() < b for a, b in taken):
            out.append(("인원", int(m.group(1).replace(",", "")), m.start(), m.end()))
            taken.append((m.start(), m.end()))
    if not out and (money_head or count_head):  # 표 칸의 맨 숫자 — 머리(금액·인원)를 보고 종류를 정한다
        m = _BARE.fullmatch(text)
        if m:
            n = float(m.group(1).replace(",", ""))
            out.append(("금액", round(n * mult), 0, len(text)) if money_head else ("인원", round(n), 0, len(text)))
    return sorted(out, key=lambda v: v[2]), year


def _snip(text: str, a: int, b: int, pad: int = 16) -> str:
    s = re.sub(r"\s+", " ", text[max(0, a - pad):b + pad]).strip()
    return ("…" if a > pad else "") + s + ("…" if b + pad < len(text) else "")


def _has_digit(s: str) -> bool:
    return bool(re.search(r"\d", s))


def read_facts(doc, rules: dict[str, Any]) -> tuple[list[Fact], list[dict[str, str]]]:
    """문서 차례대로 날짜·인원·금액과 이름을 읽는다."""
    facts: list[Fact] = []
    names: list[dict[str, str]] = []
    money_head, count_head = re.compile(rules["금액머리"]), re.compile(rules["인원머리"])
    name_head, masked = re.compile(rules["이름칸머리"]), re.compile(rules["가린이름"])
    title_pat = re.compile(rf"(?<![가-힣])([가-힣]{{2,4}})\s?(?:{rules['직함']})(?![가-힣])|(?:{rules['직함']})\s+([가-힣]{{2,4}})(?![가-힣])")
    titles = set(rules["직함"].split("|"))
    year: int | None = None
    thousand = False
    ti = 0
    for place in doc.text.iter_paragraphs():
        if place.where != "body":
            continue
        text = place.paragraph.text or ""
        if text.strip():
            thousand = bool(re.search(r"단위\s*[:：]?\s*천\s*원", text))
            body = _MARK.sub("", text)
            label_parts = []
            if re.search(r"[:：]", body):
                left = re.split(r"[:：]", body, maxsplit=1)[0]
                if 0 < len(_squash(left)) <= 20 and not _has_digit(left):
                    label_parts = [left]
            found, year = _values(text, year)
            canon, shown = _label(label_parts, rules)
            for kind, v, a, b in found:
                facts.append(Fact(kind, v, canon, shown, "본문", _snip(text, a, b)))
            for m in title_pat.finditer(text):
                n = m.group(1) or m.group(2)
                if n and n not in titles and not masked.search(n):
                    names.append({"이름": n, "자리": "본문", "앞뒤": m.group(0)})
        for table in place.paragraph.tables:
            ti += 1
            g = _grid(table)
            if not g:
                continue
            header = not any(_has_digit(c) for c in g[0])
            tmult = 1_000 if thousand or any("천원" in _squash(c) for c in g[0]) else 1
            for r, row in enumerate(g):
                for c, cell in enumerate(row):
                    if not cell or (header and r == 0):
                        continue
                    head = g[0][c] if header else ""
                    if header:
                        rowh = next((row[k] for k in range(c) if row[k] and not _has_digit(row[k])), "") if c else ""
                        parts = [rowh, head]
                    else:  # 이름표 | 값 | 이름표 | 값 꼴 — 바로 왼쪽의 숫자 없는 칸이 이름표
                        parts = [next((row[k] for k in range(c - 1, -1, -1) if row[k] and not _has_digit(row[k])), "")]
                    sq = _squash(head)
                    found, year = _values(cell, year, money_head=bool(money_head.search(sq)),
                                          count_head=bool(count_head.search(sq)),
                                          mult=1_000 if "천원" in sq else tmult, para_start=False)
                    canon, shown = _label(parts, rules)
                    where = f"{ti}번째 표 {r + 1}행"
                    for kind, v, a, b in found:
                        facts.append(Fact(kind, v, canon, shown, where, _snip(cell, a, b)))
                    if header and name_head.search(sq) and re.fullmatch(r"[가-힣]{2,4}", cell) and not masked.search(cell):
                        names.append({"이름": cell, "자리": f"{ti}번째 표 '{head}' 칸 {r + 1}행", "앞뒤": ""})
            thousand = False
    return facts, names


# ── 보여 주는 꼴 ─────────────────────────────────────────────────────────────

def show(kind: str, v: Any) -> str:
    if kind == "날짜":
        y, m, d = v
        if y is None:
            return f"{m}. {d}."
        try:
            return f"{y}. {m}. {d}.({WEEKDAYS[dt.date(y, m, d).weekday()]})"
        except ValueError:
            return f"{y}. {m}. {d}.(없는 날짜)"
    return f"{v:,}원" if kind == "금액" else f"{v:,}명"


def _mask(name: str) -> str:
    return name[0] + "○" * (len(name) - 1)


def _key(kind: str, v: Any, drop_year: bool) -> Any:
    return (None, v[1], v[2]) if kind == "날짜" and drop_year else v


# ── 맞춰 보기 ────────────────────────────────────────────────────────────────

def compare_facts(fa: list[Fact], fb: list[Fact]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    mismatch, same = [], 0
    used: set[tuple[str, str]] = set()
    labels = sorted({(f.kind, f.label) for f in fa if f.label} & {(f.kind, f.label) for f in fb if f.label},
                    key=lambda kl: (KINDS.index(kl[0]), kl[1]))
    for kind, label in labels:
        xa = [f for f in fa if (f.kind, f.label) == (kind, label)]
        xb = [f for f in fb if (f.kind, f.label) == (kind, label)]
        drop = kind == "날짜" and any(f.value[0] is None for f in xa + xb)
        sa, sb = {_key(kind, f.value, drop) for f in xa}, {_key(kind, f.value, drop) for f in xb}
        used.add((kind, label))
        if sa == sb:
            same += 1
            continue
        only_a = [f for f in xa if _key(kind, f.value, drop) not in sb]
        only_b = [f for f in xb if _key(kind, f.value, drop) not in sa]
        mismatch.append({
            "종류": kind, "이름표": " / ".join(dict.fromkeys(x for x in ((only_a or xa)[0].shown_label, (only_b or xb)[0].shown_label) if x)) or label,
            "가": sorted({show(kind, f.value) for f in xa}), "나": sorted({show(kind, f.value) for f in xb}),
            "가앞뒤": [f"{f.where}: {f.text}" for f in only_a][:3], "나앞뒤": [f"{f.where}: {f.text}" for f in only_b][:3],
        })
    one_side = []
    for side, mine, other in (("가", fa, fb), ("나", fb, fa)):
        for kind in KINDS:
            o = [f for f in other if f.kind == kind]
            seen = set()
            for f in mine:
                if f.kind != kind or (kind, f.label) in used:
                    continue
                drop = kind == "날짜" and f.value[0] is None
                theirs = {_key(kind, x.value, drop or (kind == "날짜" and x.value[0] is None)) for x in o}
                k = _key(kind, f.value, drop)
                if k in theirs or (kind == "날짜" and (None, f.value[1], f.value[2]) in theirs) or (k in seen):
                    continue
                seen.add(k)
                one_side.append({"종류": kind, "값": show(kind, f.value), "있는쪽": side,
                                 "이름표": f.shown_label, "앞뒤": f"{f.where}: {f.text}"})
    return mismatch, one_side, same


def compare_names(na: list[dict[str, str]], nb: list[dict[str, str]], show_names: bool) -> list[dict[str, Any]]:
    """한쪽에만 있는 이름. 한 글자만 다른 짝은 한 줄로 묶고 몇째 글자가 다른지 말한다(가린 이름끼리는 같아 보이므로)."""
    sa, sb = {n["이름"] for n in na}, {n["이름"] for n in nb}
    shown = (lambda n: n) if show_names else _mask  # noqa: E731
    out, paired = [], set()
    for n in na:
        x = n["이름"]
        for m in nb:
            y = m["이름"]
            if x in sb or y in sa or (x, y) in paired or len(x) != len(y):
                continue
            diff = [i for i, (p, q) in enumerate(zip(x, y)) if p != q]
            if len(diff) == 1:
                paired.add((x, y))
                out.append({"가": shown(x), "나": shown(y), "가자리": n["자리"], "나자리": m["자리"],
                            "까닭": f"{diff[0] + 1}번째 글자만 다름 — 오타일 수 있음"})
    in_pair = {x for x, _ in paired} | {y for _, y in paired}
    for side, mine, other_set in (("가", na, sb), ("나", nb, sa)):
        seen = set()
        for n in mine:
            name = n["이름"]
            if name in other_set or name in seen or name in in_pair:
                continue
            seen.add(name)
            out.append({side: shown(name), f"{side}자리": n["자리"], "까닭": "다른 문서에 없는 이름"})
    return out


def compare(a: str | Path, b: str | Path, rules: dict[str, Any] | None = None, *, show_names: bool = False) -> dict[str, Any]:
    rules = rules or load_rules()
    fa, na = read_facts(open_form(a), rules)
    fb, nb = read_facts(open_form(b), rules)
    mismatch, one_side, same = compare_facts(fa, fb)
    names = compare_names(na, nb, show_names)
    found = {"어긋남": mismatch, "한쪽에만": one_side, "이름": names}
    return {"ok": True, "파일": {"가": str(a), "나": str(b)}, "고치지않음": True,
            "센것": {**{k: len(v) for k, v in found.items()}, "맞음": same},
            "읽은것": {"가": dict(Counter(f.kind for f in fa)), "나": dict(Counter(f.kind for f in fb))}, **found}


# ── 공문 읽기(요약용) ────────────────────────────────────────────────────────

def _mask_pii(text: str) -> str:
    for s in sorted(detect_pii(text), key=lambda s: -len(s["value"])):
        text = text.replace(s["value"], mask_value(s["value"], s["type"]))
    return text


def gist(src: str | Path, rules: dict[str, Any] | None = None, today: dt.date | None = None) -> dict[str, Any]:
    """요약할 재료 — 머리(수신·제목), 본문 문단, 붙임, 표 글, 그리고 기계가 찾은 기한(남은 날 포함)."""
    rules = rules or load_rules()
    today = today or dt.date.today()
    doc = open_form(src)
    deadline = re.compile(rules["기한낱말"])
    paras: list[str] = []
    tables: list[list[list[str]]] = []
    for place in doc.text.iter_paragraphs():
        if place.where != "body":
            continue
        t = (place.paragraph.text or "").strip()
        if t:
            paras.append(_mask_pii(t))
        for table in place.paragraph.tables:
            tables.append([[_mask_pii(c) for c in row] for row in _grid(table)][:30])

    def head(word: str) -> str:
        for p in paras:
            m = re.match(rf"^\s*{word}\s*[:：]?\s*(.+)$", p)
            if m and re.sub(r"\s+", "", p).startswith(word):
                return m.group(1).strip()
        return ""

    year = None
    dues = []
    for p in paras:
        found, year = _values(p, year)
        for kind, v, a, b in found:
            if kind != "날짜":
                continue
            near = p[max(0, a - 12):b + 12]
            if not deadline.search(near):
                continue
            item = {"날짜": show(kind, v), "글": _snip(p, a, b, pad=30)}
            if v[0]:
                try:
                    left = (dt.date(*v) - today).days
                    item["남은날"] = left
                    item["말"] = "오늘" if left == 0 else (f"{left}일 남음" if left > 0 else f"{-left}일 지남")
                except ValueError:
                    item["말"] = "없는 날짜"
            dues.append(item)
    attach: list[str] = []
    for p in paras:  # '붙임  1. ○○ 1부.' 다음 줄의 '2. ○○ 1부.'까지
        if re.match(r"^\s*붙\s*임", p) or (attach and re.match(r"^\d+\.\s", p) and paras[paras.index(p) - 1] in attach):
            attach.append(p)
    ends = [p for p in paras if re.search(r"(장|청장|교육감|교장|총장|원장|위원장)\s*$", re.sub(r"\s+", "", p)) and len(p) <= 30]
    return {"ok": True, "파일": str(src), "고치지않음": True, "오늘": today.isoformat(),
            "제목": head("제목"), "수신": head("수신"), "발신": ends[-1] if ends else (paras[0] if paras else ""),
            "시행": head("시행"), "기한": dues, "붙임": attach, "본문": paras[:120], "표": tables[:10]}
