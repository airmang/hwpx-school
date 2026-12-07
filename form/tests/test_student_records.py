"""학생부 문구 — 나이스 글자 수·바이트·한도 점검과 합성 검토표(kits/학생부). 한컴 없이 돈다."""

from __future__ import annotations

import json
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit import fill, load_kit
from form_kit.__main__ import main
from form_kit.neis import PASTE_FILE, check, count, limit, load_rules, overlaps, sentences

KIT = Path(__file__).resolve().parents[1] / "kits" / "학생부"
RULES = load_rules(KIT)


def test_bytes_follow_the_guideline():
    """한글 3·영문·숫자·빈칸 1·엔터 1 — 기재요령 그대로. CRLF도 엔터 하나다."""
    assert count("가나다", RULES) == {"글자": 3, "바이트": 9}
    assert count("AB 12", RULES) == {"글자": 5, "바이트": 5}
    assert count("가\r\n나", RULES) == {"글자": 3, "바이트": 7}
    assert count("  가  ", RULES) == {"글자": 1, "바이트": 3}  # 앞뒤 빈칸은 붙여 넣지 않는다


def test_area_aliases_and_unknown_level():
    assert limit("고등학교", "행동특성 및 종합의견", RULES) == 300
    assert limit("중학교", "자율·자치활동", RULES) == 500
    assert limit("중학교", "자유학기활동", RULES) == 1000
    assert limit("고등학교", "자유학기", RULES) is None  # 모르면 지어내지 않는다
    assert limit("초등학교", "세특", RULES) is None


def test_over_limit_is_reported_not_cut():
    text = "가" * 301
    out = check({"학교급": "고등학교", "글": [{"번호": "1", "영역": "행특", "글": text}]}, KIT)
    assert not out["ok"] and out["넘음"] == 1
    assert out["글"][0]["넘은글자"] == 1 and out["글"][0]["바이트"] == 903


def test_flags_are_requests_to_look():
    out = check({"학교급": "중학교", "글": [{"영역": "진로", "글": "토익 점수를 올림. {{활동}}에 참여함."}]}, KIT)
    why = [f["까닭"] for f in out["글"][0]["확인"]]
    assert any("공인어학시험" in w for w in why)
    assert any("자리표시" in w for w in why)
    assert out["ok"]  # 확인할 곳은 넘음이 아니다 — 선생님이 판단한다


def test_banned_word_flags_carry_the_guideline_item():
    """걸린 낱말마다 기재요령 기재 금지 항목(가~타)을 근거로 붙인다 — 목록은 데이터, 출처 링크도 데이터에."""
    out = check({"학교급": "고등학교", "글": [{"영역": "세특", "글": "교육감상 표창장을 받음. 실용신안을 출원함."}]}, KIT)
    got = {f["낱말"]: f.get("근거", "") for f in out["글"][0]["확인"]}
    assert got["표창장"].startswith("다.") and got["실용신안"].startswith("아.")
    assert all(g.get("근거") for g in RULES["확인할_낱말"])  # 묶음마다 근거가 있다
    assert "star.moe.go.kr" in RULES["금칙_근거"]


def test_sentences_split_on_marks_and_lines():
    assert sentences("가나다함. 라마바임!\n사아자 \n\n 차카") == ["가나다함.", "라마바임!", "사아자", "차카"]


SAME = "실험 결과를 표로 정리하고 친구들에게 차이를 설명함."


def test_same_sentence_between_students_is_found():
    """빈칸·부호만 다른 같은 문장도 같다. 같은 학생의 다른 영역끼리는 견주지 않는다."""
    items = [
        {"번호": "1", "성명": "김○○", "영역": "세특", "과목": "과학", "글": SAME + " 화산 모형을 만듦."},
        {"번호": "2", "성명": "이○○", "영역": "세특", "과목": "과학", "글": "실험 결과를 표로  정리하고 친구들에게 차이를 설명함!"},
        {"번호": "1", "성명": "김○○", "영역": "행특", "글": SAME},
        {"번호": "3", "성명": "박○○", "영역": "세특", "과목": "과학", "글": "모둠 토론에서 반대 의견을 근거와 함께 말함."},
    ]
    ov = overlaps(items, RULES)
    assert ov[0] == [{"문장": SAME, "닮음": 100, "상대": ["2번 이○○ 과학 세특"]}]
    assert ov[1][0]["상대"] == ["1번 김○○ 과학 세특", "1번 김○○ 행특"]
    assert ov[3] == []
    out = check({"학교급": "중학교", "글": items}, KIT)
    assert out["겹침"] == 3 and out["ok"]  # 겹침도 '확인' 요청이다 — 선생님이 판단한다


