"""합성 씨앗 킷 — 명렬표(반 학생 명단 표)와 책상 이름표(한 사람 한 장)를 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_명렬표.py kits/명렬표

학교 서식을 가공하지 않는다. 모양(글자 크기·열 너비)은 이 생성기가 정한 것이다. 명렬표는 `번호`·`성명` 옆에 머리가 빈
점검 칸을 두어 과제 제출·동의서 회수·출석 확인 따위에 손으로 쓴다. 이름표는 `form_kit merge`로 명단 한 줄마다 한 장이고,
같은 명단으로 명렬표 한 장도 함께 나온다(상장 킷의 수상자 명단과 같은 방식). 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
DOTUM = "0"
BODY = "0"  # add_paragraph에 문단 모양을 주지 않으면 앞 문단 모양을 물려받는다 — 본문은 늘 "0"(양쪽)을 준다.

# 선생님 명단의 열 이름이 달라도 같은 자리에 — 표준 이름 → 흔한 열 이름들.
별칭 = {
    "성명": ["이름", "학생명", "학생 이름", "학생", "성함"],
    "번호": ["출석번호", "출석 번호", "번", "학생번호"],
    "학년반": ["학년 반", "학년/반", "학년_반"],  # "반"만 있는 열은 합치기로(학년+반)
}
합치기 = {"학년반": "{학년}학년 {반}반"}

# 명렬표 머리: 채우는 열은 번호·성명·비고, 그 사이 머리 없는 열 8개는 손으로 쓰는 점검 칸.
점검칸 = 8
명렬_머리 = ["번호", "성명", *[""] * 점검칸, "비고"]
명렬_너비 = [3, 6, *[2] * 점검칸, 5]
명렬_빈행 = 30  # 한 반 — 더 많으면 fill이 행을 늘린다


def _new():
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    face = doc.styles.fonts("HANGUL")[DOTUM].face
    run = {s: doc.styles.ensure_run(base_char_pr_id_ref="0", size=s, font=face, bold=b)
           for s, b in ((60, True), (24, False), (16, True), (10, False))}
    center = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="CENTER"))
    right = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="RIGHT"))
    return doc, run, center, right


def _gap(doc, n=1):
    for _ in range(n):
        doc.add_paragraph("", para_pr_id_ref=BODY)


def 명렬표(out: Path) -> dict:
    doc, run, center, right = _new()
    doc.add_paragraph("{{학년도}} {{학년반}} 명렬표", char_pr_id_ref=run[16], para_pr_id_ref=center)
    doc.add_paragraph("담임 {{담임}}", para_pr_id_ref=right)
    t = doc.add_table(명렬_빈행 + 1, len(명렬_머리))
    t.set_column_widths(명렬_너비)
    for c, h in enumerate(명렬_머리):
        if h:
            t.set_cell_text(0, c, h)
    t.set_header_rows(1)  # 명단이 쪽을 넘으면 다음 쪽에도 머리 행이 다시 나온다
    doc.save(out)
    return {"파일": out.name, "명단": {"학생": {"머리": ["번호", "성명", "비고"]}}}


def 이름표(out: Path) -> dict:
    doc, run, center, right = _new()
    _gap(doc, 4)
    doc.add_paragraph("{{학교명}}", char_pr_id_ref=run[24], para_pr_id_ref=center)
    _gap(doc, 2)
    doc.add_paragraph("{{학년반}}  {{번호}}번", char_pr_id_ref=run[24], para_pr_id_ref=center)
    _gap(doc, 2)
    doc.add_paragraph("{{성명}}", char_pr_id_ref=run[60], para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name,
            "일괄": {"파일이름": "{순번}_{학년반}_{성명}", "누구": ["학년반", "성명"],
                   "명단서식": "명렬표", "명단": "학생"}}


def main(kit_dir: str) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    forms = {
        "명렬표": 명렬표(root / "명렬표.hwpx"),
        "이름표": 이름표(root / "이름표.hwpx"),
    }
    kit = {"이름": "명렬표·이름표(표준 견본)",
           "설명": "합성 견본 서식 — 명렬표는 반 명단으로 채우고(form_fill), 이름표는 명단 한 줄마다 한 장(form_merge). "
                 "학교는 자기 서식에 {{자리표시}}를 적어 등록해 쓴다.",
           "별칭": 별칭, "합치기": 합치기, "서식": forms}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/kits/명렬표")
