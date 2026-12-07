"""학생 개인정보 가명화 — 한/글 문서의 이름·주민등록번호·전화·주소를 가명(학생A·김○○·(전화1))으로 바꾼 **새 파일**과
대응표를 만들고, 대응표로 되돌린다. 원본은 건드리지 않는다.

왜: 선생님이 학생 정보가 든 문서(학교폭력 사안 서류, 상담 기록, 명단)를 AI에게 맡기기 전에 실명을 빼 두고,
AI가 다 쓴 문서는 선생님 컴퓨터에서 실명으로 되돌린다. 그래서 이 명령의 출력(JSON)에는 **원래 값을 쓰지 않는다** —
가린 값(홍○○, 010-****-****)과 가명만 쓴다. 원래 값은 대응표 파일에만 있고, 그 파일은 선생님 컴퓨터에만 둔다.

무엇을 찾나:
- 기계로 확실한 것: 주민등록번호·휴대전화·전자우편·카드·계좌, '주소: …'·'성명: …'(python-hwpx-automation 공개 `pii`).
- 표: 머리 칸이 성명·피해학생·연락처·주소 …인 열의 값, 이름표 칸('성명') 바로 오른쪽 칸의 값.
- 본문 짐작: '피해학생 홍길동은'처럼 이름앞말 + 성씨로 시작하는 세 글자 + 조사. 짐작이라 따로 알린다.
- 선생님이 준 명단 파일(.txt·.csv·.xlsx)의 이름.
무엇을 칸 머리·역할·이름 아닌 말로 볼지는 데이터(`kits/가명화/가명규칙.json`)에 있다(AGENTS.md 헌법 2).
아이디어 출처: Marker-Inc-Korea/ko-pii(MIT — 탐지·가명 토큰·되돌리기 생각만, 코드는 옮기지 않음).

바꾸기는 python-hwpx 공개 `doc.text.replace(everywhere=True)` — 본문·표·글상자·머리말·꼬리말·각주까지.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from hwpx_automation.office.compliance.pii import detect_pii, mask_value

from . import _norm, open_form

RULES_FILE = Path(__file__).resolve().parents[1] / "kits" / "가명화" / "가명규칙.json"
MAP_SUFFIX = "_대응표.json"
_PII_KIND = {"rrn": "주민등록번호", "phone": "전화", "email": "전자우편", "card": "카드", "account": "계좌",
             "address": "주소", "name": "이름"}
_MASK_TYPE = {"주민등록번호": "rrn", "전화": "phone", "전자우편": "email", "카드": "card", "계좌": "account",
              "주소": "address", "이름": "name", "생년월일": "address"}
_WORD = re.compile(r"(?<![가-힣])[가-힣]{2,4}(?![가-힣])")
_TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json"}


def load_rules(path: str | Path | None = None) -> dict[str, Any]:
    return json.loads(Path(path or RULES_FILE).read_text(encoding="utf-8"))


def masked(value: str, kind: str) -> str:
    """보고에 쓰는 가린 값 — 이름은 성만 남긴다(홍○○)."""
    if kind == "이름":
        return value[0] + "○" * (len(value) - 1)
    return mask_value(value, _MASK_TYPE.get(kind, kind))


# ── 찾기 ─────────────────────────────────────────────────────────────────────

class _Finder:
    def __init__(self, rules: dict[str, Any]):
        self.rules = rules
        self.heads = {k: re.compile(f"^(?:{v})$") for k, v in rules["칸머리"].items()}
        self.masked = re.compile(rules["가린이름"])
        self.surnames = set(rules["성씨"])
        self.stop = set(rules["이름아닌말"])
        self.found: dict[str, dict[str, Any]] = {}  # 원래 값 → {종류, 역할, 근거}

    def add(self, value: str, kind: str, why: str, role: str | None = None) -> None:
        value = value.strip()
        if value.startswith("(") and ")" not in value:  # '(010-…'처럼 앞 괄호만 잡힌 전화번호 — 괄호는 문서에 둔다
            value = value[1:].strip()
        if not value or value in self.found:
            return
        self.found[value] = {"종류": kind, "역할": role, "근거": why}

    def is_name(self, word: str) -> bool:
        return (2 <= len(word) <= 4 and re.fullmatch(r"[가-힣]+", word) is not None and word not in self.stop
                and word[0] in self.surnames and not self.masked.search(word))

    def role_of(self, head: str) -> str:
        for r in self.rules["역할"]:
            if re.search(r["머리"], head):
                return r["가명"]
        return self.rules["기본역할"]

    def head_kind(self, head: str) -> str | None:
        h = _norm(head)
        for kind, pat in self.heads.items():
            if pat.match(h):
                return kind
        return None

    def cell_value(self, kind: str, text: str, head: str, why: str) -> None:
        text = text.strip()
        if not text or self.masked.search(text) and kind == "이름":
            return
        if kind == "이름":
            for w in _WORD.findall(text):
                if self.is_name(w):
                    self.add(w, "이름", why, self.role_of(_norm(head)))
        elif kind in ("전화", "주민등록번호", "생년월일"):
            if re.search(r"\d", text) and not re.fullmatch(r"[\d\s.\-]*[○◯*＊×]+[\d\s.\-○◯*＊×]*", text):
                self.add(text, kind, why)
        elif kind == "주소" and len(text) >= 4 and not self.masked.fullmatch(text):
            self.add(text, kind, why)

    def tables(self, tables: list) -> None:
        for ti, table in enumerate(tables, 1):
            grid = _grid(table)
            if not grid:
                continue
            for c, h in enumerate(grid[0]):  # 머리 행 아래로
                kind = self.head_kind(h)
                if kind:
                    for r in range(1, len(grid)):
                        if c < len(grid[r]):
                            self.cell_value(kind, grid[r][c], h, f"{ti}번째 표 '{_norm(h)}' 열")
            for r, row in enumerate(grid):  # 이름표 칸 오른쪽
                for c in range(len(row) - 1):
                    kind = self.head_kind(row[c])
                    nxt = row[c + 1]
                    if kind and not self.head_kind(nxt):
                        self.cell_value(kind, nxt, row[c], f"{ti}번째 표 '{_norm(row[c])}' 칸")

    def text(self, places: list) -> None:
        for p in places:
            where = {"cell": "표 칸", "body": "본문"}.get(p.where, "머리말·글상자 등")
            for s in detect_pii(p.paragraph.text or ""):
                kind = _PII_KIND.get(s["type"], s["type"])
                if kind == "이름" and not self.is_name(s["value"]):
                    continue
                self.add(s["value"], kind, f"{where} '성명:' 뒤" if kind == "이름" else where)

    def guesses(self, paragraphs: list[str]) -> None:
        pat = re.compile(rf"(?:{self.rules['이름앞말']})\s*[:：]?\s*(?P<n>[{self.rules['성씨']}][가-힣]{{2}})"
                         r"(?=[은는이가을를의와과도께에(,·)]|$)")
        for t in paragraphs:
            for m in pat.finditer(t):
                n = m["n"]
                if self.is_name(n) and n[-1] not in "을를는의에도과와":
                    head = m.group(0)[: m.start("n") - m.start()]
                    self.add(n, "이름", "본문 짐작", self.role_of(head))


def _grid(table) -> list[list[str]]:
    rows = [[""] * table.column_count for _ in range(table.row_count)]
    for g in table.iter_grid():
        if (g.row, g.column) == tuple(g.anchor):
            rows[g.row][g.column] = (g.cell.text or "").strip()
    return rows


def read_names(path: str | Path) -> list[str]:
    """선생님 명단 파일의 이름 — .txt는 줄·쉼표마다, .csv·.xlsx는 '이름·성명·학생명' 열(없으면 첫 열)."""
    p = Path(path)
    if p.suffix.lower() == ".txt":
        raw = p.read_bytes()
        for enc in ("utf-8-sig", "cp949"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("명단 글자 인코딩을 알 수 없음")
        return [w.strip() for w in re.split(r"[\n,，]", text) if w.strip()]
    from .merge import read_rows

    rows = read_rows(p)
    if not rows:
        return []
    cols = list(rows[0])
    col = next((c for c in cols if re.fullmatch(r"(?:이름|성명|학생명|학생 이름)", c)), cols[0])
    return [r[col] for r in rows if r.get(col)]


# ── 가명 붙이기 ──────────────────────────────────────────────────────────────

def _letters(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _assign(found: dict[str, dict[str, Any]], rules: dict[str, Any], style: str, taken: str) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    used: set[str] = set()
    out = []
    for value, info in found.items():
        kind = info["종류"]
        while True:
            if kind == "이름":
                key = info["역할"] or rules["기본역할"]
                key = f"성:{value[0]}" if style == "성○○" else key
                n = counts.get(key, 0)
                counts[key] = n + 1
                if style == "성○○":
                    fake = value[0] + "○○" + (str(n + 1) if n else "")
                else:
                    fake = key + _letters(n)
            else:
                n = counts.get(kind, 0) + 1
                counts[kind] = n
                fake = rules["종류가명"].get(kind, f"{kind}{{n}}").format(n=n)
            if fake not in used and fake not in taken:  # 문서에 이미 있는 글(예: 원래 '학생A')은 가명으로 쓰지 않는다
                break
        used.add(fake)
        out.append({"종류": kind, "원래": value, "가명": fake, "근거": info["근거"]})
    return out


def _all_text(doc) -> str:
    return "\n".join(p.paragraph.text or "" for p in doc.text.iter_paragraphs())


def pseudonymize(src: str | Path, output: str | Path | None = None, *, names_file: str | Path | None = None,
                 style: str = "학생A", keep: list[str] | None = None, rules: dict[str, Any] | None = None,
                 map_file: str | Path | None = None) -> dict[str, Any]:
    """*src*를 읽어 개인정보를 가명으로 바꾼 새 파일과 대응표를 만든다. 출력에는 원래 값을 쓰지 않는다."""
    rules = rules or load_rules()
    if style not in ("학생A", "성○○"):
        return {"ok": False, "까닭": "가명 꼴을 모름", "있는꼴": ["학생A", "성○○"]}
    src = Path(src)
    doc = open_form(src)
    places = list(doc.text.iter_paragraphs())
    paragraphs = [p.paragraph.text or "" for p in places]
    tables = [t for p in places for t in p.paragraph.tables]
    before = _all_text(doc)

    f = _Finder(rules)
    for n in read_names(names_file) if names_file else []:
        if re.fullmatch(r"[가-힣]{2,5}", n) and not f.masked.search(n):
            f.add(n, "이름", "선생님 명단")
    f.text(places)
    f.tables(tables)
    f.guesses(paragraphs)

    pairs = _assign(f.found, rules, style, before)
    pairs = [p for p in pairs if p["가명"] not in set(keep or [])]

    # 긴 값부터 바꾼다 — '홍길동'을 바꾼 뒤 '홍길'이 남지 않게, 주소 속 이름이 먼저 바뀌지 않게.
    for p in sorted(pairs, key=lambda x: -len(x["원래"])):
        if p["종류"] == "이름":  # 낱말 가운데('운영희')는 바꾸지 않는다. 뒤의 조사는 그대로 둔다.
            p["개수"] = doc.text.replace(re.compile(rf"(?<![가-힣]){re.escape(p['원래'])}"), p["가명"], everywhere=True)
        else:
            p["개수"] = doc.text.replace(p["원래"], p["가명"], everywhere=True)

    safe = _safe_stem(src.stem, pairs) + "_가명.hwpx"
    out = Path(output) if output else src.with_name(safe)
    if out.is_dir():  # 폴더를 주면 그 안에, 실명을 뺀 파일 이름으로
        out = out / safe
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    mp = Path(map_file) if map_file else out.with_name(out.stem + MAP_SUFFIX)
    _write_map(mp, src, out, pairs)

    after = _all_text(open_form(out))
    left = _leftovers(after, pairs)
    report = [{"종류": p["종류"], "가명": p["가명"], "가린값": masked(p["원래"], p["종류"]), "개수": p["개수"],
               "근거": p["근거"]} for p in pairs]
    return {
        "ok": True,
        "원본그대로": True,
        "output": str(out),
        "대응표": str(mp),
        "센것": _count(pairs),
        "바꿈": report,
        "짐작": [r for r in report if r["근거"] == "본문 짐작"],
        "남은것": left,
        "주의": "대응표에는 원래 이름이 있다 — 선생님 컴퓨터에만 두고 보내지 않는다. 이 결과에는 원래 값이 없다.",
    }


def _safe_stem(stem: str, pairs: list[dict[str, Any]]) -> str:
    """파일 이름에 든 실명도 가명으로('홍길동_사안보고서' → '학생A_사안보고서')."""
    for p in sorted(pairs, key=lambda x: -len(x["원래"])):
        stem = stem.replace(p["원래"], p["가명"])
    return stem


def _count(pairs: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for p in pairs:
        out[p["종류"]] = out.get(p["종류"], 0) + 1
    return out


def _write_map(path: Path, src: Path, out: Path, pairs: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "주의": "원래 이름·연락처가 들어 있는 파일입니다. 선생님 컴퓨터에만 두고, 다른 사람이나 AI에게 보내지 마세요.",
        "만든때": dt.datetime.now().isoformat(timespec="seconds"),
        "원본": src.name,
        "가명파일": out.name,
        "짝": [{"종류": p["종류"], "가명": p["가명"], "원래": p["원래"]} for p in pairs],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _leftovers(text: str, pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """바꾼 뒤에도 남은 것 — 원래 값(메모 등 바꾸지 못한 자리), 이름 두 글자(이름만 부른 곳), 새로 보이는 개인정보."""
    out = []
    for p in pairs:
        n = len(re.findall(re.escape(p["원래"]), text))
        if n:
            out.append({"가명": p["가명"], "까닭": "원래 값이 남음(메모·특수 칸)", "곳": n})
        if p["종류"] == "이름" and len(p["원래"]) == 3:
            given = p["원래"][1:]
            k = len(re.findall(rf"(?<![가-힣]){given}(?=[이가아야는은을를의도와과께에,.\s]|$)", text))
            if k:
                out.append({"가명": p["가명"], "까닭": "이름 두 글자만 쓴 곳(성을 뺀 이름)", "곳": k})
    known = {p["가명"] for p in pairs}
    for s in detect_pii(text):
        kind = _PII_KIND.get(s["type"], s["type"])
        if kind == "이름" and (s["value"] in known or not re.fullmatch(r"[가-힣]{2,4}", s["value"])):
            continue
        out.append({"가명": "", "까닭": f"아직 남은 {kind}", "가린값": masked(s["value"], kind), "곳": 1})
    return out


# ── 되돌리기 ─────────────────────────────────────────────────────────────────

def restore(src: str | Path, map_file: str | Path, output: str | Path | None = None) -> dict[str, Any]:
    """가명 문서(또는 AI가 가명으로 쓴 글 파일)를 대응표로 실명으로 되돌린 새 파일을 만든다. 출력에는 원래 값을 쓰지 않는다."""
    src = Path(src)
    mp = json.loads(Path(map_file).read_text(encoding="utf-8"))
    pairs = sorted(mp.get("짝", []), key=lambda x: -len(x["가명"]))  # '학생AA'를 '학생A'보다 먼저
    # 파일 이름은 실명으로 되돌리지 않는다 — 이 결과(경로)가 AI 대화창으로 돌아가기 때문이다.
    stem = (src.stem[:-3] if src.stem.endswith("_가명") else src.stem) + "_실명"
    out = Path(output) if output else src.with_name(stem + src.suffix)
    if out.resolve() == src.resolve():
        out = src.with_name(stem + "2" + src.suffix)
    done = []
    if src.suffix.lower() in _TEXT_SUFFIXES:
        text = src.read_text(encoding="utf-8-sig")
        for p in pairs:
            done.append({"가명": p["가명"], "개수": text.count(p["가명"])})
            text = text.replace(p["가명"], p["원래"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        left = text
    else:
        doc = open_form(src)
        for p in pairs:
            done.append({"가명": p["가명"], "개수": doc.text.replace(p["가명"], p["원래"], everywhere=True)})
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(out)
        left = _all_text(open_form(out))
    return {
        "ok": True,
        "output": str(out),
        "되돌림": [d for d in done if d["개수"]],
        "못찾은가명": [d["가명"] for d in done if not d["개수"]],
        "남은가명": [p["가명"] for p in pairs if p["가명"] in left],
    }
