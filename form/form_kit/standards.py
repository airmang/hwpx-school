"""성취기준 원문 찾기 — 2022 개정 교육과정 성취기준 6,444건(`form/data/성취기준/`).

코드(`[9과01-01]`), 단원 앞머리(`9과01` = 그 영역의 성취기준 모두), 낱말(`광합성`), 문서 파일(.hwpx/.hwp/.txt — 안에 적힌
코드를 모두)로 찾는다. 원문은 바꾸지 않고 그대로 돌려준다 — 성취기준 문장을 기억으로 쓰지 않게 하려는 것이다.

데이터: k-curriculum-2022 (greatsong, CC BY 4.0). 성취기준 원문: 교육부 2022 개정 교육과정. — `RESULT_SOURCE`를
결과마다 붙인다(출처 표기). 다른 파일을 쓰려면 환경변수 HWPX_STANDARDS_FILE(.json 또는 .json.gz, 같은 필드).
"""

from __future__ import annotations

import gzip
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "성취기준"
DATA_FILE = DATA_DIR / "성취기준.json.gz"
RESULT_SOURCE = ("k-curriculum-2022 (greatsong, CC BY 4.0). 성취기준 원문: 교육부 2022 개정 교육과정 "
                 "(교육부 고시 제2022-33호, ncic.re.kr)")

# 보통 교과 [9과01-01]·[12물리01-02]·[10공영2-02-09], 전문교과 [구조 03-01-03]
CODE_RE = re.compile(r"\[(?:[0-9]{1,2}[^\[\]\s]{1,15}?|[가-힣]{2,4} ?[0-9]{2})-[0-9]{2}(?:-[0-9]{2})?\]")
# 코드 앞머리: 9과01 · [9과01 · 12물리 · 9과01-0 은 받지 않는다(낱말로 본다)
PREFIX_RE = re.compile(r"^\[?([0-9]{1,2}[가-힣A-Za-zⅠⅡ·]+[0-9]*(?:-[0-9]{2})?)\]?$")

LEVELS = {"초": "초등학교", "초등": "초등학교", "초등학교": "초등학교", "중": "중학교", "중학교": "중학교",
          "고": "고등학교", "고등": "고등학교", "고등학교": "고등학교"}


def data_file() -> Path:
    env = os.environ.get("HWPX_STANDARDS_FILE")
    return Path(env).expanduser() if env else DATA_FILE


@lru_cache(maxsize=4)
def _load(path: str) -> tuple[dict[str, Any], ...]:
    raw = Path(path).read_bytes()
    if path.endswith(".gz"):
        raw = gzip.decompress(raw)
    return tuple(json.loads(raw))


def load() -> tuple[dict[str, Any], ...]:
    return _load(str(data_file()))


