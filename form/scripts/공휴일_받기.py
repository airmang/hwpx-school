"""form_kit/공휴일.json 만들기 — 대한민국 공휴일·대체공휴일(설·추석 음력 포함)을 해마다 미리 적어 둔다.

학교 PC는 인터넷이 막힐 수 있어 실행 중에 내려받지 않는다. 정부가 임시공휴일을 정하거나 새 해가 필요하면
이 스크립트를 다시 돌린다(python-holidays, MIT):

    uv run --with holidays python scripts/공휴일_받기.py 2024 2035
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import holidays

first, last = (int(x) for x in sys.argv[1:3]) if len(sys.argv) > 2 else (2024, 2035)
days: dict[str, str] = {}
for y in range(first, last + 1):
    for d, name in sorted(holidays.KR(years=y, language="ko").items()):
        days[d.isoformat()] = name
out = Path(__file__).resolve().parent.parent / "form_kit" / "공휴일.json"
out.write_text(json.dumps({"출처": f"python-holidays {holidays.__version__} (MIT), KR",
                           "해": [first, last], "날": days}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(out, len(days))
