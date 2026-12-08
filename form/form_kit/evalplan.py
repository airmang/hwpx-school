"""교과 평가 계획서 — 학교(교육청) 빈 양식 + 정리한 계획 글(.md) → 채움본 .hwpx.

채우기와 정리는 python-hwpx-automation의 평가계획 엔진(`hwpx_automation.office.evalplan`)이 한다:
`fill_evalplan(phase="all")`이 운영 계획표·성취기준·성취수준·성취율·반영 비율·세부 채점 기준·글 칸을 채우고,
`finalize_evalplan`이 제목·담당 교사·정의적 능력 표를 채우고 양식의 안내 글(빨간 글씨·보기 제목)을 걷어 낸다.
이 모듈은 그 둘을 잇고, 선생님이 직접 봐야 할 곳(못 채운 칸·남은 (**) 자리·엔진이 미룬 절)을 모아 돌려준다.

계획 글의 꼴(Ⅰ. 교수학습 운영 계획 표, ### 1. ~ ### 11. 절, §7 세부 채점 기준 표)은 skills/assessment-plan/계획글_꼴.md.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from hwpx.document import HwpxDocument
from hwpx_automation.office.evalplan import (
    fill_evalplan,
    finalize_evalplan,
    parse_review_file,
)

# 글 칸(절)에 들어가는 값 — 마크다운 굵게(**…**)는 한/글에 별표로 찍히므로 걷어 낸다.
# 채점 기준 표의 '**3**' 같은 배점 표시는 엔진이 읽으므로 건드리지 않는다.
_PROSE = ("purposes", "directions", "policies", "affective", "absentee", "cautions", "analysis")
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _skipped(name: str, part: dict[str, Any]) -> list[str]:
    return [f"{name}: {s}" for s in part.get("skipped", []) or []]


def build(blank: str | Path, plan_md: str | Path, out: str | Path) -> dict[str, Any]:
    blank, plan_md, out = Path(blank), Path(plan_md), Path(out)
    if not blank.exists():
        raise FileNotFoundError(2, "없음", str(blank))
    content = parse_review_file(plan_md)
    for key in _PROSE:
        setattr(content, key, _BOLD.sub(r"\1", getattr(content, key)))
    if not (content.schedule or content.achievement_std or content.rubrics):
        return {"ok": False, "까닭": "계획 글을 읽지 못함",
                "기술": "Ⅰ. 교수학습 운영 계획 표, ### 4. 성취기준, ### 7. 세부 기준을 하나도 찾지 못했다"}

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".채우는중.hwpx")
    hwp = out.with_name(out.stem + ".양식.hwpx")
    if blank.suffix.lower() == ".hwp":  # .hwp 양식은 HWPX로 바꿔 넣는다(원본은 그대로)
        HwpxDocument.open(str(blank)).save(str(hwp))
        blank = hwp
    try:
        filled = fill_evalplan(blank, content, output=str(tmp), phase="all")
        if not filled.get("ok") or not tmp.exists():
            return {"ok": False, "까닭": "양식을 채우지 못함", "기술": str(filled.get("openSafety", ""))[:500]}
        data, fin = finalize_evalplan(tmp.read_bytes(), content)
    finally:
        tmp.unlink(missing_ok=True)
        hwp.unlink(missing_ok=True)
    out.write_bytes(data)

    rep = filled.get("content_report", {})
    look: list[str] = []
    for name, part in (("운영 계획", rep.get("schedule", {})), ("성취기준", rep.get("achievement", {})),
                       ("성취수준", rep.get("levels", {})), ("세부 기준", rep.get("rubrics", {})),
                       ("반영 비율", rep.get("ratio", {})), ("글 칸", rep.get("sections", {}))):
        look += _skipped(name, part)
    if rep.get("sections", {}).get("deferred"):
        look.append("11. 평가 결과 분석·활용 절은 양식 그대로 두었습니다 — 한/글에서 직접 써 주세요.")
    for left in fin.get("placeholders_left", []) or []:
        look.append(f"(**) 자리가 남았습니다: {left[:60]}")
    look += [f"정리: {s}" for s in fin.get("skipped", []) or []]
    return {
        "ok": True, "파일": str(out), "제목": content.title, "담당교사": content.teacher,
        "채운것": {
            "운영계획_행": rep.get("schedule", {}).get("rows", 0),
            "성취기준": rep.get("achievement", {}).get("n", 0),
            "세부기준_영역": rep.get("rubrics", {}).get("filled", 0),
            "반영비율_행": rep.get("ratio", {}).get("rows_filled", 0),
            "글칸": rep.get("sections", {}).get("filled", 0),
            "지운_안내글": fin.get("deleted", 0),
        },
        "확인할곳": look,
    }
