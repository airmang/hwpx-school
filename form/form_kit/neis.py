"""나이스(NEIS) 붙여넣기 글 — 학생부 문구의 글자 수·바이트를 세고, 한도와 '직접 봐야 할 곳'을 짚는다.

학생부(세특·창체·행특 …)는 한/글이 아니라 나이스 화면에 붙여 넣는다. 문구를 쓰는 일(판단)은
skills/student-records가 하고, 여기서는 세기와 찾기만 한다(AGENTS.md 헌법 2). 한도·낱말 목록은 킷의
`나이스규칙.json`(데이터)에 있고, 그해 기재요령이 바뀌면 그 파일만 고친다.

    {"학교급": "중학교", "학년도": 2026, "글": [
        {"번호": "1", "성명": "김○○", "영역": "세특", "과목": "국어", "글": "…"}]}

고치지 않는다 — 넘은 글자·걸린 낱말·다른 학생과 겹치는 문장을 보고만 한다. 최종 숫자는 나이스 화면이 정한다.
걸린 낱말에는 기재요령의 기재 금지 항목(근거)을 함께 붙이고, 겹침 기준(최소 글자·닮음)도 규칙 파일에 있다.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

RULES_FILE = "나이스규칙.json"
PASTE_FILE = "나이스_붙여넣기.txt"


def load_rules(kit_dir: str | Path) -> dict[str, Any]:
    return json.loads((Path(kit_dir) / RULES_FILE).read_text(encoding="utf-8"))


def clean(text: str) -> str:
    """붙여 넣을 글 — 줄 끝을 엔터 하나(\\n)로 맞추고 앞뒤 빈칸만 뗀다. 글 안은 건드리지 않는다."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def count(text: str, rules: dict[str, Any] | None = None) -> dict[str, int]:
    """글자 수(엔터 포함)와 나이스 바이트. 한글 3·영문·숫자·빈칸 1·엔터 1(기재요령) — 그 밖의 기호는 UTF-8 길이로 센다."""
    t = clean(text)
    b = rules["바이트"] if rules else {"한글": 3, "영문숫자": 1, "엔터": 1}
    n = 0
    for ch in t:
        if ch == "\n":
            n += b["엔터"]
        elif "가" <= ch <= "힣" or "ㄱ" <= ch <= "ㅣ":
            n += b["한글"]
        elif ch.isascii():
            n += b["영문숫자"]
        else:
            n += len(ch.encode("utf-8"))
    return {"글자": len(t), "바이트": n}


def area_name(area: str, rules: dict[str, Any]) -> str:
    key = re.sub(r"\s+", "", area or "")
    return rules.get("영역_다른이름", {}).get(key, key)


def limit(level: str, area: str, rules: dict[str, Any]) -> int | None:
    """그해 기재요령의 글자 한도. 모르면 None — 지어내지 않는다."""
    return rules.get("한도", {}).get(level, {}).get(area_name(area, rules))


def flags(text: str, rules: dict[str, Any]) -> list[dict[str, str]]:
    """직접 봐야 할 곳 — 낱말 목록·문장 끝·자리표시·영문. 위반 판정이 아니라 '확인' 요청이다."""
    t = clean(text)
    out: list[dict[str, str]] = []
    for group in rules.get("확인할_낱말", []):
        for word in group["낱말"]:
            if word.lower() in t.lower():
                out.append({"낱말": word, "까닭": group["까닭"]} | ({"근거": group["근거"]} if "근거" in group else {}))
    for pat, why in rules.get("확인할_꼴", {}).items():
        for m in re.finditer(pat, t):
            out.append({"낱말": m.group(0), "까닭": why})
    return out


def sentences(text: str) -> list[str]:
    """문장으로 나눈다 — 마침표·물음표·느낌표 뒤 빈칸, 또는 줄바꿈에서."""
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", clean(text)) if s.strip()]


def _key(sentence: str) -> str:
    """견줄 꼴 — 빈칸·문장부호를 뺀다(글자·숫자·한글만)."""
    return re.sub(r"[\W_]+", "", sentence)


def _who(it: dict[str, Any]) -> str:
    who = " ".join(x for x in (it.get("번호") and f"{it['번호']}번", it.get("성명")) if x)
    what = " ".join(x for x in (it.get("과목"), area_name(it.get("영역", ""), {})) if x)
    return f"{who} {what}".strip() if who else what or "?"


