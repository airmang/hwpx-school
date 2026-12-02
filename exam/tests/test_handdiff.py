"""손편집 대조(handdiff) — 합성 서식 원안지에서 글을 고치면 그 원고 자리를 알린다."""

from pathlib import Path

from exam_kit import q
from exam_kit.handdiff import handdiff
from exam_kit.kit import load_kit
from exam_kit.roundtrip import rebuild

루트 = Path(__file__).resolve().parents[1]
킷 = 루트 / "kits" / "synthetic"
서식 = 킷 / "synthetic_form.hwpx"
픽스처 = Path(__file__).parent / "fixtures"


def test_손대지_않으면_같다(tmp_path):
    md = (픽스처 / "합성서식_6문항.md").read_text(encoding="utf-8")
    kit = load_kit(킷)
    hwpx = rebuild(md, kit, 서식, 픽스처, tmp_path / "원안지.hwpx")
    diffs, notes = handdiff(hwpx, md, kit, 서식, tmp_path / "w", 픽스처)
    assert diffs == [] and notes == []


def test_고친_글은_원고_자리로_알린다(tmp_path):
    from hwpx.document import HwpxDocument

    md = (픽스처 / "합성서식_6문항.md").read_text(encoding="utf-8")
    kit = load_kit(킷)
    hwpx = rebuild(md, kit, 서식, 픽스처, tmp_path / "원안지.hwpx")
    doc = HwpxDocument.open(str(hwpx))
    from exam_kit.verify import question_heads
    head = list(doc.sections[0].paragraphs)[question_heads(doc)[1]]
    # 발문 앞머리 — 머리 번호 글(합성 서식 '2. ')·끝 배점은 건드리지 않는다
    t = next(t for t in head.element.iter(q("hp", "t")) if len(t.text or "") > 8)
    t.text = t.text[:3] + "손편집" + t.text[3:]
    doc.sections[0].mark_dirty()
    edited = tmp_path / "손편집.hwpx"
    doc.save(str(edited))
    diffs, _ = handdiff(edited, md, kit, 서식, tmp_path / "w", 픽스처)
    assert [d.where for d in diffs] == ["2번 발문"]
    assert "손편집" in "".join(diffs[0].after) and "손편집" not in "".join(diffs[0].before)
