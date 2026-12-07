"""회의록 조치대장 — 결정 사항을 조치대장(무엇을·누가·언제까지)으로, 다음 회의록의 '지난 조치 확인'으로 이어 쓴다."""

from __future__ import annotations

import json
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit import fill, load_kit, rows
from form_kit.__main__ import main

KIT = Path(__file__).resolve().parent / "fixtures" / "kits" / "회의록합성"  # 명단 표가 있는 시험용 합성 서식

ACTIONS = [
    {"번호": "1", "조치 사항": "1학기 수행평가 채점 기준표 공유", "담당": "1학년 담당", "기한": "2027. 3. 11.(목)"},
    {"번호": "2", "조치 사항": "정보실 노트북 30대 점검 요청", "담당": "정보부장", "기한": "2027. 3. 15.(월)"},
    {"번호": "3", "조치 사항": "학업성적관리위원회 안건 제출", "담당": "교과협의회장", "기한": "2027. 3. 19.(금)"},
]


def test_kit_has_action_ledger_and_carry_over_roster():
    forms = load_kit(KIT)["서식"]
    assert forms["조치대장"]["명단"]["조치"]["머리"] == ["번호", "조치 사항", "담당", "기한", "조치 결과"]
    # 다음 회의록의 '지난 조치 확인'은 조치대장의 열 그대로(번호만 뺌) — 읽은 행을 그대로 넘길 수 있다.
    assert forms["회의록"]["명단"]["지난조치"]["머리"] == ["조치 사항", "담당", "기한", "조치 결과"]


def test_ledger_round_trip_to_next_minutes(tmp_path):
    out = fill({"서식": "조치대장", "값": {"제목": "2027학년도 정보과 교과협의회 조치대장", "회의명": "3월 정보과 교과협의회",
                                       "회의일시": "2027. 3. 4.(목) 15:30~16:20", "작성자": "정보과 교사"},
                "명단": {"조치": ACTIONS}}, KIT, tmp_path / "조치대장.hwpx")
    assert out["ok"] and out["명단"]["조치"]["사람"] == 3

    # 선생님이 한/글에서 조치 결과를 손으로 적은 것처럼 한 칸만 채운다.
    doc = HwpxDocument.open(str(tmp_path / "조치대장.hwpx"))
    table = next(t for t in doc.tables.with_nested if t.cell_map[0][0].cell.text == "번호")
    table.cell_map[1][4].cell.text = "완료"
    doc.save(tmp_path / "조치대장_결과.hwpx")

    got = rows(tmp_path / "조치대장_결과.hwpx", KIT, "조치대장")
    assert got["ok"]
    items = got["명단"]["조치"]
    assert len(items) == 3  # 빈 행은 건너뛴다
    assert items[0]["조치 결과"] == "완료" and items[1]["조치 결과"] == ""
    assert items[2]["담당"] == "교과협의회장"

    carry = [{k: v for k, v in it.items() if k != "번호"} for it in items]
    nxt = fill({"서식": "회의록", "값": {"제목": "2027학년도 4월 정보과 교과협의회 회의록"}, "명단": {"지난조치": carry}},
               KIT, tmp_path / "4월회의록.hwpx")
    assert nxt["명단"]["지난조치"] == {"ok": True, "사람": 3, "늘린행": 2}
    text = HwpxDocument.open(str(tmp_path / "4월회의록.hwpx")).text.plain()
    assert "정보실 노트북 30대 점검 요청" in text and "완료" in text

    back = rows(tmp_path / "4월회의록.hwpx", KIT, "회의록")
    assert back["명단"]["지난조치"] == carry and back["명단"]["참석자"] == []


def test_rows_needs_form_name_and_reports_missing_table(tmp_path, capsys):
    assert rows(KIT / "회의록.hwpx", KIT)["까닭"] == "서식 이름을 모름"  # 명단 있는 서식이 둘
    miss = rows(KIT / "조치대장.hwpx", KIT, "회의록")  # 다른 서식을 넣으면 못 찾은 표를 말한다
    assert not miss["ok"] and miss["못찾은명단"] == ["참석자"]
    assert main(["rows", str(KIT / "조치대장.hwpx"), "--kit", str(KIT), "--name", "조치대장"]) == 0
    assert json.loads(capsys.readouterr().out)["명단"] == {"조치": []}
