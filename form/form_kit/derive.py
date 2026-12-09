"""따라 채우기 — 값을 주지 않은 글 속 자리를 다른 값(학교명·학교급)에서 만든다.

견본 서식의 보기 글(○ ○ 중 학 교 장, OO고-2026-, ○○중학교 ○○부)은 한 학교급을 박아 둔 글이라, 초등학교 선생님이
학교명만 주면 '중학교장'이 그대로 인쇄된다. 킷(kit.json) "따라채움"에 규칙을 적어 두면 비어 있는 자리를 그 값에 맞춰 채운다.
어느 자리를 무엇에서 만들지는 킷(데이터)이 정하고, 여기서는 틀에 값을 넣기만 한다(AGENTS.md 헌법 2).

    "따라채움": [
      {"자리": "학교명", "틀": "○○{학교급|학교급}"},              # 학교급 '초'만 알아도 ○○초등학교
      {"자리": "학교장", "틀": "{학교명}장", "띄움": true},       # 가 나 초 등 학 교 장
      {"자리": "사안번호", "바꿈": {"OO고": "{학교명|약칭}"}},     # 기본값 글 속 'OO고'만 가나초로
      {"자리": "부서", "틀": "{학교명} {담당부서}", "보기": {"담당부서": "○○부"}}
    ]

- 규칙은 적힌 차례로 돈다. 앞에서 만든 값은 뒤 규칙이 쓴다(학교급 → 학교명 → 학교장).
- 선생님이 그 자리에 값을 주었으면 건드리지 않는다. 틀이 가리키는 값이 하나도 없으면(모두 기본값뿐) 만들지 않는다 — 견본 글이 남는다.
- 틀 속 {이름}이 비면 규칙의 "보기", 그다음 서식 "기본값"을 쓴다. {이름|거르개}: 학교급(초→초등학교), 약칭(가나초등학교→가나초).
"""

from __future__ import annotations

import re
from typing import Any

REF = re.compile(r"\{([^{}|]+)(?:\|([^{}]+))?\}")

LEVELS = {"초": "초등학교", "초등": "초등학교", "초등학교": "초등학교",
          "중": "중학교", "중학": "중학교", "중학교": "중학교",
          "고": "고등학교", "고등": "고등학교", "고등학교": "고등학교"}


def school_level(text: str) -> str:
    """'초'·'초등'·'초등학교' → '초등학교'. 모르는 말(특수학교 등)은 그대로 둔다."""
    t = re.sub(r"\s+", "", text)
    return LEVELS.get(t, t)


def short_name(school: str) -> str:
    """사안번호·문서번호에 쓰는 학교 약칭 — 가나초등학교→가나초, 가나중학교→가나중, 가나고등학교→가나고."""
    s = re.sub(r"\s+", "", school)
    for full, short in (("초등학교", "초"), ("중학교", "중"), ("고등학교", "고")):
        if s.endswith(full):
            return s[: -len(full)] + short
    return s[:-2] if s.endswith("학교") and len(s) > 2 else s


FILTERS = {"학교급": school_level, "약칭": short_name}


def inputs(rules: list[dict[str, Any]]) -> list[str]:
    """규칙이 읽는 값 이름 — 서식에 그 자리가 없어도(회의록의 학교명·학교급) 받는 이름이다."""
    names: list[str] = []
    for rule in rules:
        for text in [rule.get("틀", ""), *rule.get("바꿈", {}).values()]:
            names += [m.group(1) for m in REF.finditer(text) if m.group(1) not in names]
    return names


def derive(rules: list[dict[str, Any]], values: dict[str, str], defaults: dict[str, str]) -> dict[str, str]:
    """비어 있는 자리 가운데 규칙으로 만들 수 있는 것을 만들어 {자리: 글}로 돌려준다(values는 바꾸지 않는다)."""
    known = {k: v for k, v in values.items() if v.strip()}
    made: dict[str, str] = {}
    for rule in rules:
        key = rule["자리"]
        if key in known:
            continue
        texts = [rule.get("틀", ""), *rule.get("바꿈", {}).values()]
        if not any(m.group(1) in known for t in texts for m in REF.finditer(t)):
            continue

        def put(m: re.Match[str], rule: dict[str, Any] = rule) -> str:
            name, filt = m.group(1), m.group(2)
            v = known.get(name) or rule.get("보기", {}).get(name) or defaults.get(name, "")
            return FILTERS[filt](v) if filt else v

        if "틀" in rule:
            out = REF.sub(put, rule["틀"])
        else:
            out = defaults.get(key, "")
            for old, new in rule["바꿈"].items():
                out = out.replace(old, REF.sub(put, new))
        if rule.get("띄움"):  # 학교장 줄은 글자 사이를 띄운다(가 나 초 등 학 교 장)
            out = " ".join(re.sub(r"\s+", "", out))
        known[key] = made[key] = out
    return made
