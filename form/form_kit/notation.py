"""표기 규칙(데이터 `kits/기안/표기규칙.json`)에 걸린 글 찾기 — 기안 본문 검사(`gian-check`)가 쓴다. 고치지 않는다."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .renew import _snippet

NOTATION_FILE = Path(__file__).resolve().parents[1] / "kits" / "기안" / "표기규칙.json"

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
