"""받은 문서 결재 전 검토 — 한/글 문서(.hwp/.hwpx)를 **읽기만** 하고 틀리기 쉬운 곳을 찾아 보고한다. 고치지 않는다.

다섯 가지를 본다:
- 요일: 날짜와 괄호 속 요일이 맞는지(`renew.weekday_mismatches`), 해를 빼고 쓴 날짜(`3. 26.(금)`)는 바로 앞 날짜의 해로 센다.
- 공문 꼴: 항목 기호 차례(1. → 가. → 1) → 가) → (1) → (가))와 번호 건너뜀, 끝 표시, 붙임, 날짜·금액 쓰는 법
  (python-hwpx-automation 공개 `office.compliance.official_lint`).
- 숫자 합: 표의 계·합계·소계 칸이 위(또는 왼쪽) 칸들의 합과 같은지.
- 표기: 맞춤법·띄어쓰기에서 흔히 틀리는 말, 이중피동(되어지다), 공문의 시각·날짜 쓰는 법, 어려운 공문 말 —
  규칙은 모두 데이터(`kits/결재검토/표기규칙.json`, 근거 링크 포함)이고 파이썬은 찾기만 한다.
- 개인정보: 주민등록번호·휴대전화·이메일·계좌·주소(`office.compliance.pii`)와 성명 칸에 든 실명. 보고에는 가린 값만 쓴다.

무엇을 합계 이름표로, 무엇을 이름 칸으로 볼지는 킷 데이터(`kits/결재검토/검토규칙.json`)에 있다.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from hwpx_automation.office.compliance.official_lint import inspect_official_document_style
from hwpx_automation.office.compliance.pii import detect_pii, mask_value

from . import open_form
from .renew import DATE_WITH_DAY, WEEKDAYS, _snippet, weekday_mismatches

RULES_FILE = Path(__file__).resolve().parents[1] / "kits" / "결재검토" / "검토규칙.json"
NOTATION_FILE = RULES_FILE.with_name("표기규칙.json")

_FULL_DATE = re.compile(r"(?P<y>\d{4})\s*\.\s*(?P<m>\d{1,2})\s*\.\s*(?P<d>\d{1,2})\s*\.?|(?P<y2>\d{4})년\s*(?P<m2>\d{1,2})월\s*(?P<d2>\d{1,2})일")
# 해 없이 쓴 날짜 + 요일: '~ 3. 26.(금)', '3월 26일(금)'. 앞이 숫자·점이면 해가 붙은 날짜의 일부다.
_SHORT_DATE_DAY = re.compile(
    r"(?<![\d.년])\s?(?:(?P<m>\d{1,2})\s*\.\s*(?P<d>\d{1,2})\s*\.?|(?P<m2>\d{1,2})월\s*(?P<d2>\d{1,2})일)"
    r"\s*\(\s*(?P<w>[월화수목금토일])(?:요일)?\s*\)")
# official_lint의 날짜 꼴 검사는 '2027-04-01까지'처럼 한글이 바로 붙으면 못 잡는다(\b) — 그 경우만 여기서 더 본다.
_DASH_DATE = re.compile(r"(?<!\d)(20\d{2})[-/](\d{1,2})[-/](\d{1,2})(?!\d)")
_KO_SEQ = "가나다라마바사아자차카타파하"
_MARKERS = (  # (정규식, 깊이) — official_lint와 같은 차례
    (re.compile(r"^\s*(\d+)\.\s+"), 0), (re.compile(r"^\s*([가-하])\.\s+"), 1), (re.compile(r"^\s*(\d+)\)\s+"), 2),
    (re.compile(r"^\s*([가-하])\)\s+"), 3), (re.compile(r"^\s*\((\d+)\)\s+"), 4), (re.compile(r"^\s*\(([가-하])\)\s+"), 5),
)
_LINT_WORDS = {
    "item-marker-hierarchy": "항목 기호 차례가 맞지 않음(1. → 가. → 1) → 가) → (1) → (가) 차례)",
    "end-marker": "본문 끝에 '끝.' 표시가 없거나 자리가 맞지 않음",
    "missing-end-marker": "본문 끝에 '끝.' 표시가 없음",
    "attachment-notation": "붙임 쓰는 법이 다름(예: 붙임 1. 세부계획서 1부.)",
    "date-notation": "날짜 쓰는 법이 다름(예: 2027. 3. 5.)",
    "amount-notation": "금액에 천 단위 쉼표가 없음(예: 10,000원)",
    "colon-question-spacing": "쌍점(:)·물음표 앞에 빈칸이 있음",
    "missing-susin": "수신이 없음",
    "missing-balsinmyeongui": "발신 명의(○○○장)가 없음",
    "missing-sihaeng": "시행(문서 번호·날짜)이 없음",
    "missing-disclosure": "공개 구분(공개·부분공개·비공개)이 없음",
}
_PII_WORDS = {"rrn": "주민등록번호", "phone": "휴대전화 번호", "email": "전자우편 주소", "card": "카드 번호",
              "account": "계좌 번호", "address": "주소", "name": "이름"}


def load_rules(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or RULES_FILE).read_text(encoding="utf-8"))


# ── 요일 ─────────────────────────────────────────────────────────────────────

def short_date_weekdays(text: str) -> list[dict[str, str]]:
    """해 없이 쓴 날짜의 요일 — 바로 앞에 나온 해 있는 날짜의 해로 센다. 앞에 해가 없으면 보지 않는다(해를 짐작하지 않는다)."""
    years = [(m.start(), int(m["y"] or m["y2"])) for m in _FULL_DATE.finditer(text)]
    full = [(m.start(), m.end()) for m in DATE_WITH_DAY.finditer(text) if m["y"]]  # 해 없는 날짜는 아래에서 본다
    out = []
    for m in _SHORT_DATE_DAY.finditer(text):
        if any(a <= m.end() and m.start() < b for a, b in full):  # 해 있는 날짜의 뒷부분 — 이미 weekday_mismatches가 본다
            continue
        before = [y for pos, y in years if pos < m.start()]
        if not before:
            continue
        year, month, day = before[-1], int(m["m"] or m["m2"]), int(m["d"] or m["d2"])
        글 = m.group(0).strip()
        try:
            right = WEEKDAYS[dt.date(year, month, day).weekday()]
        except ValueError:
            out.append({"글": 글, "까닭": "없는 날짜", "앞뒤": _snippet(text, m.start(), m.end())})
            continue
        if right != m["w"]:
            out.append({"글": 글, "까닭": f"{year}년이면 {right}요일이어야 함", "맞는요일": right,
                        "앞뒤": _snippet(text, m.start(), m.end())})
    return out


# ── 공문 꼴 ──────────────────────────────────────────────────────────────────

def _numbering_gaps(paragraphs: list[str]) -> list[dict[str, str]]:
    """같은 깊이에서 번호가 건너뛰거나 되풀이되는 곳(1. 다음 3., 가. 다음 다.)."""
    last: dict[int, int] = {}
    out = []
    for text in paragraphs:
        for pat, depth in _MARKERS:
            m = pat.match(text)
            if not m:
                continue
            tok = m.group(1)
            n = int(tok) if tok.isdigit() else _KO_SEQ.index(tok) + 1
            want = last.get(depth, 0) + 1
            if n != want:
                expect = str(want) if tok.isdigit() else (_KO_SEQ[want - 1] if want <= len(_KO_SEQ) else "?")
                out.append({"규칙": "번호 차례", "까닭": f"'{tok}' 앞에 '{expect}'이(가) 와야 함", "글": text.strip()[:40]})
            last[depth] = n
            for deeper in [k for k in last if k > depth]:
                del last[deeper]
            break
    return out


def is_official(paragraphs: list[str]) -> bool:
    """'수신'으로 시작하는 줄이 앞쪽에 있으면 공문으로 본다."""
    joined = re.sub(r"\s+", "", "".join(paragraphs[:40]))
    return joined.startswith("수신") or "\n수신" in "\n".join(p.strip() for p in paragraphs[:40])


def official_style(doc, paragraphs: list[str]) -> list[dict[str, str]]:
    doctype = "공문" if is_official(paragraphs) else None
    lint = inspect_official_document_style(doc, document_type=doctype)
    seen, out = set(), []
    for v in lint["violations"]:
        key = (v["rule"], v.get("paragraph_index"))
        if key in seen:
            continue
        seen.add(key)
        out.append({"규칙": v["rule"], "까닭": _LINT_WORDS.get(v["rule"], v["message"]), "글": (v.get("text") or "").strip()[:40]})
    for text in paragraphs:
        for m in _DASH_DATE.finditer(text):
            if not any(o["규칙"] == "date-notation" and o["글"] == text.strip()[:40] for o in out):
                out.append({"규칙": "date-notation", "까닭": _LINT_WORDS["date-notation"]
                            + f" — '{m.group(0)}'는 '{m[1]}. {int(m[2])}. {int(m[3])}.'", "글": text.strip()[:40]})
    return out + _numbering_gaps(paragraphs)


# ── 표기(맞춤법·띄어쓰기·이중피동·공문 표기·쉬운 말) ─────────────────────────

# 'ㄹ' 받침 글자(할·될·볼·을…) — 표기 규칙의 {ㄹ받침} 자리에 들어간다. 의존 명사 '수·때·것' 앞이 관형형인지 가린다.
_RIEUL_FINAL = "[" + "".join(chr(0xAC00 + i) for i in range(11172) if i % 28 == 8) + "]"


def load_notation(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or NOTATION_FILE).read_text(encoding="utf-8"))


def notation(paragraphs: list[str], rules: dict[str, Any], official: bool = True) -> list[dict[str, Any]]:
    """표기 규칙(데이터)에 걸린 글을 찾는다. 같은 규칙·같은 글은 한 줄로 모으고 몇 곳인지 센다. 고치지 않는다."""
    basis = rules.get("근거", {})
    compiled = [(r, re.compile(r["찾기"].replace("{ㄹ받침}", _RIEUL_FINAL)))
                for r in rules["규칙"] if official or not r.get("공문만")]
    found: dict[tuple[int, str], dict[str, Any]] = {}
    for text in paragraphs:
        taken: list[tuple[int, int]] = []  # 앞 규칙이 이미 잡은 자리는 다시 알리지 않는다(오후 4시 30분 ⊃ 4시 30분)
        for i, (r, pat) in enumerate(compiled):
            for m in pat.finditer(text):
                if any(a < m.end() and m.start() < b for a, b in taken):
                    continue
                taken.append(m.span())
                글 = m.group(0).strip()
                item = found.get((i, 글))
                if item:
                    item["곳"] += 1
                    continue
                found[(i, 글)] = {"묶음": r["묶음"], "정도": r["정도"], "글": 글, "바르게": r["바르게"],
                                 "까닭": r["까닭"], "근거": basis.get(r.get("근거", r["묶음"].replace(" ", "")), ""),
                                 "곳": 1, "앞뒤": _snippet(text, m.start(), m.end())}
    order = {"고쳐야 함": 0, "권함": 1}
    return sorted(found.values(), key=lambda x: order.get(x["정도"], 2))


# ── 숫자 합 ──────────────────────────────────────────────────────────────────

def _number(text: str, units: list[str]) -> Decimal | None:
    t = re.sub(r"\s+", "", text)
    m = re.fullmatch(r"(-?[\d,]+(?:\.\d+)?)(" + "|".join(map(re.escape, units)) + r")?", t)
    if not m or not re.search(r"\d", m.group(1)):
        return None
    try:
        return Decimal(m.group(1).replace(",", ""))
    except InvalidOperation:
        return None


def _grid(table) -> list[list[str]]:
    rows = [[""] * table.column_count for _ in range(table.row_count)]
    for g in table.iter_grid():
        if (g.row, g.column) == tuple(g.anchor):
            rows[g.row][g.column] = (g.cell.text or "").strip()
    return rows


def _fmt(n: Decimal) -> str:
    return f"{n:,f}".rstrip("0").rstrip(".") if "." in f"{n:f}" else f"{n:,}"


def table_sums(tables: list, rules: dict[str, Any]) -> list[dict[str, Any]]:
    """계·합계·소계 행(첫 열 이름표)과 열(머리 행 이름표)을 위·왼쪽 칸의 합과 맞춰 본다."""
    totals, subtotal = set(rules["합계이름표"]), set(rules["소계이름표"])
    skip = re.compile(rules["더하지않는머리"])
    units = rules["숫자단위"]
    out = []
    for ti, table in enumerate(tables, 1):
        g = _grid(table)
        if len(g) < 2 or not g[0]:
            continue
        label = lambda s: re.sub(r"\s+", "", s)  # noqa: E731 — '합 계' == '합계'
        heads = g[0]
        # 행 방향: 첫 열이 계·합계·소계인 행 = 위 행들의 합(소계는 앞 소계 뒤부터, 계는 소계 행을 빼고).
        sub_start = total_start = 1
        for r in range(1, len(g)):
            name = label(g[r][0])
            if name not in totals | subtotal:
                continue
            start = sub_start if name in subtotal else total_start
            body = [i for i in range(start, r) if label(g[i][0]) not in totals | subtotal]
            sub_start = r + 1
            if name in totals:
                total_start = r + 1
            for c in range(1, len(heads)):
                if skip.search(heads[c]) or label(heads[c]) in totals:  # 계 행 × 계 열 모서리는 열 방향에서 본다
                    continue
                want = _number(g[r][c], units)
                vals = [_number(g[i][c], units) for i in body]
                vals = [v for v in vals if v is not None]
                if want is None or not vals:
                    continue
                if sum(vals) != want:
                    out.append({"표": ti, "칸": f"{g[r][0]} 행 · {heads[c] or f'{c + 1}열'}", "적힌값": g[r][c],
                                "더한값": _fmt(sum(vals))})
        # 열 방향: 머리 행에 계·합계가 있는 열 = 그 왼쪽 숫자 칸들의 합(번호·학년 같은 열은 빼고).
        for c, h in enumerate(heads):
            if label(h) not in totals or c == 0:
                continue
            for r in range(1, len(g)):
                want = _number(g[r][c], units)
                vals = [_number(g[r][k], units) for k in range(1, c) if not skip.search(heads[k])
                        and label(heads[k]) not in totals | subtotal]
                vals = [v for v in vals if v is not None]
                if want is None or len(vals) < 2:
                    continue
                if sum(vals) != want:
                    out.append({"표": ti, "칸": f"{g[r][0] or f'{r + 1}행'} · {h}", "적힌값": g[r][c],
                                "더한값": _fmt(sum(vals))})
    return out


# ── 개인정보 ─────────────────────────────────────────────────────────────────

def personal_info(places: list, tables: list, rules: dict[str, Any]) -> list[dict[str, Any]]:
    """찾은 값은 가려서만 보고한다 — 보고서가 다시 개인정보를 퍼뜨리지 않게."""
    found: dict[tuple[str, str, str], dict[str, Any]] = {}
    for p in places:
        text = p.paragraph.text or ""
        for s in detect_pii(text):
            kind = _PII_WORDS.get(s["type"], s["type"])
            shown = mask_value(s["value"], s["type"])
            where = "표 칸" if p.where == "cell" else "본문"
            item = found.setdefault((kind, shown, where), {"종류": kind, "가린값": shown, "곳": 0, "자리": where})
            item["곳"] += 1
    name_head = re.compile(rules["이름칸머리"])
    masked = re.compile(rules["가린이름"])
    for ti, table in enumerate(tables, 1):
        g = _grid(table)
        for c, h in enumerate(g[0] if g else []):
            if not name_head.search(re.sub(r"\s+", "", h)):
                continue
            names = [g[r][c] for r in range(1, len(g)) if re.fullmatch(r"[가-힣]{2,4}", g[r][c]) and not masked.search(g[r][c])]
            if names:
                found[("실명", f"표{ti}-{c}", "")] = {"종류": "실명", "가린값": ", ".join(n[0] + "○" * (len(n) - 1) for n in names[:5]),
                                                "곳": len(names), "자리": f"{ti}번째 표 '{h}' 칸"}
    return list(found.values())


# ── 모으기 ───────────────────────────────────────────────────────────────────

def review(src: str | Path, rules: dict[str, Any] | None = None,
           notation_rules: dict[str, Any] | None = None) -> dict[str, Any]:
    rules = rules or load_rules()
    notation_rules = notation_rules or load_notation()
    doc = open_form(src)
    text = doc.text.plain(include_tables=True)
    places = list(doc.text.iter_paragraphs())
    paragraphs = [p.paragraph.text or "" for p in places if p.where in ("body", "cell")]
    tables = [t for p in places for t in p.paragraph.tables]
    found = {
        # 해 있는 날짜는 renew가, 해 없는 날짜는 여기서(앞에 해가 없으면 짐작하지 않는다) — 같은 날짜를 두 번 알리지 않는다.
        "요일": [w for w in weekday_mismatches(text) if "짐작" not in w.get("해", "")] + short_date_weekdays(text),
        "공문꼴": official_style(doc, paragraphs),
        "표기": notation(paragraphs, notation_rules, official=is_official(paragraphs)),
        "숫자합": table_sums(tables, rules),
        "개인정보": personal_info(places, tables, rules),
    }
    return {"ok": True, "파일": str(src), "고치지않음": True, "센것": {k: len(v) for k, v in found.items()}, **found}
