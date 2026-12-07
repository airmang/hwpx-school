"""받은 문서 결재 전 검토 — 합성 견본(kits/결재검토)으로 한컴 없이 검사한다."""

from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit.__main__ import main
from form_kit.review import load_notation, load_rules, notation, review, short_date_weekdays, table_sums

KIT = Path(__file__).resolve().parents[1] / "kits" / "결재검토"
SAMPLE = KIT / "견본_검토할공문.hwpx"


def test_seed_sample_is_reproducible(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "씨앗_결재검토.py"
    runpy.run_path(str(script), run_name="seed")["main"](str(tmp_path))
    assert (tmp_path / SAMPLE.name).read_bytes() == SAMPLE.read_bytes()


def test_sample_findings():
    before = hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
    out = review(SAMPLE)
    assert hashlib.sha256(SAMPLE.read_bytes()).hexdigest() == before  # 읽기만 한다
    assert out["센것"] == {"요일": 2, "공문꼴": 5, "표기": 6, "숫자합": 1, "개인정보": 4}
    assert {d["글"] for d in out["표기"]} == {"일일히", "에대한", "진행되어집", "될수 있", "오후 4시 30분", "상기"}
    assert all(d["근거"].count("https://") == 1 for d in out["표기"])  # 규칙마다 근거 링크
    assert {d["맞는요일"] for d in out["요일"]} == {"월", "금"}
    rules = {d["규칙"] for d in out["공문꼴"]}
    assert {"attachment-notation", "amount-notation", "missing-end-marker", "date-notation", "번호 차례"} == rules
    assert out["숫자합"] == [{"표": 1, "칸": "2학년 · 계", "적힌값": "268", "더한값": "258"}]
    kinds = {d["종류"] for d in out["개인정보"]}
    assert kinds == {"휴대전화 번호", "주민등록번호", "실명"}
    dump = json.dumps(out, ensure_ascii=False)
    for raw in ("1234-5678", "3000000", "김철수"):  # 보고서에는 가린 값만
        assert raw not in dump


def test_short_dates_use_preceding_year_only():
    assert short_date_weekdays("3. 26.(목)") == []  # 앞에 해가 없으면 짐작하지 않는다
    assert short_date_weekdays("2027. 3. 22.(월) ~ 3. 26.(금)") == []
    bad = short_date_weekdays("2027년 3월 2일 ~ 3월 5일(목)")
    assert bad[0]["맞는요일"] == "금"


def test_sums_rows_columns_and_subtotals():
    doc = HwpxDocument.new(seed=0)
    t = doc.add_table(6, 3)
    for r, row in enumerate([["구분", "금액", "비고"], ["가", "1,000원", ""], ["나", "2,000원", ""],
                             ["소계", "3,000원", ""], ["다", "500원", ""], ["합 계", "3,600원", ""]]):
        for c, v in enumerate(row):
            t.set_cell_text(r, c, v)
    found = table_sums([t], load_rules())
    assert found == [{"표": 1, "칸": "합 계 행 · 금액", "적힌값": "3,600원", "더한값": "3,500"}]


def test_clean_document_has_nothing(tmp_path):
    doc = HwpxDocument.new(seed=0)
    for line in ["1. 목적", "  가. 기간: 2027. 3. 22.(월) ~ 3. 26.(금)", "  나. 예산: 10,000원", "2. 기타  끝."]:
        doc.add_paragraph(line)
    doc.save(tmp_path / "ok.hwpx")
    assert review(tmp_path / "ok.hwpx")["센것"] == {"요일": 0, "공문꼴": 0, "표기": 0, "숫자합": 0, "개인정보": 0}


def test_cli(capsys):
    assert main(["review", str(SAMPLE)]) == 0
    assert json.loads(capsys.readouterr().out)["센것"]["숫자합"] == 1


# ── 표기(맞춤법·띄어쓰기·이중피동·공문 표기·쉬운 말) ───────────────────────────

def _found(lines, official=True):
    return {d["글"]: d for d in notation(lines, load_notation(), official=official)}


def test_notation_catches_common_mistakes():
    got = _found(["참여할수있습니다.", "제출 할 수있음.", "확인이 됬습니다.", "몇일까지 내면 되요.", "자료가 없슴.",
                  "보여지는 결과", "학생을위한 안내", "규정에따라", "역활 분담", "도착할때 연락", "할것을 권함",
                  "13:00시까지", "검토 중에 있습니다.", "금번 행사"])
    assert {"할수있", "할 수있", "됬", "몇일", "되요", "없슴", "보여지", "을위한", "에따라", "역활", "할때",
            "할것", "13:00시", "중에 있습니다", "금번"} <= set(got)
    assert got["보여지"]["정도"] == "고쳐야 함" and got["금번"]["정도"] == "권함"
    assert got["13:00시"]["바르게"] == "예: 14:30"


def test_notation_leaves_correct_text_alone():
    ok = ["참여할 수 있습니다.", "점수 없이 통과", "그때 그것은 이것대로", "학생을 위한 안내", "규정에 따라",
          "이번 행사는 다음 날 열립니다.", "가. 일시: 2027. 3. 5.(금) 14:30", "확인이 됐습니다.", "며칠까지 내면 돼요.",
          "자료가 없음.", "보이는 결과", "갈수록 늘어남", "도착할 때 연락", "할 것을 권함", "교실에 있어 좋다"]
    assert _found(ok) == {}


def test_official_only_rules_skip_letters_to_parents():
    letter = ["상담은 오후 4시 30분까지입니다.", "2027년 3월 5일"]
    assert _found(letter, official=False) == {}
    assert set(_found(letter, official=True)) == {"오후 4시 30분", "2027년 3월 5일"}


def test_same_mistake_counted_once_with_places():
    got = notation(["몇일 뒤", "몇일 전"], load_notation())
    assert len(got) == 1 and got[0]["곳"] == 2


def test_cli_custom_notation_rules(tmp_path, capsys):
    rules = tmp_path / "표기.json"
    rules.write_text(json.dumps({"근거": {}, "규칙": [{"묶음": "학교 말", "정도": "권함", "찾기": "가상교육지원청",
                                                   "바르게": "○○교육지원청", "까닭": "본보기"}]}, ensure_ascii=False),
                     encoding="utf-8")
    assert main(["review", str(SAMPLE), "--notation", str(rules)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [d["묶음"] for d in out["표기"]] == ["학교 말"]
