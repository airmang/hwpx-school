"""합성 씨앗 킷 — 상장·임명장(한 사람 한 장)과 수상자 명단을 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_상장.py kits/상장

학교 상장 원본을 가공하지 않는다. 모양(글자 크기·가운데 정렬)은 이 생성기가 정한 것이고, 학교는 자기 상장 서식에
`{{수상자}}`처럼 자리표시를 적어 `form_kit register`로 넣어 쓴다(skills/award-batch/SKILL.md "우리 학교 상장으로").
다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
DOTUM = "0"

# 선생님 명단의 열 이름이 달라도 같은 자리에 — 표준 이름 → 흔한 열 이름들.
별칭 = {
    "수상자": ["성명", "이름", "학생명", "학생 이름", "수상자명"],
    "성명": ["수상자", "이름", "학생명", "학생 이름"],
    "학년반": ["학년 반", "학년/반", "학년_반"],
    "상명": ["상", "수상", "수상명", "등급", "상 이름"],
    "대회명": ["대회", "행사명", "행사", "부문"],
    "직위": ["임원", "역할", "직책"],
}
합치기 = {"학년반": "{학년}학년 {반}반"}
# 서식이 이미 "제 … 호"를 적어 두었으니, 값에 붙어 온 "제"·"호"는 뗀다("제2026-15호" → "2026-15").
다듬기 = {"상장번호": ["제", "호"], "임명번호": ["제", "호"]}


def _new():
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    face = doc.styles.fonts("HANGUL")[DOTUM].face
    run = {s: doc.styles.ensure_run(base_char_pr_id_ref="0", size=s, font=face, bold=b)
           for s, b in ((36, True), (16, True), (14, False), (12, False))}
    center = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="CENTER"))
    right = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="RIGHT"))
    return doc, run, center, right


# add_paragraph에 문단 모양을 주지 않으면 앞 문단의 모양(가운데·오른쪽)을 물려받는다 — 본문은 늘 "0"(양쪽)을 준다.
BODY = "0"


def _gap(doc, n=1, para=BODY):
    for _ in range(n):
        doc.add_paragraph("", para_pr_id_ref=para)


def 상장(out: Path) -> dict:
    doc, run, center, right = _new()
    doc.add_paragraph("제 {{상장번호}} 호", char_pr_id_ref=run[12], para_pr_id_ref=BODY)
    _gap(doc, 2)
    doc.add_paragraph("상    장", char_pr_id_ref=run[36], para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("{{상명}}", char_pr_id_ref=run[16], para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("{{학년반}}  {{수상자}}", char_pr_id_ref=run[16], para_pr_id_ref=right)
    _gap(doc, 2)
    doc.add_paragraph("{{내용}}", char_pr_id_ref=run[14], para_pr_id_ref=BODY)
    _gap(doc, 3)
    doc.add_paragraph("{{수여일}}", char_pr_id_ref=run[14], para_pr_id_ref=center)
    _gap(doc, 2)
    doc.add_paragraph("{{학교장}}", char_pr_id_ref=run[16], para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name,
            "일괄": {"파일이름": "{순번}_{학년반}_{수상자}", "누구": ["학년반", "수상자"],
                   "명단서식": "수상자명단", "명단": "수상자"}}


def 임명장(out: Path) -> dict:
    doc, run, center, right = _new()
    doc.add_paragraph("제 {{임명번호}} 호", char_pr_id_ref=run[12], para_pr_id_ref=BODY)
    _gap(doc, 2)
    doc.add_paragraph("임 명 장", char_pr_id_ref=run[36], para_pr_id_ref=center)
    _gap(doc, 2)
    doc.add_paragraph("{{학년반}}  {{성명}}", char_pr_id_ref=run[16], para_pr_id_ref=right)
    _gap(doc, 2)
    doc.add_paragraph("{{내용}}", char_pr_id_ref=run[14], para_pr_id_ref=BODY)
    _gap(doc)
    doc.add_paragraph("직  위: {{직위}}", char_pr_id_ref=run[14], para_pr_id_ref=BODY)
    doc.add_paragraph("임  기: {{임기}}", char_pr_id_ref=run[14], para_pr_id_ref=BODY)
    _gap(doc, 3)
    doc.add_paragraph("{{임명일}}", char_pr_id_ref=run[14], para_pr_id_ref=center)
    _gap(doc, 2)
    doc.add_paragraph("{{학교장}}", char_pr_id_ref=run[16], para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name, "일괄": {"파일이름": "{순번}_{학년반}_{성명}", "누구": ["학년반", "성명"]}}


ROSTER = ["연번", "학년반", "성명", "상명", "비고"]


def 수상자명단(out: Path) -> dict:
    doc, run, center, right = _new()
    doc.add_paragraph("{{대회명}} 수상자 명단", char_pr_id_ref=run[16], para_pr_id_ref=center)
    _gap(doc)
    t = doc.add_table(4, len(ROSTER))
    t.set_column_widths([1, 2, 2, 3, 2])
    for c, h in enumerate(ROSTER):
        t.set_cell_text(0, c, h)
    _gap(doc)
    doc.add_paragraph("{{수여일}}", para_pr_id_ref=right)
    doc.save(out)
    return {"파일": out.name, "명단": {"수상자": {"머리": ROSTER}}}


def main(kit_dir: str) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    forms = {
        "상장": 상장(root / "상장.hwpx"),
        "임명장": 임명장(root / "임명장.hwpx"),
        "수상자명단": 수상자명단(root / "수상자명단.hwpx"),
    }
    kit = {"이름": "상장·임명장 일괄(표준 견본)",
           "설명": "합성 견본 서식 — 명단 한 줄마다 한 장. 학교는 자기 상장 서식에 {{자리표시}}를 적어 등록해 쓴다.",
           "별칭": 별칭, "합치기": 합치기, "다듬기": 다듬기, "서식": forms}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/kits/상장")
