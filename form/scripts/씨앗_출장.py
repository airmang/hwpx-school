"""합성 씨앗 킷 — 출장 서류 3종(출장 복명서, 여비 명세서, 연수 결과 보고서)을 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_출장.py kits/출장

교육청·학교 서식을 가공하지 않는다. 칸 이름은 출장 복명에 늘 나오는 항목(출장 기간·출장지·출장 목적·복명 내용…)으로만
짓고, 모양(표 배치·글꼴)은 이 생성기가 정한 것이다. 학교는 자기 서식을 `form_kit register`로 넣어 같은 칸 이름에 짝지어 쓴다
(skills/business-trip/SKILL.md "우리 학교 서식으로"). 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
DOTUM = "0"

TRAVELERS = ["소속", "직위", "성명", "비고"]
EXPENSES = ["일자", "구간", "교통수단", "운임", "일비", "식비", "숙박비", "계"]
# 열 너비(비율) — 같은 너비로 두면 좁은 열에서 글자가 한 자씩 줄바꿈된다.
TRAVELER_WIDTHS = [3, 2, 2, 3]
EXPENSE_WIDTHS = [15, 26, 21, 17, 15, 15, 17, 18]


def _new():
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    face = doc.styles.fonts("HANGUL")[DOTUM].face
    title = doc.styles.ensure_run(base_char_pr_id_ref="0", size=16, font=face, bold=True)
    center = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="CENTER"))
    return doc, title, center


def _title(doc, title, center, text):
    doc.add_paragraph(text, char_pr_id_ref=title, para_pr_id_ref=center)
    doc.add_paragraph("")


def _pairs(doc, rows: list[str], weights=(1, 3)):
    """이름표 | 빈칸 두 열 표."""
    t = doc.add_table(len(rows), 2)
    t.set_column_widths(list(weights))
    for r, label in enumerate(rows):
        t.set_cell_text(r, 0, label)
    return t


def _roster(doc, header: list[str], blank_rows: int, widths: list[int]):
    t = doc.add_table(blank_rows + 1, len(header))
    t.set_column_widths(widths)
    for c, h in enumerate(header):
        t.set_cell_text(0, c, h)
    return t


def _box(doc, label: str, height: int = 14000):
    """이름표 한 행 + 그 아래 넓은 빈칸 한 행(길: '이름표 > down')."""
    t = doc.add_table(2, 1)
    t.set_cell_text(0, 0, label)
    t.set_row_heights([1800, height])
    return t


def 출장복명서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "출장 복명서")
    doc.add_paragraph("출장자")
    _roster(doc, TRAVELERS, 2, TRAVELER_WIDTHS)
    doc.add_paragraph("")
    _pairs(doc, ["출장 근거", "출장 기간", "출장지", "출장 목적"])
    doc.add_paragraph("")
    _box(doc, "복명 내용")
    doc.add_paragraph("")
    _box(doc, "결과 및 활용 계획", 7000)
    doc.add_paragraph("")
    _pairs(doc, ["붙임"])
    doc.add_paragraph("")
    doc.add_paragraph("위와 같이 복명합니다.", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("복명자 {{복명자}} (서명)", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    return {
        "파일": out.name,
        "칸": {"출장근거": "출장 근거 > right", "출장기간": "출장 기간 > right", "출장지": "출장지 > right",
              "출장목적": "출장 목적 > right", "복명내용": "복명 내용 > down",
              "결과및활용": "결과 및 활용 계획 > down", "붙임": "붙임 > right"},
        "명단": {"출장자": {"머리": TRAVELERS}},
    }


def 여비명세서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "여비 명세서")
    _pairs(doc, ["소속", "직위", "성명", "출장 기간", "출장지"])
    doc.add_paragraph("")
    doc.add_paragraph("여비 내역 (단위: 원)")
    _roster(doc, EXPENSES, 3, EXPENSE_WIDTHS)
    doc.add_paragraph("")
    _pairs(doc, ["합계", "비고"])
    doc.add_paragraph("")
    doc.add_paragraph("위 금액을 청구합니다.", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("청구인 {{청구인}} (서명)", para_pr_id_ref=center)
    doc.save(out)
    return {
        "파일": out.name,
        "칸": {"소속": "소속 > right", "직위": "직위 > right", "성명": "성명 > right",
              "출장기간": "출장 기간 > right", "출장지": "출장지 > right",
              "합계": "합계 > right", "비고": "비고 > right"},
        "명단": {"여비": {"머리": EXPENSES}},
    }


def 연수결과보고서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "연수 결과 보고서")
    doc.add_paragraph("연수자")
    _roster(doc, TRAVELERS, 2, TRAVELER_WIDTHS)
    doc.add_paragraph("")
    _pairs(doc, ["연수명", "연수 기간", "연수 기관", "연수 장소", "이수 시간"])
    doc.add_paragraph("")
    _box(doc, "연수 내용", 12000)
    doc.add_paragraph("")
    _box(doc, "학교 적용 계획", 6000)
    doc.add_paragraph("")
    _pairs(doc, ["전달 연수", "붙임"])
    doc.add_paragraph("")
    doc.add_paragraph("위와 같이 연수 결과를 보고합니다.", para_pr_id_ref=center)
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    doc.add_paragraph("보고자 {{보고자}} (서명)", para_pr_id_ref=center)
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    return {
        "파일": out.name,
        "칸": {"연수명": "연수명 > right", "연수기간": "연수 기간 > right", "연수기관": "연수 기관 > right",
              "연수장소": "연수 장소 > right", "이수시간": "이수 시간 > right", "연수내용": "연수 내용 > down",
              "학교적용계획": "학교 적용 계획 > down", "전달연수": "전달 연수 > right", "붙임": "붙임 > right"},
        "명단": {"연수자": {"머리": TRAVELERS}},
    }


def main(kit_dir: str) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    forms = {
        "출장복명서": 출장복명서(root / "출장복명서.hwpx"),
        "여비명세서": 여비명세서(root / "여비명세서.hwpx"),
        "연수결과보고서": 연수결과보고서(root / "연수결과보고서.hwpx"),
    }
    kit = {"이름": "출장·연수 서류(표준 견본)",
           "설명": "합성 견본 서식 — 학교는 자기 학교·교육청 서식을 등록해 같은 칸 이름에 짝지어 쓴다.",
           "서식": forms}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/kits/출장")
