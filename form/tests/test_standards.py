"""성취기준 데이터(form/data/성취기준)와 찾기(form_kit standards)·평가계획 점검 연결 — 인터넷·한컴 없이."""

from __future__ import annotations

import gzip
import importlib.util
import json
from pathlib import Path

import pytest

from form_kit import fill
from form_kit.__main__ import main
from form_kit.audit import WARN, check, read_standards
from form_kit.standards import CODE_RE, DATA_DIR, DATA_FILE, by_code, codes_in, find, load, scope_codes

FORM = Path(__file__).resolve().parents[1]
INFO = json.loads((DATA_DIR / "출처.json").read_text(encoding="utf-8"))


def _script():
    spec = importlib.util.spec_from_file_location("받기", FORM / "scripts" / "성취기준_받기.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_data_matches_recorded_release():
    rows = load()
    assert len(rows) == INFO["건수"] == 6444
    assert len({r["key"] for r in rows}) == len(rows)
    assert len({r["subject"] for r in rows}) == INFO["과목수"]
    assert INFO["태그"] in (DATA_DIR / "출처.md").read_text(encoding="utf-8")


def test_data_file_is_canonical_bytes():
    """담긴 파일 = 받기 스크립트가 같은 내용에서 만드는 바이트(정렬·필드·gzip mtime 0)."""
    rows = json.loads(gzip.decompress(DATA_FILE.read_bytes()))
    assert _script().canonical(rows) == DATA_FILE.read_bytes()
    assert list(rows[0]) == list(_script().FIELDS)


def test_attribution_files_are_present():
    md = (DATA_DIR / "출처.md").read_text(encoding="utf-8")
    assert "CC BY 4.0" in md and "교육부" in md and "keywords" in md  # 출처·라이선스·변경 표시
    assert "Creative Commons Attribution 4.0" in (DATA_DIR / "LICENSE-DATA").read_text(encoding="utf-8")


def test_every_code_matches_the_code_pattern():
    assert all(CODE_RE.fullmatch(r["code"]) for r in load())
    assert codes_in("[9과01-01] 과 [구조 03-01-03], [12물리01-02] 그리고 [9과01-01]") == [
        "[9과01-01]", "[구조 03-01-03]", "[12물리01-02]"]


def test_find_by_code_prefix_word_and_unknown():
    d = find(["[9과01-01]"])
    assert d["찾은수"] == 1 and d["성취기준"][0]["과목"] == "과학" and d["성취기준"][0]["학년군"] == "중1-3"
    assert "CC BY 4.0" in d["출처"] and "교육부" in d["출처"]
    d = find(["9과01"])
    assert {s["코드"] for s in d["성취기준"]} == {c for c in by_code() if c.startswith("[9과01-")}
    d = find(["광합성"], level="중", explain=True)
    assert d["찾은수"] >= 1 and all("광합성" in s["성취기준"] + s["영역"] + s.get("해설", "") for s in d["성취기준"])
    assert all(s["학교급"] == "중학교" for s in d["성취기준"])
    assert find(["9과01-01"])["성취기준"][0]["코드"] == "[9과01-01]"  # 대괄호 없이 써도
    d = find(["[9수99-01]"])
    assert d["찾은수"] == 0 and d["없는코드"] == ["[9수99-01]"]


def test_find_scope_only_and_limit():
    d = find([], subject="수학", grade="중1-3", limit=5)
    assert d["찾은수"] > 5 and len(d["성취기준"]) == 5 and d["더있음"] == d["찾은수"] - 5


def test_same_code_in_two_subjects_returns_both():
    dup = [c for c, v in by_code().items() if len(v) > 1]
    assert dup
    assert find([dup[0]])["찾은수"] == 2


def test_find_codes_in_a_document(tmp_path):
    t = tmp_path / "이원목적분류표.txt"
    t.write_text("1번 [9과01-01] 2번 [9과01-02] 3번 [9과77-01]", encoding="utf-8")
    d = find([str(t)], explain=True)
    assert [s["코드"] for s in d["성취기준"]] == ["[9과01-01]", "[9과01-02]"]
    assert d["없는코드"] == ["[9과77-01]"] and d["읽은파일"] == [str(t)]
    assert any("해설" in s for s in d["성취기준"])


def test_scope_codes_for_audit():
    codes = scope_codes("9과01, 9과02")
    assert codes and all(c.startswith(("[9과01-", "[9과02-")) for c in codes)
    with pytest.raises(ValueError, match="9수99"):
        scope_codes("9수99")
    assert read_standards("9과01") == scope_codes("9과01")


def test_cli_standards(capsys):
    assert main(["standards", "[9과01-01]"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["성취기준"][0]["코드"] == "[9과01-01]"
    assert main(["standards"]) == 1


def _plan_with(codes: list[str]) -> dict:
    return {"서식": "평가계획서", "값": {}, "명단": {
        "평가영역": [{"구분": "지필평가", "평가 영역": "1회고사", "반영 비율": "100", "만점": "100", "평가 시기": "4월"}],
        "성취기준": [{"성취기준": f"{c} 문장", "평가 영역": "1회고사", "평가 방법": "선택형"} for c in codes]}}


def test_audit_flags_codes_not_in_2022_curriculum_and_scope_missing(tmp_path):
    kit = FORM / "tests" / "fixtures" / "kits" / "평가계획"
    from form_kit import load_kit

    rules = load_kit(kit)["서식"]["평가계획서"]["점검"]
    out = tmp_path / "계획.hwpx"
    assert fill(_plan_with(["[9과01-01]", "[9과88-01]"]), kit, out)["ok"]
    r = check(out, rules, scope_codes("9과01"))
    text = "\n".join(x["내용"] for x in r["결과"])
    assert "2022 개정 교육과정에 없는 성취기준 코드: [9과88-01]" in text
    assert any(x["판정"] == WARN and "[9과88-01]" in x["내용"] for x in r["결과"])
    assert "[9과01-02]" in text  # 범위에서 빠진 성취기준
    # CLI: 범위 글로
    assert main(["audit", str(out), "--kit", str(kit), "--standards", "9과01"]) in (0, 1)
    assert main(["audit", str(out), "--kit", str(kit), "--standards", "9수99"]) == 1
