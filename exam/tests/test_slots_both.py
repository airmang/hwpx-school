"""누름틀(slots)과 글자 자리(text_slots)를 함께 쓰는 킷, 엔진이 모르는 칸 이름 — 말없이 양식 예시 값이 남지 않는다."""

import dataclasses
import json
import shutil
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

from exam_kit import onboard
from exam_kit.frontmatter import parse_front_matter
from exam_kit.kit import admin_tables, load_kit, verify_kit
from exam_kit.read import nested_raw
from exam_kit.slots import (fill_slots, fill_total_pages, pages_filled, read_total_pages, unfilled_slots,
                            unknown_slot_names, value_names)
from exam_kit.verify import verify_document

킷 = Path(__file__).resolve().parents[1] / "kits" / "synthetic"
서식 = 킷 / "synthetic_form.hwpx"
누름틀 = ("과목", "과목코드", "월", "일", "요일", "교시", "학년", "반_시작", "반_끝", "인쇄매수", "묶음", "문항수", "만점", "총쪽수", "양면장수")
머리 = ("---\n양식: synthetic\n학년도: 2026\n학년: 2\n학기: 1\n차: 1\n과목: 정보\n{더}시행: 4월 20일 (월) 2교시\n"
      "출제교사: 김출제\n만점: 30\n---\n")
다 = "과목코드: 07\n대상: 2학년 1반~9반\n인쇄: 28매 * 9묶음\n"


def _머리(더: str = 다):
    return parse_front_matter(머리.format(더=더), {"required": [], "optional": [
        "양식", "학년도", "학년", "학기", "차", "과목", "과목코드", "시행", "대상", "인쇄", "출제교사", "만점"]})[0]


def _함께():
    """합성 서식의 빈 칸(결재란)에 누름틀을 넣은 문서와, 누름틀 + 출제교사 글자 자리 하나를 쓰는 킷."""
    base = load_kit(킷)
    doc = HwpxDocument.open(str(서식))
    칸 = next(c for t in admin_tables(doc, base) for row in t.rows for c in row.cells if c.address == (1, 2))
    for name in 누름틀:
        칸.paragraphs[0].add_form_field(name, prompt=f"[{name}]")
    ids = {f.name: f.field_id for f in doc.fields.all}
    교사 = [s for s in base.text_slots if s["name"] == "출제교사"]
    return doc, dataclasses.replace(base, slots={n: ids[n] for n in 누름틀}, text_slots=교사)


def test_누름틀과_글자_자리를_함께_채운다():
    doc, kit = _함께()
    assert unknown_slot_names(kit) == []
    fill_slots(doc, kit, _머리(), question_count=6, total_points=30.0)
    fill_total_pages(doc, kit, 5)
    값 = {f.name: f.value for f in doc.fields.all}
    assert 값 == {"과목": "정보", "과목코드": "07", "월": "4", "일": "20", "요일": "월", "교시": "2", "학년": "2", "반_시작": "1",
                 "반_끝": "9", "인쇄매수": "28", "묶음": "9", "문항수": "6", "만점": "30", "총쪽수": "5", "양면장수": "3"}
    assert pages_filled(doc, kit, 5) and not pages_filled(doc, kit, 4) and read_total_pages(doc, kit) == "5"
    assert "출제교사 : 김출제" in nested_raw([doc.sections[0].paragraphs[0]])


def test_총쪽수_누름틀이_있어도_쪽_수_글자_자리를_채운다():
    doc, kit = _함께()
    장수 = {"name": "장수", "where": {"notice": True}, "find": r"총점 : \S+점", "fill": "총점 : {양면장수}점"}
    kit = dataclasses.replace(kit, text_slots=[*kit.text_slots, 장수])
    fill_total_pages(doc, kit, 5)
    assert "총점 : 3점" in nested_raw([doc.sections[0].paragraphs[0]])
    assert pages_filled(doc, kit, 5)


@pytest.mark.parametrize(("name", "안내"), [
    ("대상", "{학년}학년 {반_시작}반~{반_끝}반"), ("인쇄", "{인쇄매수}매 * {묶음}묶음"), ("문항 수", "비슷한 이름: 문항수")])
def test_모르는_글자_자리_이름을_알린다(name, 안내):
    base = load_kit(킷)
    kit = dataclasses.replace(base, text_slots=[*base.text_slots, {
        "name": name, "where": {"notice": True}, "find": "총점", "fill": f"{{{name}}}"}])
    [말] = unknown_slot_names(kit)
    assert name in 말 and 안내 in 말
    doc = HwpxDocument.open(str(서식))
    fill_slots(doc, kit, _머리(), question_count=6, total_points=30.0)
    assert "총점 : 30점" in nested_raw([doc.sections[0].paragraphs[0]])  # 아는 자리는 그대로 채운다
    fs = verify_document(doc, kit, expect_answers=None, answer_key=False, draft=True)
    assert [f.level for f in fs if f.msg == 말] == ["E"]  # 초안이어도 기계 잔존


def test_모르는_누름틀_이름을_알린다():
    kit = dataclasses.replace(load_kit(킷), slots={"과목": "1", "시행": "2", "버린것": "3"}, slots_removed=["버린것"])
    [말] = unknown_slot_names(kit)
    assert "'시행'" in 말 and "월, 일, 요일, 교시" in 말


def test_쪽_수를_다른_값과_한_틀에_쓰면_알린다():
    kit = dataclasses.replace(load_kit(킷), text_slots=[
        {"name": "꼬리말", "where": {"footer_with": "쪽 중"}, "find": ".+", "fill": "{과목} {총쪽수}쪽"}])
    assert len(unknown_slot_names(kit)) == 1


def test_원고에_없는_값의_자리를_알린다():
    _, kit = _함께()
    assert unfilled_slots(kit, _머리()) == []
    말 = unfilled_slots(kit, _머리(""))
    assert len(말) == 6 and any("'인쇄매수'" in x and "인쇄 줄이 없다" in x for x in 말)
    assert unfilled_slots(kit, _머리("과목코드: 07\n대상: 2학년 _반~_반\n인쇄: __매 * _묶음\n")) == []  # 미정은 초안 표시가 맡는다
    assert unfilled_slots(load_kit(킷), _머리("")) == []


def test_등록_점검_명령(tmp_path, capsys):
    assert onboard.main(["check", str(서식), "--kit", str(킷)]) == 0
    사본 = tmp_path / "학교"
    shutil.copytree(킷, 사본)
    d = json.loads((사본 / "kit.json").read_text(encoding="utf-8"))
    d["text_slots"].append({"name": "대상", "where": {"notice": True}, "find": "총점", "fill": "{대상}"})
    (사본 / "kit.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    capsys.readouterr()
    assert onboard.main(["check", str(서식), "--kit", str(사본)]) == 1
    assert "모르는 칸 이름 {대상}" in capsys.readouterr().out
    assert verify_kit(load_kit(사본), form_path=서식)
    d["trim"]["rule"] = onboard.TODO
    (사본 / "kit.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert onboard.check_kit(사본, 서식) == ["아직 정하지 않은 자리(TODO): trim.rule"]


def test_이름_목록은_두_방식을_모두_담는다():
    assert {"과목코드", "선택형_문항수", "문항수", "만점", "출제교사", "인쇄합계", "양면장수"} <= set(value_names())
