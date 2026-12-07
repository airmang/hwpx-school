"""받은 문서 결재 전 검토 — 합성 견본(kits/결재검토)으로 한컴 없이 검사한다."""

from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit.__main__ import main
from form_kit.review import load_rules, review, short_date_weekdays, table_sums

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
    assert out["센것"] == {"요일": 2, "공문꼴": 5, "숫자합": 1, "개인정보": 4}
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
    assert review(tmp_path / "ok.hwpx")["센것"] == {"요일": 0, "공문꼴": 0, "숫자합": 0, "개인정보": 0}


def test_cli(capsys):
    assert main(["review", str(SAMPLE)]) == 0
    assert json.loads(capsys.readouterr().out)["센것"]["숫자합"] == 1
