"""지울 구역이 없는 양식(trim none)·세트 표지 견본이 없는 양식 — 교사가 빈 양식 대신 작년 시험지를 양식으로 올리는 경우.

합성 서식을 그렇게 바꿔 본다: 킷 trim을 none으로 두면 【논술형 샘플까지 모두 샘플 구역이 되어 조판이 갈아 끼우고,
세트 표지 `[a∼b]` 견본 문단을 지운 양식에서도 킷 set_marker 값으로 세트 머리 글자 모양을 지어 조판한다.
"""

import dataclasses
import re
from pathlib import Path

from exam_kit.compose import compose, harvest_samples
from exam_kit.kit import load_kit, open_seeded
from exam_kit.prepare import _check_form, finalize_form, prepare_form, tail_index
from exam_kit.read import nested_raw
from exam_kit.scan import scan_markdown
from exam_kit.slots import fill_slots
from exam_kit.verify import verify_document

킷 = Path(__file__).resolve().parents[1] / "kits" / "synthetic"
서식 = 킷 / "synthetic_form.hwpx"
원고 = Path(__file__).parent / "fixtures" / "합성서식_6문항.md"


def _kit():
    return dataclasses.replace(load_kit(킷), trim={"rule": "none"})


def _표지_없는_서식():
    """세트 표지 run이 든 문단을 지운 합성 서식(세트 문항이 없는 시험지)."""
    kit = _kit()
    doc = open_seeded(서식)
    pat = re.compile(kit.set_marker["pattern"])
    sec = doc.sections[0]
    victims = [p for p in sec.paragraphs if any(pat.match(r.text.strip()) for r in p.runs if r.text)]
    assert victims, "합성 서식에 세트 표지 견본이 있어야 시험이 뜻이 있다"
    for p in reversed(victims):
        p.remove()
    sec.mark_dirty()
    return doc, kit


def test_trim_none은_꼬리_앞을_지우지_않는다():
    kit = _kit()
    doc = open_seeded(서식)
    before = len(doc.sections[0].paragraphs)
    _check_form(doc, kit)
    prep = prepare_form(doc, kit)
    ps = list(doc.sections[0].paragraphs)
    assert len(ps) == before - prep.removed
    assert any(nested_raw([p]).strip().startswith("【논술형") for p in ps)  # 샘플 구역에 남았다 — 조판이 갈아 끼운다
    assert tail_index(doc, kit) == len(ps) - 1


def test_세트_표지_견본이_없으면_킷_값으로_짓는다():
    doc, kit = _표지_없는_서식()
    prepare_form(doc, kit)
    s = harvest_samples(doc, kit)
    cp = doc.styles.char_property(s.세트_charpr)
    assert cp.attributes["height"] == str(kit.set_marker["char_height"])
    assert ("bold" in cp.child_attributes) == kit.set_marker["bold"]


def test_작년_시험지_양식으로_끝까지_조판(tmp_path):
    doc, kit = _표지_없는_서식()
    prep = prepare_form(doc, kit)
    s = scan_markdown(원고.read_text(encoding="utf-8"), kit.front_matter)
    fill_slots(doc, kit, s.front, question_count=len(s.questions), total_points=30.0)
    prep = prep.refresh(doc)
    res = compose(doc, s, kit, answer_key=False, image_root=원고.parent)
    finalize_form(doc, kit, prep)
    out = tmp_path / "작년양식.hwpx"
    doc.save(str(out))
    back = open_seeded(out)
    글 = [nested_raw([p]) for p in back.sections[0].paragraphs]
    assert not any(g.strip().startswith("【논술형") for g in 글)
    assert any(g.startswith("[3∼4]") for g in 글)
    assert res.answers == {"1": "②", "2": "②", "3": "③", "4": "①", "5": "④", "6": "⑤"}
    assert verify_document(back, kit, expect_answers=None, answer_key=False, draft=True) == []


def test_총쪽수_자리가_없는_킷은_쪽수를_견주지_않는다():
    """꼬리말이 자동 쪽 번호(전체 쪽)인 양식 — 킷에 '총쪽수' 글자 자리가 없어도 멈추지 않는다."""
    from exam_kit.slots import fill_total_pages, pages_filled, read_total_pages

    base = _kit()
    kit = dataclasses.replace(base, text_slots=[s for s in base.text_slots if s["name"] != "총쪽수"])
    doc = open_seeded(서식)
    assert read_total_pages(doc, kit) is None
    assert pages_filled(doc, kit, 3)
    fill_total_pages(doc, kit, 3)  # 채울 자리가 없으니 아무것도 하지 않는다
