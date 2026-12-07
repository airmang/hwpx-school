"""합성 씨앗 킷 — 학생부 문구 검토표 서식을 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_학생부.py kits/학생부

학생부 문구는 나이스에 붙여 넣는다(form_kit neis). 검토표는 그 문구를 학년·교과 협의회에서 함께 읽고
고칠 곳을 적는 한/글 표다 — 한 사람에 한 행, 사람 수만큼 행이 는다. 모양은 이 생성기가 정한 것이고,
학교에 정해진 검토표가 있으면 `form_kit register`로 넣어 같은 칸 이름에 짝짓는다.
`나이스규칙.json`(그해 기재요령 한도·확인 낱말)은 생성기가 아니라 손으로 고치는 데이터다.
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
ROSTER = ["번호", "성명", "과목", "문구", "글자 수", "고칠 점"]


def 검토표(out: Path) -> dict:
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    face = doc.styles.fonts("HANGUL")[DOTUM].face
    title = doc.styles.ensure_run(base_char_pr_id_ref="0", size=16, font=face, bold=True)
    center = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="CENTER"))
    doc.add_paragraph("{{제목}}", char_pr_id_ref=title, para_pr_id_ref=center)
    doc.add_paragraph("")
    info = doc.add_table(2, 4)
    info.set_column_widths([1, 2, 1, 2])
    for r, (a, b) in enumerate([("학년도", "학년반"), ("영역", "작성자")]):
        info.set_cell_text(r, 0, a)
        info.set_cell_text(r, 2, b)
    doc.add_paragraph("")
    roster = doc.add_table(4, len(ROSTER))
    roster.set_column_widths([1, 2, 2, 12, 2, 3])
    roster.set_header_rows(1)  # 첫 행을 제목 줄로 — 한 반이 여러 쪽으로 넘어가도 쪽마다 머리 행이 다시 나온다
    for c, h in enumerate(ROSTER):
        roster.set_cell_text(0, c, h)
    doc.add_paragraph("")
    doc.add_paragraph("※ 이 표는 검토용입니다. 나이스에는 '나이스_붙여넣기' 글을 붙여 넣고, 나이스 화면의 글자 수를 최종으로 봅니다.")
    doc.save(out)
    return {
        "파일": out.name,
        "칸": {"학년도": "학년도 > right", "학년반": "학년반 > right", "영역": "영역 > right", "작성자": "작성자 > right"},
        "명단": {"학생": {"머리": ROSTER}},
    }


def main(kit_dir: str) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    kit = {"이름": "학생부 문구(표준 견본)",
           "설명": "합성 견본 검토표 — 나이스에 붙여 넣기 전에 학년·교과 협의회에서 함께 읽는다. 한도·확인 낱말은 나이스규칙.json.",
           "서식": {"검토표": 검토표(root / "검토표.hwpx")}}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "kits/학생부")