@lru_cache(maxsize=4)
def _by_code(path: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for s in _load(path):
        out.setdefault(s["code"], []).append(s)
    return out


def by_code() -> dict[str, list[dict[str, Any]]]:
    """코드 → 성취기준(같은 코드가 두 과목에 쓰인 11건은 둘)."""
    return _by_code(str(data_file()))


def codes_in(text: str) -> list[str]:
    """글 안의 성취기준 코드를 처음 나온 차례로(겹치면 한 번)."""
    seen: list[str] = []
    for c in CODE_RE.findall(text or ""):
        c = re.sub(r"\s+", " ", c)
        if c not in seen:
            seen.append(c)
    return seen


def text_of(path: str | Path) -> str:
    """파일의 글 — .hwpx/.hwp는 python-hwpx로 열고, 나머지는 UTF-8 글로 읽는다."""
    p = Path(path)
    if p.suffix.lower() in (".hwpx", ".hwp"):
        from hwpx.document import HwpxDocument

        return HwpxDocument.open(str(p)).text.plain()
    return p.read_text(encoding="utf-8-sig")


def _view(s: dict[str, Any], explain: bool) -> dict[str, Any]:
    v = {"코드": s["code"], "과목": s["subject"], "학교급": s["school_level"] or "산업수요 전문교과",
         "학년군": s["grade_group"], "영역": s["area"], "성취기준": s["content"], "원문": s["source_doc"]}
    if explain and s.get("explanation"):
        v["해설"] = s["explanation"]
    return v


def _match_scope(s: dict[str, Any], subject: str | None, grade: str | None, level: str | None) -> bool:
    if subject and subject.replace(" ", "") not in (s["subject"].replace(" ", ""), s["subject_group"].replace(" ", "")):
        return False
    if grade and grade.replace(" ", "") != s["grade_group"]:
        return False
    if level and LEVELS.get(level.replace(" ", ""), level) != s["school_level"]:
        return False
    return True


def _bracket(token: str) -> str:
    """대괄호 없이 쓴 코드(9과01-01)는 [9과01-01]로."""
    token = token.strip()
    if not token.startswith("[") and CODE_RE.fullmatch(f"[{token}]"):
        return f"[{token}]"
    return token


def expand(token: str) -> list[dict[str, Any]]:
    """코드 하나 또는 앞머리(9과01 → [9과01-로 시작하는 것 모두)."""
    token = _bracket(token)
    if CODE_RE.fullmatch(token):
        return list(by_code().get(re.sub(r"\s+", " ", token), []))
    m = PREFIX_RE.match(token)
    if not m:
        return []
    head = "[" + m.group(1)
    hit = [s for s in load() if s["code"].startswith(head + "-")]
    if not hit and not re.search(r"[0-9]$", m.group(1)):  # 12물리 → [12물리학01-…]처럼 과목 앞머리
        hit = [s for s in load() if s["code"].startswith(head)]
    return hit


def find(queries: list[str], *, subject: str | None = None, grade: str | None = None, level: str | None = None,
         explain: bool = False, limit: int = 30) -> dict[str, Any]:
    """찾기. 낱말끼리는 모두 들어 있는 것(그리고). 코드·앞머리·파일은 각각 더한다."""
    picked: list[dict[str, Any]] = []
    unknown: list[str] = []
    words: list[str] = []
    files: list[str] = []
    for q in queries:
        q = _bracket(q)
        if not q:
            continue
        p = Path(q).expanduser()
        if p.suffix.lower() in (".hwpx", ".hwp", ".txt", ".md", ".csv", ".json") and p.exists():
            files.append(str(p))
            for c in codes_in(text_of(p)):
                got = by_code().get(c)
                if got:
                    picked += got
                elif c not in unknown:
                    unknown.append(c)
            continue
        if CODE_RE.fullmatch(q) or PREFIX_RE.match(q):
            got = expand(q)
            if got:
                picked += got
                continue
            if CODE_RE.fullmatch(q) or re.search(r"[0-9]", q):
                unknown.append(q)
                continue
        words.append(q)
    if words or (not picked and not unknown and (subject or grade or level)):
        for s in load():
            if not _match_scope(s, subject, grade, level):
                continue
            hay = " ".join((s["content"], s["area"], s["subject"], s.get("explanation", "")))
            if all(w in hay for w in words):
                picked.append(s)
    seen: set[str] = set()
    rows = []
    for s in picked:
        if s["key"] in seen or not _match_scope(s, subject, grade, level):
            continue
        seen.add(s["key"])
        rows.append(s)
    out: dict[str, Any] = {"ok": True, "찾은수": len(rows), "성취기준": [_view(s, explain) for s in rows[:limit]]}
    if len(rows) > limit:
        out["더있음"] = len(rows) - limit
    if unknown:
        out["없는코드"] = unknown
    if files:
        out["읽은파일"] = files
    out["출처"] = RESULT_SOURCE
    return out


def scope_codes(spec: str) -> list[str]:
    """audit `--standards`의 범위 글 — '9과01, 9과02, [9과03-01]'처럼 코드·앞머리를 쉼표·빈칸으로. 모르는 것은 ValueError."""
    codes: list[str] = []
    bad: list[str] = []
    for tok in re.split(r"[,，\s]+", spec.strip()):
        if not tok:
            continue
        got = expand(tok)
        if not got:
            bad.append(tok)
        for s in got:
            if s["code"] not in codes:
                codes.append(s["code"])
    if bad:
        raise ValueError(f"교육과정에서 찾지 못한 성취기준 범위: {', '.join(bad)}")
    return codes
