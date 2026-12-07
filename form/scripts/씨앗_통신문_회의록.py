"""합성 씨앗 킷 — 가정통신문(회신서 있음·없음)과 회의록 서식을 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_통신문_회의록.py kits

학교 서식을 가공하지 않는다. 학교는 자기 학교 가정통신문·회의록 서식을 `form_kit register`로 넣어 쓴다
(skills/home-letter, skills/meeting-minutes). 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다(씨앗_학교폭력과 같은 도구).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 씨앗_학교폭력 import _box, _caption, _new, _pairs, _roster, _title  # noqa: E402

CUT = "- - - - - - - - - - - - - - - - - - 자 르 는 선 - - - - - - - - - - - - - - - - - -"


def _letter(doc, title, bold, center):
    doc.add_paragraph("{{학교명}}", char_pr_id_ref=bold, para_pr_id_ref=center)
    _title(doc, title, center, "가정통신문")
    _pairs(doc, bold, ["발행일", "담당(연락처)"], weights=(1, 3))
    doc.add_paragraph("")
    doc.add_paragraph("{{제목}}", char_pr_id_ref=bold, para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("{{본문}}")
    doc.add_paragraph("")
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    doc.add_paragraph("{{학교명}}장", char_pr_id_ref=bold, para_pr_id_ref=center)


LETTER_FIELDS = {"발행일": "발행일 > right", "담당": "담당(연락처) > right"}


def 가정통신문(out: Path) -> dict:
    doc, title, bold, center = _new()
    _letter(doc, title, bold, center)
    doc.save(out)
    return {"파일": out.name, "칸": dict(LETTER_FIELDS)}


def 가정통신문_회신서(out: Path) -> dict:
    doc, title, bold, center = _new()
    _letter(doc, title, bold, center)
    doc.add_paragraph("")
    doc.add_paragraph(CUT, para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("{{회신제목}}", char_pr_id_ref=bold, para_pr_id_ref=center)
    doc.add_paragraph("")
    _pairs(doc, bold, ["학년 반 번호", "학생 성명", "회신 내용", "보호자 성명"], weights=(1, 3))
    doc.add_paragraph("")
    doc.add_paragraph("{{회신안내}}")
    doc.add_paragraph("")
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name, "칸": {**LETTER_FIELDS, "학년반번호": "학년 반 번호 > right",
                                    "학생성명칸": "학생 성명 > right", "회신내용": "회신 내용 > right",
                                    "보호자성명칸": "보호자 성명 > right"}}


ATTEND = ["소속", "직위", "성명", "서명"]


def 회의록(out: Path) -> dict:
    doc, title, bold, center = _new()
    _title(doc, title, center, "{{제목}}")
    _pairs(doc, bold, ["회의명", "일시", "장소", "참석", "불참"])
    doc.add_paragraph("")
    # 빈 회의록이 한 쪽에 들게 칸은 낮게 둔다 — 글이 차면 한/글이 칸을 늘린다.
    _box(doc, "안건", 3600)
    doc.add_paragraph("")
    _box(doc, "협의 내용", 9000)
    doc.add_paragraph("")
    _box(doc, "결정 사항", 4500)
    doc.add_paragraph("")
    _pairs(doc, bold, ["작성자", "확인자"])
    doc.add_paragraph("")
    _caption(doc, "참석자 확인")
    _roster(doc, ATTEND, blank_rows=3)
    doc.save(out)
    return {"파일": out.name,
            "칸": {"회의명": "회의명 > right", "일시": "일시 > right", "장소": "장소 > right",
                  "참석": "참석 > right", "불참": "불참 > right", "안건": "안건 > down",
                  "협의내용": "협의 내용 > down", "결정사항": "결정 사항 > down",
                  "작성자": "작성자 > right", "확인자": "확인자 > right"},
            "명단": {"참석자": {"머리": ATTEND}}}


def main(root: str) -> None:
    root_dir = Path(root)
    kits = {
        "가정통신문": ("가정통신문(표준 견본)", {"가정통신문": 가정통신문, "가정통신문_회신서": 가정통신문_회신서}),
        "회의록": ("회의록(표준 견본)", {"회의록": 회의록}),
    }
    for kit_name, (label, forms) in kits.items():
        d = root_dir / kit_name
        d.mkdir(parents=True, exist_ok=True)
        specs = {name: make(d / f"{name}.hwpx") for name, make in forms.items()}
        kit = {"이름": label, "설명": "합성 견본 서식 — 학교는 자기 학교 서식을 등록해 같은 칸 이름에 짝지어 쓴다.",
               "서식": specs}
        (d / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "kits")
