"""합성 씨앗 킷 — 교과 평가 계획서 서식 하나와 점검 규칙을 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_평가계획.py kits/평가계획

교육청·학교 평가계획 양식을 가공하지 않는다. 칸 이름은 평가계획에 늘 나오는 항목(평가 영역·반영 비율·성취기준·
채점 기준·미응시자 처리…)으로만 짓고, 모양은 이 생성기가 정한 것이다. 학교는 자기 양식을 `form_kit register`로 넣어 쓴다
(skills/assessment-plan/SKILL.md "우리 학교 양식으로"). 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.

점검 규칙에는 어느 학교에나 맞는 것만 넣는다(반영 비율 합 100, 성취기준이 평가에 이어짐, 채점 기준 배점 합 = 영역 만점,
빈칸, 요일). 수행평가 최소 비율처럼 해마다·교육청마다 다른 기준은 넣지 않는다 — 학교가 자기 킷에 더한다.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
DOTUM = "0"

AREAS = ["구분", "평가 영역", "반영 비율", "만점", "평가 시기"]
STANDARDS = ["성취기준", "평가 영역", "평가 방법"]
RUBRIC = ["평가 영역", "평가 요소", "채점 기준", "배점"]
RULES_LABELS = ["성취도 산출", "미응시자 처리", "학적 변동자 처리", "성적 확인 및 이의 신청"]


def _new():
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    face = doc.styles.fonts("HANGUL")[DOTUM].face
    title = doc.styles.ensure_run(base_char_pr_id_ref="0", size=16, font=face, bold=True)
    center = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="CENTER"))
    # 표 제목 줄은 다음 문단(표)과 같은 쪽에 — 제목만 쪽 끝에 남지 않게.
    caption = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", break_setting={"keep_with_next": True}))
    return doc, title, center, caption


def _pairs(doc, rows: list[str], weights=(1, 3)):
    t = doc.add_table(len(rows), 2)
    t.set_column_widths(list(weights))
    for r, label in enumerate(rows):
        t.set_cell_text(r, 0, label)
    return t


def _roster(doc, header: list[str], blank_rows: int = 4, weights: list[int] | None = None):
    t = doc.add_table(blank_rows + 1, len(header))
    if weights:
        t.set_column_widths(weights)
    for c, h in enumerate(header):
        t.set_cell_text(0, c, h)
    return t


def _box(doc, label: str):
    t = doc.add_table(2, 1)
    t.set_cell_text(0, 0, label)
    t.set_row_heights([1800, 9000])
    return t


def 평가계획서(out: Path) -> dict:
    doc, title, center, caption = _new()
    doc.add_paragraph("{{학년도}}학년도 {{학기}}학기 {{과목}} 평가 계획", char_pr_id_ref=title, para_pr_id_ref=center)
    doc.add_paragraph("")
    _pairs(doc, ["대상 학년", "주당 시수", "담당 교사"])
    doc.add_paragraph("")
    _box(doc, "평가 방침")
    doc.add_paragraph("")
    doc.add_paragraph("1. 평가 영역별 반영 비율", para_pr_id_ref=caption)
    _roster(doc, AREAS, weights=[2, 3, 2, 1, 2])
    doc.add_paragraph("")
    doc.add_paragraph("2. 성취기준과 평가 연계", para_pr_id_ref=caption)
    _roster(doc, STANDARDS, blank_rows=6, weights=[5, 2, 2])
    doc.add_paragraph("")
    doc.add_paragraph("3. 수행평가 채점 기준", para_pr_id_ref=caption)
    _roster(doc, RUBRIC, weights=[2, 2, 5, 1])
    doc.add_paragraph("")
    doc.add_paragraph("4. 성적 처리", para_pr_id_ref=caption)
    _pairs(doc, RULES_LABELS)
    doc.save(out)
    table = {"머리": ["평가 영역", ["반영 비율", "반영비율", "비율"]]}
    return {
        "파일": out.name,
        "칸": {"대상학년": "대상 학년 > right", "주당시수": "주당 시수 > right", "담당교사": "담당 교사 > right",
              "평가방침": "평가 방침 > down", "성취도산출": "성취도 산출 > right",
              "미응시자처리": "미응시자 처리 > right", "학적변동자처리": "학적 변동자 처리 > right",
              "이의신청": "성적 확인 및 이의 신청 > right"},
        "명단": {"평가영역": {"머리": AREAS}, "성취기준": {"머리": STANDARDS}, "채점기준": {"머리": RUBRIC}},
        "점검": [
            {"종류": "합계", "이름": "반영 비율 합계", "표": table, "값열": ["반영 비율", "반영비율", "비율"],
             "이름열": "평가 영역", "목표": 100},
            {"종류": "빈칸없음", "이름": "평가 영역 빈칸", "표": table, "이름열": "평가 영역",
             "열": [["반영 비율", "반영비율", "비율"], "만점", ["평가 시기", "시기"]]},
            {"종류": "성취기준", "이름": "성취기준 연계",
             "표": {"머리": ["성취기준", ["평가 영역", "연계 평가"]]},
             "코드열": "성취기준", "연계열": ["평가 영역", "연계 평가"],
             "영역": {"표": table, "이름열": "평가 영역"}},
            {"종류": "묶음합계", "이름": "채점 기준 배점 합", "표": {"머리": ["평가 영역", "평가 요소", "배점"]},
             "묶음열": "평가 영역", "값열": "배점",
             "대조": {"표": {"머리": ["평가 영역", "만점"]}, "이름열": "평가 영역", "값열": "만점"}},
            {"종류": "칸채움", "이름": "성적 처리 항목", "칸": RULES_LABELS},
            {"종류": "남은말", "이름": "남은 자리표시", "말": ["{{", "}}", "○○"]},
            {"종류": "요일", "이름": "날짜와 요일"},
        ],
    }


def main(kit_dir: str) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    kit = {"이름": "교과 평가 계획(표준 견본)",
           "설명": "합성 견본 서식 — 학교는 자기 평가계획 양식을 등록해 같은 칸 이름에 짝지어 쓴다. "
                   "'점검'은 다 쓴 계획서를 읽기만 하고 숫자·빠짐을 본다.",
           "서식": {"평가계획서": 평가계획서(root / "평가계획서.hwpx")}}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/kits/평가계획")
