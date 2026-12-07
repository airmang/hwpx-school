"""나이스(NEIS) 붙여넣기 글 — 학생부 문구의 글자 수·바이트를 세고, 한도와 '직접 봐야 할 곳'을 짚는다.

학생부(세특·창체·행특 …)는 한/글이 아니라 나이스 화면에 붙여 넣는다. 문구를 쓰는 일(판단)은
skills/student-records가 하고, 여기서는 세기와 찾기만 한다(AGENTS.md 헌법 2). 한도·낱말 목록은 킷의
`나이스규칙.json`(데이터)에 있고, 그해 기재요령이 바뀌면 그 파일만 고친다.

    {"학교급": "중학교", "학년도": 2026, "글": [
        {"번호": "1", "성명": "김○○", "영역": "세특", "과목": "국어", "글": "…"}]}

고치지 않는다 — 넘은 글자·걸린 낱말을 보고만 한다. 최종 숫자는 나이스 화면이 정한다.
"""

from __future__ import annotations

import json
import re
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
                out.append({"낱말": word, "까닭": group["까닭"]})
    for pat, why in rules.get("확인할_꼴", {}).items():
        for m in re.finditer(pat, t):
            out.append({"낱말": m.group(0), "까닭": why})
    return out


def check(data: dict[str, Any], kit_dir: str | Path) -> dict[str, Any]:
    rules = load_rules(kit_dir)
    level = data.get("학교급", "")
    year = data.get("학년도")
    items = []
    for it in data.get("글", []):
        n = count(it.get("글", ""), rules)
        lim = limit(level, it.get("영역", ""), rules)
        row = {k: it.get(k, "") for k in ("번호", "성명", "영역", "과목")} | n | {"한도": lim}
        if lim is not None and n["글자"] > lim:
            row["넘은글자"] = n["글자"] - lim
        row["확인"] = flags(it.get("글", ""), rules)
        if not clean(it.get("글", "")):
            row["확인"].append({"낱말": "", "까닭": "빈 글 — 쓸 내용이 아직 없음"})
        items.append(row)
    notes = []
    if level not in rules.get("한도", {}):
        notes.append(f"학교급 '{level}'의 한도를 모름 — 초등학교·중학교·고등학교 중 하나")
    if year is not None and year != rules["학년도"]:
        notes.append(f"규칙은 {rules['학년도']}학년도 기재요령 기준 — {year}학년도 기재요령의 한도를 확인해야 함")
    over = [i for i in items if "넘은글자" in i]
    flagged = [i for i in items if i["확인"]]
    return {"ok": not over and not notes, "학년도기준": rules["학년도"], "근거": rules["근거"],
            "글": items, "넘음": len(over), "확인": len(flagged), "알림": notes}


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
