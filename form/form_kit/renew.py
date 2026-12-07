"""전년도 문서 갱신 — 작년 한/글 문서(.hwp/.hwpx)의 해·날짜·이름을 바꾸고, 바꾸지 못한 옛 값과 맞지 않는 요일을 찾는다.

무엇을 무엇으로 바꿀지(바꿀 목록)는 스킬이 문서를 읽고 정한다. 여기서는 한/글 "모두 바꾸기"처럼 본문·표·글상자·머리말까지
바꾸고(python-hwpx `doc.text.replace(everywhere=True)`), 저장한 뒤 다시 읽어 남은 것을 보고한다.

    규칙 = {"바꾸기": [{"찾기": "2026학년도", "바꿀글": "2027학년도"},
                     {"찾기": "2026\\.\\s*3\\.\\s*2\\.", "바꿀글": "2027. 3. 2.", "정규식": true}],
           "옛값": ["2026", "김○○"]}   # 다 바꾼 뒤에도 남아 있으면 알릴 글
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

from . import open_form

WEEKDAYS = "월화수목금토일"
# 2027. 3. 15.(월) · 2027.3.15(월) · 2027. 3. 15. (월요일)
DATE_WITH_DAY = re.compile(r"(?P<y>\d{4})\s*\.\s*(?P<m>\d{1,2})\s*\.\s*(?P<d>\d{1,2})\s*\.?\s*\(\s*(?P<w>[월화수목금토일])(?:요일)?\s*\)")


def _snippet(text: str, start: int, end: int, pad: int = 18) -> str:
    return text[max(0, start - pad):end + pad].replace("\n", " ").strip()


def weekday_mismatches(text: str) -> list[dict[str, str]]:
    """날짜와 괄호 속 요일이 맞지 않는 곳 — 해를 바꾸면 요일이 하루~이틀 밀린다."""
    out = []
    for m in DATE_WITH_DAY.finditer(text):
        try:
            day = dt.date(int(m["y"]), int(m["m"]), int(m["d"]))
        except ValueError:
            out.append({"글": m.group(0), "까닭": "없는 날짜", "앞뒤": _snippet(text, m.start(), m.end())})
            continue
        right = WEEKDAYS[day.weekday()]
        if right != m["w"]:
            out.append({"글": m.group(0), "까닭": f"{right}요일이어야 함", "맞는요일": right,
                        "앞뒤": _snippet(text, m.start(), m.end())})
    return out


def leftovers(text: str, olds: list[str]) -> list[dict[str, Any]]:
    out = []
    for old in olds:
        hits = [m for m in re.finditer(re.escape(old), text)]
        if hits:
            out.append({"글": old, "개수": len(hits), "앞뒤": [_snippet(text, m.start(), m.end()) for m in hits[:5]]})
    return out


def renew(src: str | Path, rules: dict[str, Any], output: str | Path) -> dict[str, Any]:
    doc = open_form(src)
    done: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    for rule in rules.get("바꾸기", []):
        find, repl = rule.get("찾기", ""), rule.get("바꿀글", "")
        if not find:
            continue
        try:
            n = doc.text.replace(find, repl, regex=bool(rule.get("정규식")), everywhere=True)
        except Exception as e:  # noqa: BLE001 — 잘못된 정규식 등은 그 규칙만 실패로 보고한다
            failed.append({"찾기": find, "까닭": str(e)})
            continue
        done.append({"찾기": find, "바꿀글": repl, "개수": n})
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    text = open_form(out).text.plain(include_tables=True)
    return {
        "ok": not failed,
        "output": str(out),
        "바꿈": done,
        "못찾음": [d["찾기"] for d in done if d["개수"] == 0],
        "실패": failed,
        "남은옛값": leftovers(text, list(rules.get("옛값", []))),
        "요일확인": weekday_mismatches(text),
        "visualComplete": None,
    }


def survey(src: str | Path) -> dict[str, Any]:
    """바꿀 목록을 짜기 위한 읽기 — 문서 글, 나오는 해(4자리)와 횟수, 날짜·요일 불일치."""
    text = open_form(src).text.plain(include_tables=True)
    years: dict[str, int] = {}
    for m in re.finditer(r"(?<!\d)(19|20)\d{2}(?!\d)", text):
        years[m.group(0)] = years.get(m.group(0), 0) + 1
    return {"ok": True, "해": dict(sorted(years.items())), "요일확인": weekday_mismatches(text), "글": text}