def overlaps(items: list[dict[str, Any]], rules: dict[str, Any]) -> list[list[dict[str, Any]]]:
    """학생 사이 같은·비슷한 문장 — 글마다 [{"문장", "상대": [누구…], "닮음": 가장 큰 닮음 0~100}].

    같은 학생(번호·성명이 같은)의 다른 글끼리는 견주지 않는다. 문장을 빈칸·부호를 뺀 꼴로 모아 같은 것을 묶고,
    남은 것은 글자 두 개씩(2-gram) 겹치는 후보만 골라 SequenceMatcher로 닮음을 잰다 — 학년 전체(수백 명)도 빨리 돈다.
    """
    cfg = rules.get("겹침_검사", {})
    least, near = cfg.get("최소글자", 15), cfg.get("비슷함", 0.85)
    owner = [(it.get("번호", ""), it.get("성명", "")) if (it.get("번호") or it.get("성명")) else ("#", str(i))
             for i, it in enumerate(items)]
    found: dict[str, list[tuple[int, str]]] = defaultdict(list)  # 꼴 → [(글 차례, 원문 문장)]
    for i, it in enumerate(items):
        for s in sentences(it.get("글", "")):
            k = _key(s)
            if len(k) >= least:
                found[k].append((i, s))
    keys = list(found)
    hits: dict[int, dict[str, dict[str, int]]] = defaultdict(dict)  # 글 → 문장 → {상대: 닮음}

    def mark(a: str, b: str, score: int) -> None:
        for i, s in found[a]:
            for j, _ in found[b]:
                if owner[i] != owner[j]:
                    peers = hits[i].setdefault(s, {})
                    peers[_who(items[j])] = max(peers.get(_who(items[j]), 0), score)

    for k in keys:
        mark(k, k, 100)
    grams = [{k[n:n + 2] for n in range(len(k) - 1)} for k in keys]
    post: dict[str, list[int]] = defaultdict(list)
    for x, g in enumerate(grams):
        for b in g:
            post[b].append(x)
    cap = max(50, len(keys) // 10)  # 흔한 2-gram('하였', '함')은 후보를 고르는 데 쓰지 않는다
    for x, g in enumerate(grams):
        shared: dict[int, int] = defaultdict(int)
        for b in g:
            if len(post[b]) <= cap:
                for y in post[b]:
                    if y > x:
                        shared[y] += 1
        for y, n in shared.items():
            a, b = keys[x], keys[y]
            if min(len(a), len(b)) < near * max(len(a), len(b)) or n < 0.3 * min(len(g), len(grams[y])):
                continue
            r = SequenceMatcher(None, a, b, autojunk=False).ratio()
            if r >= near:
                mark(a, b, int(r * 100))
                mark(b, a, int(r * 100))
    return [[{"문장": s, "닮음": max(peers.values()),
              "상대": [w if n == 100 else f"{w}(비슷함 {n}%)" for w, n in peers.items()]}
             for s, peers in hits[i].items()] for i in range(len(items))]


def check(data: dict[str, Any], kit_dir: str | Path) -> dict[str, Any]:
    rules = load_rules(kit_dir)
    level = data.get("학교급", "")
    year = data.get("학년도")
    items = []
    same = overlaps(data.get("글", []), rules)
    why_same = rules.get("겹침_검사", {}).get("까닭", "다른 학생 글과 같거나 비슷한 문장")
    for it, ov in zip(data.get("글", []), same):
        n = count(it.get("글", ""), rules)
        lim = limit(level, it.get("영역", ""), rules)
        row = {k: it.get(k, "") for k in ("번호", "성명", "영역", "과목")} | n | {"한도": lim}
        if lim is not None and n["글자"] > lim:
            row["넘은글자"] = n["글자"] - lim
        row["확인"] = flags(it.get("글", ""), rules)
        if not clean(it.get("글", "")):
            row["확인"].append({"낱말": "", "까닭": "빈 글 — 쓸 내용이 아직 없음"})
        row["겹침"] = ov
        items.append(row)
    notes = []
    if level not in rules.get("한도", {}):
        notes.append(f"학교급 '{level}'의 한도를 모름 — 초등학교·중학교·고등학교 중 하나")
    if year is not None and year != rules["학년도"]:
        notes.append(f"규칙은 {rules['학년도']}학년도 기재요령 기준 — {year}학년도 기재요령의 한도를 확인해야 함")
    over = [i for i in items if "넘은글자" in i]
    flagged = [i for i in items if i["확인"]]
    return {"ok": not over and not notes, "학년도기준": rules["학년도"], "근거": rules["근거"],
            "글": items, "넘음": len(over), "확인": len(flagged),
            "겹침": sum(len(i["겹침"]) for i in items), "겹침_까닭": why_same, "알림": notes}


def paste_text(data: dict[str, Any], result: dict[str, Any]) -> str:
    """선생님이 한 칸씩 복사해 나이스에 붙여 넣는 글 — 머리줄(■ …)은 붙여 넣지 않는다."""
    blocks = []
    for it, r in zip(data.get("글", []), result["글"]):
        who = " ".join(x for x in (r["번호"] and f"{r['번호']}번", r["성명"]) if x)
        what = " ".join(x for x in (r["과목"], r["영역"]) if x)
        lim = f"/{r['한도']}자" if r["한도"] else ""
        head = f"■ {who} · {what} ({r['글자']}자{lim}, {r['바이트']:,}Byte)"
        if "넘은글자" in r:
            head += f" ※ {r['넘은글자']}자 넘음"
        if r.get("겹침"):
            head += f" ※ 다른 학생과 겹치는 문장 {len(r['겹침'])}개"
        blocks.append(head + "\n" + clean(it.get("글", "")))
    return "\n\n".join(blocks) + "\n"


def run(data_path: str | Path, kit_dir: str | Path, out_dir: str | Path | None = None) -> dict[str, Any]:
    data = json.loads(Path(data_path).read_text(encoding="utf-8"))
    result = check(data, kit_dir)
    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / PASTE_FILE).write_text(paste_text(data, result), encoding="utf-8")
        result["붙여넣기"] = str(out / PASTE_FILE)
    return result