def test_near_sentence_is_found_with_score_and_short_ones_are_skipped():
    items = [
        {"번호": "1", "영역": "행특", "글": SAME + " 성실함."},
        {"번호": "2", "영역": "행특", "글": "실험 결과를 그래프로 정리하고 친구들에게 차이를 설명함. 성실함."},
        {"번호": "3", "영역": "행특", "글": "쉬는 시간마다 도서관에서 과학 잡지를 찾아 읽음."},
    ]
    ov = overlaps(items, RULES)
    assert len(ov[0]) == 1 and ov[0][0]["닮음"] < 100  # '성실함.'은 짧아서 보지 않는다
    assert ov[0][0]["상대"][0].startswith("2번 행특(비슷함 ")
    assert ov[2] == []
    strict = RULES | {"겹침_검사": RULES["겹침_검사"] | {"비슷함": 0.99}}
    assert overlaps(items, strict)[0] == []  # 기준은 데이터 — 학교가 고친다


def test_whole_grade_overlap_check_is_quick():
    """학년 전체(400명 × 9문장)도 몇 초 안에 끝난다 — 흔한 2-gram은 후보 고르기에서 뺀다."""
    import random
    import time

    rnd = random.Random(1)
    words = "실험 결과 표 정리 친구 설명 탐구 보고서 모형 발표 토론 자료 분석 주장 근거 협력 역할 질문 해결 과정".split()
    items = [{"번호": str(i), "영역": "세특", "글": " ".join(
        " ".join(rnd.choice(words) for _ in range(rnd.randint(5, 10))) + "함." for _ in range(8)) + " " + SAME}
        for i in range(400)]
    t = time.perf_counter()
    ov = overlaps(items, RULES)
    assert time.perf_counter() - t < 10
    assert all(any(o["문장"] == SAME for o in row) for row in ov)


def test_other_year_or_level_asks_to_check():
    out = check({"학교급": "중학교", "학년도": RULES["학년도"] + 1, "글": []}, KIT)
    assert not out["ok"] and "기재요령" in out["알림"][0]
    assert "한도를 모름" in check({"학교급": "대학", "글": []}, KIT)["알림"][0]


def test_cli_writes_paste_text(tmp_path, capsys):
    data = tmp_path / "글.json"
    data.write_text(json.dumps({"학교급": "중학교", "글": [
        {"번호": "3", "성명": "박○○", "영역": "세특", "과목": "과학", "글": "실험 결과를 표로 정리함.\r\n"}]},
        ensure_ascii=False), encoding="utf-8")
    assert main(["neis", str(data), "--kit", str(KIT), "--out", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["글"][0]["한도"] == 500
    paste = (tmp_path / PASTE_FILE).read_text(encoding="utf-8")
    assert paste.startswith("■ 3번 박○○ · 과학 세특 (")
    assert "\n실험 결과를 표로 정리함.\n" in paste and "\r" not in paste
    assert "겹치는 문장" not in paste


def test_review_table_grows_with_students(tmp_path):
    people = [{"번호": str(i), "성명": f"학생{i}", "문구": f"문구{i}", "글자 수": "10자"} for i in range(1, 8)]
    out = fill({"서식": "검토표", "값": {"제목": "행동특성 및 종합의견 검토표", "학년도": "2026", "영역": "행특"},
                "명단": {"학생": people}}, KIT, tmp_path / "o.hwpx")
    assert out["ok"], out["실패"]
    assert out["명단"]["학생"]["사람"] == 7
    assert set(out["빈칸"]) == {"학년반", "작성자"}
    text = HwpxDocument.open(str(tmp_path / "o.hwpx")).text.plain()
    assert "문구7" in text and "{{" not in text


def test_whole_class_flows_onto_next_pages(tmp_path):
    """한 반(25명)·긴 문구 — 표가 쪽을 넘어 흐르고 머리 행이 쪽마다 나온다(한/글 2024 렌더에서 7명만 찍히던 문제)."""
    people = [{"번호": str(i), "성명": f"학생{i}", "문구": "실험 결과를 표로 정리하고 차이를 설명함. " * 8}
              for i in range(1, 26)]
    out = fill({"서식": "검토표", "값": {"제목": "검토표"}, "명단": {"학생": people}}, KIT, tmp_path / "o.hwpx")
    assert out["명단"]["학생"]["사람"] == 25 and out["쪽넘김표"] == 1
    roster = next(t for t in HwpxDocument.open(str(tmp_path / "o.hwpx")).tables.with_nested if t.row_count == 26)
    assert roster.repeat_header and roster.header_rows == 1 and not roster.treat_as_char
    assert roster.cell_map[25][1].cell.text == "학생25"


def test_seed_kit_is_reproducible(tmp_path):
    import runpy

    script = Path(__file__).resolve().parents[1] / "scripts" / "씨앗_학생부.py"
    runpy.run_path(str(script), run_name="seed")["main"](str(tmp_path))
    for name in ("kit.json", *(v["파일"] for v in load_kit(KIT)["서식"].values())):
        assert (tmp_path / name).read_bytes() == (KIT / name).read_bytes(), name
