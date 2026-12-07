"""문서 점검(audit) — 다 쓴 문서(.hwpx/.hwp)를 읽기만 하고, 킷에 적힌 규칙으로 숫자·빠짐·빈칸을 본다.

평가계획서의 '반영 비율 합이 100인가', '성취기준이 모두 어느 평가에 이어졌나'처럼 사람이 눈으로 세다 틀리는 것을
기계가 센다. 규칙은 데이터다 — 서식 설정(kit.json)의 서식마다 "점검" 목록에 적는다. 장르를 더할 때 파이썬을 늘리지 않는다
(AGENTS.md 헌법 2). 문서는 고치지 않는다.

판정은 네 가지다.
  오류      — 고쳐야 한다(합이 틀림, 이어지지 않은 성취기준, 요일이 날짜와 다름).
  경고      — 사람이 봐야 한다(빈칸, 남은 자리표시, 표에 없는 영역 이름).
  판정 불가 — 표를 찾지 못해 세지 못했다. **통과가 아니다** — 선생님이 직접 본다.
  통과      — 규칙을 만족한다.

규칙 종류(표는 {"머리": [열 이름…]}로 찾는다. 열 이름 자리에 ["반영 비율", "비율"]처럼 여러 이름을 줄 수 있다):
  합계      {"표", "값열", "목표"|"최소"|"최대", "조건": {열: 들어갈 말}}  — 값열을 더한다. 표에 '합계'·'계' 행이 있으면 그 값과도 맞춘다.
  빈칸없음  {"표", "열": [...], "이름열"}                                 — 채운 행마다 그 열이 비었는지.
  묶음합계  {"표", "묶음열", "값열", "대조": {"표", "이름열", "값열"}}     — 묶음마다 더한 값이 대조 표의 값과 같은지(채점 기준 배점 합 = 영역 만점).
  성취기준  {"표", "코드열", "연계열", "영역": {"표", "이름열"}}           — 코드마다 평가가 이어졌나, 영역마다 성취기준이 있나, 받은 목록과 빠짐·더함,
            2022 개정 교육과정(form/data/성취기준)에 없는 코드.
  칸채움    {"칸": [이름표…], "방향": "right"|"down"}                      — 이름표 옆 칸이 비었는지, 이름표가 아예 없는지.
  들어있음  {"말": [...]}                                                  — 문서에 그 말(항목)이 있는지.
  남은말    {"말": [...]}                                                  — 지우지 않은 자리표시·안내 문구.
  요일      {}                                                             — '2027. 4. 27.(화)'의 요일이 날짜와 맞는지.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

from hwpx.document import HwpxDocument

from .standards import CODE_RE, by_code  # 보통 교과·전문교과 코드 모두

ERROR, WARN, UNKNOWN, PASS = "오류", "경고", "판정 불가", "통과"
SUMMARY_ROWS = {"합계", "계", "총계", "총합", "소계", "합"}
WEEKDAYS = "월화수목금토일"
DATE_RE = re.compile(r"(\d{4})\s*[.년/-]\s*(\d{1,2})\s*[.월/-]\s*(\d{1,2})\s*[.일]?\s*\(\s*([월화수목금토일])\s*\)")
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def _norm(text: str) -> str:
    """열 이름 비교용 — 빈칸, 끝 쌍점, 괄호 속 단위('(%)'·'(점)')를 뺀다."""
    t = re.sub(r"\s+", "", text or "").rstrip(":：")
    return re.sub(r"\((?:%|％|점|회|시수|차시)\)$", "", t)


def _names(spec: str | list[str]) -> set[str]:
    return {_norm(s) for s in ([spec] if isinstance(spec, str) else spec)}


def _num(text: str) -> float | None:
    m = NUM_RE.search((text or "").replace(",", ""))
    return float(m.group()) if m else None


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


class Grid:
    """표 하나를 원래 격자로 — 합친 칸은 덮인 자리마다 같은 글을 본다(병합 복원)."""

    def __init__(self, index: int, table: Any):
        self.index = index
        self.cells = [[(pos.cell.text or "").strip() for pos in row] for row in table.cell_map]

    def find_header(self, heads: list[str | list[str]]) -> tuple[int, list[int]] | None:
        want = [_names(h) for h in heads]
        for r, row in enumerate(self.cells):
            normed = [_norm(t) for t in row]
            cols = []
            for names in want:
                c = next((i for i, t in enumerate(normed) if t in names), None)
                if c is None:
                    break
                cols.append(c)
            else:
                return r, cols
        return None


class Table:
    """머리 행을 찾은 표 — 열 이름으로 행을 읽는다."""

    def __init__(self, grid: Grid, head_row: int, heads: list[str | list[str]], cols: list[int]):
        self.grid = grid
        self.col = {}
        for c, text in enumerate(grid.cells[head_row]):  # 머리 행의 다른 열도 이름으로 읽는다
            self.col.setdefault(_norm(text), c)
        for h, c in zip(heads, cols):
            for n in _names(h):
                self.col[n] = c
            self.col[_norm(h if isinstance(h, str) else h[0])] = c
        rows = grid.cells[head_row + 1:]
        self.rows = [r for r in rows if any(t for t in r)]

    def get(self, row: list[str], name: str | list[str]) -> str:
        for n in _names(name):
            if n in self.col:
                return row[self.col[n]]
        return ""

    def is_summary(self, row: list[str]) -> bool:
        return any(_norm(t) in SUMMARY_ROWS for t in row)

    def data_rows(self) -> list[list[str]]:
        return [r for r in self.rows if not self.is_summary(r)]


class Checker:
    def __init__(self, doc: HwpxDocument, standards: list[str] | None = None):
        self.doc = doc
        self.grids = [Grid(i, t) for i, t in enumerate(doc.tables.with_nested)]
        self.text = doc.text.plain()
        self.standards = standards
        self.results: list[dict[str, Any]] = []

    def add(self, verdict: str, rule: str, message: str, **where: Any) -> None:
        self.results.append({"판정": verdict, "규칙": rule, "내용": message, **where})

    def table(self, spec: dict[str, Any]) -> Table | None:
        heads = spec["머리"]
        for g in self.grids:
            hit = g.find_header(heads)
            if hit:
                return Table(g, hit[0], heads, hit[1])
        return None

    def need_table(self, rule: str, spec: dict[str, Any]) -> Table | None:
        t = self.table(spec)
        if t is None:
            heads = ", ".join(h if isinstance(h, str) else h[0] for h in spec["머리"])
            self.add(UNKNOWN, rule, f"'{heads}' 열이 있는 표를 찾지 못해 세지 못했습니다. 직접 확인해 주세요.")
        return t

    # ── 규칙 ────────────────────────────────────────────────────────────────

    def 합계(self, r: dict[str, Any], name: str) -> None:
        t = self.need_table(name, r["표"])
        if t is None:
            return
        cond = r.get("조건") or {}
        rows = [row for row in t.data_rows()
                if all(_norm(want) in _norm(t.get(row, col)) for col, want in cond.items())]
        total, missing = 0.0, []
        for row in rows:
            v = _num(t.get(row, r["값열"]))
            if v is None:
                missing.append(t.get(row, r.get("이름열", "")) or " / ".join(x for x in row if x)[:30])
            else:
                total += v
        if missing:
            self.add(WARN, name, f"값이 비어 있는 행이 있습니다: {', '.join(missing)}.", 표=t.grid.index)
        if not rows:
            self.add(UNKNOWN, name, "더할 행이 없습니다. 표가 비었는지 직접 확인해 주세요.", 표=t.grid.index)
            return
        got = _fmt(total)
        ok = True
        if "목표" in r and abs(total - float(r["목표"])) > 1e-6:
            self.add(ERROR, name, f"합이 {got}입니다. {_fmt(r['목표'])}이 되어야 합니다.", 표=t.grid.index, 값=total)
            ok = False
        if "최소" in r and total < float(r["최소"]) - 1e-6:
            self.add(ERROR, name, f"합이 {got}입니다. {_fmt(r['최소'])} 이상이어야 합니다.", 표=t.grid.index, 값=total)
            ok = False
        if "최대" in r and total > float(r["최대"]) + 1e-6:
            self.add(ERROR, name, f"합이 {got}입니다. {_fmt(r['최대'])} 이하여야 합니다.", 표=t.grid.index, 값=total)
            ok = False
        if not cond:
            for row in t.rows:
                if any(_norm(x) in {"합계", "총계", "총합"} for x in row):
                    stated = _num(t.get(row, r["값열"]))
                    if stated is not None and abs(stated - total) > 1e-6:
                        self.add(ERROR, name, f"표의 합계 칸은 {_fmt(stated)}인데, 행을 더하면 {got}입니다.",
                                 표=t.grid.index, 값=total)
                        ok = False
        if ok:
            self.add(PASS, name, f"합 {got}.", 표=t.grid.index, 값=total)

    def 빈칸없음(self, r: dict[str, Any], name: str) -> None:
        t = self.need_table(name, r["표"])
        if t is None:
            return
        found = False
        for col in r["열"]:
            col_name = col if isinstance(col, str) else col[0]
            empty = [t.get(row, r.get("이름열", "")) or f"{i + 1}번째 행"
                     for i, row in enumerate(t.data_rows()) if not t.get(row, col)]
            if empty:
                found = True
                self.add(WARN, name, f"'{col_name}'이(가) 빈 행: {', '.join(empty)}.", 표=t.grid.index)
        if not found:
            self.add(PASS, name, "빈칸 없음.", 표=t.grid.index)

    def 묶음합계(self, r: dict[str, Any], name: str) -> None:
        t = self.need_table(name, r["표"])
        ref_spec = r["대조"]
        ref = self.need_table(name, ref_spec["표"])
        if t is None or ref is None:
            return
        sums: dict[str, float] = {}
        order: list[str] = []
        for row in t.data_rows():
            key = t.get(row, r["묶음열"])
            v = _num(t.get(row, r["값열"]))
            if not key or v is None:
                continue
            if key not in sums:
                order.append(key)
                sums[key] = 0.0
            sums[key] += v
        targets = {_norm(ref.get(row, ref_spec["이름열"])): ref.get(row, ref_spec["값열"]) for row in ref.data_rows()}
        bad = False
        for key in order:
            want = targets.get(_norm(key))
            if want is None:
                self.add(WARN, name, f"'{key}'은(는) 대조할 표에 없는 이름입니다.", 표=t.grid.index)
                bad = True
                continue
            w = _num(want)
            if w is None:
                continue
            if abs(w - sums[key]) > 1e-6:
                self.add(ERROR, name, f"'{key}': 더하면 {_fmt(sums[key])}인데, 대조 표에는 {_fmt(w)}입니다.",
                         표=t.grid.index)
                bad = True
        if not order:
            self.add(UNKNOWN, name, "더할 행이 없습니다.", 표=t.grid.index)
        elif not bad:
            self.add(PASS, name, f"{len(order)}개 묶음 모두 맞음.", 표=t.grid.index)

    def 성취기준(self, r: dict[str, Any], name: str) -> None:
        t = self.need_table(name, r["표"])
        if t is None:
            return
        area_names: list[str] = []
        if "영역" in r:
            ref = self.need_table(name, r["영역"]["표"])
            if ref is not None:
                area_names = [a for a in (ref.get(row, r["영역"]["이름열"]) for row in ref.data_rows()) if a]
        areas = {_norm(a): a for a in area_names}
        used: set[str] = set()
        codes: list[str] = []
        problems = 0
        for i, row in enumerate(t.data_rows()):
            cell = t.get(row, r["코드열"])
            found = CODE_RE.findall(cell)
            label = found[0] if found else (cell[:20] or f"{i + 1}번째 행")
            if not found:
                self.add(WARN, name, f"성취기준 코드([9국01-01] 꼴)가 없는 행: {label}.", 표=t.grid.index)
                problems += 1
            codes += found
            link = t.get(row, r["연계열"])
            if not link:
                self.add(ERROR, name, f"{label}: 어느 평가에도 이어지지 않았습니다.", 표=t.grid.index)
                problems += 1
                continue
            for part in re.split(r"[,，·/\n]|및", link):
                part = part.strip()
                if not part:
                    continue
                if areas and _norm(part) not in areas:
                    self.add(WARN, name, f"{label}: '{part}'은(는) 반영 비율 표에 없는 평가 이름입니다.",
                             표=t.grid.index)
                    problems += 1
                used.add(_norm(part))
        dup = sorted({c for c in codes if codes.count(c) > 1})
        if dup:
            self.add(WARN, name, f"두 번 이상 적힌 성취기준: {', '.join(dup)}.", 표=t.grid.index)
            problems += 1
        lonely = [a for k, a in areas.items() if k not in used]
        if lonely:
            self.add(WARN, name, f"성취기준이 하나도 이어지지 않은 평가: {', '.join(lonely)}.", 표=t.grid.index)
            problems += 1
        national = by_code()
        unknown = [c for c in dict.fromkeys(codes) if c not in national]
        if unknown:
            self.add(WARN, name, f"2022 개정 교육과정에 없는 성취기준 코드: {', '.join(unknown)}. "
                                 "오타이거나 2015 개정 코드일 수 있습니다.", 표=t.grid.index)
            problems += 1
        if self.standards is None:
            self.add(UNKNOWN, name, "교육과정 성취기준 목록을 받지 않아, 빠진 성취기준이 있는지는 보지 못했습니다.")
        else:
            mine = set(CODE_RE.findall(self.text))
            missing = [c for c in self.standards if c not in mine]
            extra = sorted(c for c in set(codes) if c not in set(self.standards))
            if missing:
                self.add(ERROR, name, f"계획서에 빠진 성취기준 {len(missing)}개: {', '.join(missing)}.")
                problems += 1
            if extra:
                self.add(WARN, name, f"받은 목록에 없는 성취기준: {', '.join(extra)}. 코드가 맞는지 봐 주세요.")
                problems += 1
        if not problems:
            self.add(PASS, name, f"성취기준 {len(set(codes))}개 모두 평가에 이어짐.", 표=t.grid.index)

    def _label_value(self, labels: set[str], direction: str) -> str | None:
        for g in self.grids:
            for ri, row in enumerate(g.cells):
                for ci, text in enumerate(row):
                    if _norm(text) in labels:
                        if direction == "down":
                            rr = ri + 1
                            while rr < len(g.cells) and g.cells[rr][ci] == text:
                                rr += 1
                            return g.cells[rr][ci] if rr < len(g.cells) else ""
                        cc = ci + 1
                        while cc < len(row) and row[cc] == text:
                            cc += 1
                        return row[cc] if cc < len(row) else ""
        return None

    def 칸채움(self, r: dict[str, Any], name: str) -> None:
        missing, empty = [], []
        for label in r["칸"]:
            shown = label if isinstance(label, str) else label[0]
            v = self._label_value(_names(label), r.get("방향", "right"))
            if v is None:
                missing.append(shown)
            elif not v.strip():
                empty.append(shown)
        if missing:
            self.add(WARN, name, f"문서에 없는 항목: {', '.join(missing)}.")
        if empty:
            self.add(WARN, name, f"비어 있는 항목: {', '.join(empty)}.")
        if not missing and not empty:
            self.add(PASS, name, f"{len(r['칸'])}개 항목 모두 채워짐.")

    def 들어있음(self, r: dict[str, Any], name: str) -> None:
        flat = re.sub(r"\s+", "", self.text)
        missing = [w for w in r["말"] if re.sub(r"\s+", "", w) not in flat]
        if missing:
            self.add(WARN, name, f"문서에 없는 항목: {', '.join(missing)}.")
        else:
            self.add(PASS, name, f"{len(r['말'])}개 항목 모두 있음.")

    def 남은말(self, r: dict[str, Any], name: str) -> None:
        left = [w for w in r["말"] if w in self.text]
        if left:
            self.add(WARN, name, f"지우지 않은 자리표시·안내 문구: {', '.join(left)}.")
        else:
            self.add(PASS, name, "남은 자리표시 없음.")

    def 요일(self, r: dict[str, Any], name: str) -> None:
        bad, seen = [], 0
        for m in DATE_RE.finditer(self.text):
            y, mo, d, wd = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
            try:
                real = WEEKDAYS[dt.date(y, mo, d).weekday()]
            except ValueError:
                bad.append(f"{m.group(0)} — 없는 날짜")
                continue
            seen += 1
            if real != wd:
                bad.append(f"{m.group(0)} — {real}요일입니다")
        for b in bad:
            self.add(ERROR, name, f"날짜와 요일이 맞지 않습니다: {b}.")
        if not bad:
            self.add(PASS, name, f"날짜 {seen}개의 요일이 맞음." if seen else "요일이 붙은 날짜 없음.")

    def run(self, rules: list[dict[str, Any]]) -> None:
        for r in rules:
            kind = r.get("종류", "")
            name = r.get("이름", kind)
            fn = getattr(self, kind, None) if kind in RULES else None
            if fn is None:
                self.add(UNKNOWN, name, f"모르는 점검 규칙 '{kind}'.")
                continue
            fn(r, name)


RULES = {"합계", "빈칸없음", "묶음합계", "성취기준", "칸채움", "들어있음", "남은말", "요일"}


def read_standards(path: str | Path) -> list[str]:
    """성취기준 목록 — 파일(아무 글이나, .hwpx도 — 안의 [코드]만 차례로)이거나, 파일이 아니면 범위 글
    ('9과01, 9과02' = 그 영역 성취기준 모두, 2022 개정 교육과정 데이터에서). 모르는 범위는 ValueError."""
    p = Path(path).expanduser()
    if not p.is_file():
        from .standards import scope_codes

        return scope_codes(str(path))
    from .standards import text_of

    text = text_of(p)
    seen: list[str] = []
    for c in CODE_RE.findall(text):
        if c not in seen:
            seen.append(c)
    return seen


def check(document: str | Path, rules: list[dict[str, Any]], standards: list[str] | None = None) -> dict[str, Any]:
    """문서를 읽기만 하고 규칙대로 본다. 결과: {"ok", "통과", "요약": {판정: 수}, "결과": [...]}."""
    doc = HwpxDocument.open(str(document))
    c = Checker(doc, standards)
    c.run(rules)
    summary = {v: sum(1 for x in c.results if x["판정"] == v) for v in (ERROR, WARN, UNKNOWN, PASS)}
    return {"ok": True, "문서": str(document), "통과": summary[ERROR] == 0 and summary[UNKNOWN] == 0,
            "요약": summary, "결과": c.results}
