"""렌더 없이 조판(브라우저) — 꼬리말 총쪽수를 한/글 자동 번호 '전체 쪽 수'로(slots.auto_total_pages).

브라우저(Pyodide)에는 한/글 렌더 루프가 없어 꼬리말 '(N쪽 중 M쪽)'의 N이 양식 숫자 그대로 남았다('(1쪽 중 2쪽)').
auto_total_pages는 그 숫자를 TOTAL_PAGE 자동 번호로 바꾼다 — 한/글이 열 때 스스로 센다.
"""

import dataclasses
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument
from hwpx.oxml.paragraph import HwpxOxmlParagraph

from exam_kit.compose import compose
from exam_kit.kit import load_kit
from exam_kit.prepare import finalize_form, prepare_document
from exam_kit.scan import scan_markdown
from exam_kit.slots import _slot_paragraphs, auto_total_pages, fill_slots, fill_total_pages, pages_filled, read_total_pages
from exam_kit.verify import verify_document

pytestmark = pytest.mark.skipif(not hasattr(HwpxOxmlParagraph, "add_auto_number"),
                                reason="python-hwpx paragraph.add_auto_number(7.3~)이 필요하다")

킷 = Path(__file__).resolve().parents[1] / "kits" / "synthetic"
서식 = 킷 / "synthetic_form.hwpx"
원고 = Path(__file__).parent / "fixtures" / "합성서식_6문항.md"


def _footer(doc, kit):
    slot = next(s for s in kit.text_slots if s["name"] == "총쪽수")
    return _slot_paragraphs(doc, kit, slot["where"])


def _numbers(p) -> list[str]:
    return [it.object.kind for run in p.runs for it in run.content if it.kind == "auto_number"]


def _browser_compose(kit, out: Path) -> Path:
    """hwpx-web 브리지(compose_exam)와 같은 차례 — 렌더 없이 준비·채움·조판·마무리."""
    s = scan_markdown(원고.read_text(encoding="utf-8"), kit.front_matter)
    doc, prep = prepare_document(서식, kit)
    fill_slots(doc, kit, s.front, question_count=len(s.questions), total_points=sum(q.points or 0 for q in s.questions))
    assert auto_total_pages(doc, kit) == []
    prep = prep.refresh(doc)
    compose(doc, s, kit, answer_key=False, image_root=out.parent)
    finalize_form(doc, kit, prep)
    doc.save(str(out))
    return out


def test_꼬리말_총쪽수가_자동_번호가_된다():
    kit = load_kit(킷)
    doc = HwpxDocument.open(str(서식))
    assert read_total_pages(doc, kit) == "1"  # 양식 숫자

    assert auto_total_pages(doc, kit) == []

    for p in _footer(doc, kit):
        assert "(쪽 중 " in p.text and "1쪽 중" not in p.text
        assert _numbers(p) == ["TOTAL_PAGE", "PAGE"]  # '(전체 쪽 수쪽 중 쪽 번호쪽)'
    assert read_total_pages(doc, kit) is None  # 견줄 숫자가 없다 — 한/글이 센다
    assert pages_filled(doc, kit, 3)
    fill_total_pages(doc, kit, 3)  # 렌더 루프가 불러도 자동 번호를 숫자로 되돌리지 않는다
    assert all(_numbers(p) == ["TOTAL_PAGE", "PAGE"] for p in _footer(doc, kit))


def test_자동_번호는_숫자가_있던_글자_모양을_따른다():
    kit = load_kit(킷)
    doc = HwpxDocument.open(str(서식))
    before = {p.text: [r.char_pr_id_ref for r in p.runs] for p in _footer(doc, kit)}

    auto_total_pages(doc, kit)

    for p in _footer(doc, kit):
        run = next(r for r in p.runs if any(it.kind == "auto_number" and it.object.kind == "TOTAL_PAGE" for it in r.content))
        assert run.char_pr_id_ref in {c for cs in before.values() for c in cs}


def test_두_번_불러도_한_번만_바꾼다():
    kit = load_kit(킷)
    doc = HwpxDocument.open(str(서식))
    auto_total_pages(doc, kit)
    assert auto_total_pages(doc, kit) == []
    assert all(_numbers(p).count("TOTAL_PAGE") == 1 for p in _footer(doc, kit))


def test_브라우저_차례로_만든_문항지는_자동_전체_쪽_수를_품고_검사를_지난다(tmp_path):
    kit = load_kit(킷)
    out = _browser_compose(kit, tmp_path / "문항지.hwpx")

    back = HwpxDocument.open(str(out))
    assert back.validate().ok
    assert [n.kind for n in back.page.auto_numbers()].count("TOTAL_PAGE") >= 1
    assert all("1쪽 중" not in p.text for p in _footer(back, kit))
    assert verify_document(back, kit, expect_answers=None, answer_key=False, draft=False) == []


def test_앞쪽이_쪽_번호에_들지_않는_양식은_바꾸지_않고_알린다():
    kit = dataclasses.replace(load_kit(킷), front_pages=1)
    doc = HwpxDocument.open(str(서식))

    notes = auto_total_pages(doc, kit)

    assert notes and "앞쪽 1쪽" in notes[0]
    assert read_total_pages(doc, kit) == "1"  # 그대로


def test_쪽_수에_기대는_다른_자리는_알린다():
    base = load_kit(킷)
    extra = {"name": "유의_장수", "where": base.text_slots[-1]["where"], "find": r"\(\d+쪽 중", "fill": "({양면장수}쪽 중"}
    kit = dataclasses.replace(base, text_slots=[*base.text_slots, extra])
    doc = HwpxDocument.open(str(서식))

    notes = auto_total_pages(doc, kit)

    assert notes == ["'유의_장수' 자리는 쪽수에 기대어 한/글에서 쪽수를 확인해 채워야 한다"]
