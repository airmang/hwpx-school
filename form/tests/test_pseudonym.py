"""학생 개인정보 가명화 — 합성 견본(kits/가명화)으로 한컴 없이 검사한다."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit import open_form
from form_kit.__main__ import main
from form_kit.pseudonym import pseudonymize, restore

KIT = Path(__file__).resolve().parents[1] / "kits" / "가명화"
SAMPLE = KIT / "견본_가명화할문서.hwpx"
# 견본에 넣은 본보기 실명·연락처 — 가명 파일에도, 명령 출력에도 나오면 안 된다.
ORIGINALS = ["홍길동", "김철수", "이영희", "박보호", "최담임", "140101-3000000", "010-0000-0001", "010-0000-0004",
             "가상시 가상구 가상로 12", "gildong@example.com"]


def _text(path: Path) -> str:
    return open_form(path).text.plain(include_tables=True)


def test_seed_is_byte_reproducible(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "씨앗_가명화.py"
    spec = importlib.util.spec_from_file_location("seed_pseudonym", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main(str(tmp_path))
    assert (tmp_path / mod.FILE).read_bytes() == SAMPLE.read_bytes()


def test_pseudonymize_makes_new_file_without_originals(tmp_path):
    before = SAMPLE.read_bytes()
    out = pseudonymize(SAMPLE, tmp_path / "사안_가명.hwpx")
    assert SAMPLE.read_bytes() == before  # 원본은 그대로
    text = _text(tmp_path / "사안_가명.hwpx")
    for v in ORIGINALS:
        assert v not in text, v
    assert "피해학생 학생A의 가방" in text and "가해학생 학생B가" in text
    assert "보호자A(전화4)에게" in text and "교사A 교사" in text
    assert "이○○" in text  # 이미 가린 이름은 그대로
    assert "학생 운영위원회" in text  # 이름이 아닌 말은 바꾸지 않는다
    assert out["센것"] == {"주민등록번호": 1, "전화": 4, "전자우편": 1, "이름": 5, "주소": 1}
    assert {g["가명"] for g in out["짐작"]} == {"학생C", "보호자A"}
    # '길동이는'처럼 성을 뺀 이름은 바꾸지 않고 알린다
    assert any(x["가명"] == "학생A" and "두 글자" in x["까닭"] for x in out["남은것"])
    # 명령 출력에는 원래 값이 없다 — AI 대화창으로 돌아가는 글이다
    dump = json.dumps(out, ensure_ascii=False)
    for v in ORIGINALS:
        assert v not in dump, v
    mp = json.loads(Path(out["대응표"]).read_text(encoding="utf-8"))
    assert {"가명": "학생A", "원래": "홍길동", "종류": "이름"} in mp["짝"]


def test_restore_round_trips_document_and_text(tmp_path):
    out = pseudonymize(SAMPLE, tmp_path / "a_가명.hwpx")
    back = restore(tmp_path / "a_가명.hwpx", out["대응표"])
    assert Path(back["output"]).name == "a_실명.hwpx"
    assert _text(Path(back["output"])) == _text(SAMPLE)
    assert back["남은가명"] == [] and back["못찾은가명"] == []
    # AI가 가명으로 쓴 요약 글도 되돌린다
    note = tmp_path / "요약.txt"
    note.write_text("학생B가 학생A의 가방을 던짐. 학생AA는 없음.", encoding="utf-8")
    r = restore(note, out["대응표"])
    assert Path(r["output"]).read_text(encoding="utf-8").startswith("김철수가 홍길동의 가방")
    assert "홍길동" not in json.dumps(r, ensure_ascii=False)


def test_keep_style_and_names_file(tmp_path):
    out = pseudonymize(SAMPLE, tmp_path / "k.hwpx", keep=["학생C"])
    assert "목격학생 이영희는" in _text(tmp_path / "k.hwpx")
    assert "학생C" not in {p["가명"] for p in out["바꿈"]}

    out = pseudonymize(SAMPLE, tmp_path / "s.hwpx", style="성○○")
    text = _text(tmp_path / "s.hwpx")
    assert "피해학생 홍○○의" in text and "홍길동" not in text

    src = tmp_path / "명단없는글.hwpx"
    doc = HwpxDocument.new(seed=0)
    doc.add_paragraph("오늘 정나리와 학생A 표지가 함께 나왔다.")  # 이미 '학생A'라는 글이 있다
    doc.save(src)
    names = tmp_path / "명단.txt"
    names.write_text("정나리\n", encoding="utf-8")
    out = pseudonymize(src, tmp_path / "n.hwpx", names_file=names)
    assert out["바꿈"][0]["가명"] == "학생B"  # 문서에 있던 '학생A'와 섞이지 않게
    assert _text(tmp_path / "n.hwpx").startswith("오늘 학생B와 학생A 표지")
    back = restore(tmp_path / "n.hwpx", out["대응표"], tmp_path / "n2.hwpx")
    assert _text(Path(back["output"])) == _text(src)


def test_file_name_with_real_name_is_pseudonymized(tmp_path):
    src = tmp_path / "홍길동_사안기록.hwpx"
    src.write_bytes(SAMPLE.read_bytes())
    out = pseudonymize(src)
    assert Path(out["output"]).name == "학생A_사안기록_가명.hwpx"
    assert Path(out["대응표"]).name == "학생A_사안기록_가명_대응표.json"


def test_cli(tmp_path, capsys):
    assert main(["pseudonymize", str(SAMPLE), "-o", str(tmp_path / "c.hwpx")]) == 0
    printed = capsys.readouterr().out
    assert "홍길동" not in printed
    assert main(["restore", str(tmp_path / "c.hwpx"), "--map", str(tmp_path / "c_대응표.json"),
                 "-o", str(tmp_path / "r.hwpx")]) == 0
    assert _text(tmp_path / "r.hwpx") == _text(SAMPLE)


def test_output_folder_gets_safe_name(tmp_path):
    src = tmp_path / "홍길동.hwpx"
    src.write_bytes(SAMPLE.read_bytes())
    (tmp_path / "out").mkdir()
    out = pseudonymize(src, tmp_path / "out")
    assert Path(out["output"]) == tmp_path / "out" / "학생A_가명.hwpx"


def test_assigned_name_aliases_fit_the_one_alias_shape():
    """pseudonymize가 이름에 붙이는 가명(역할 + A…)은 alias.py가 정한 꼴이어야 compare·renew가 이름으로 읽는다."""
    from form_kit.alias import is_alias
    from form_kit.pseudonym import _letters, load_rules

    rules = load_rules()
    for role in [rules["기본역할"], *(r["가명"] for r in rules["역할"])]:
        assert is_alias(role + _letters(0)) and is_alias(role + _letters(702))
    assert is_alias("[학생이름1]") and not is_alias("피해학생A") and not is_alias("[붙임1]") and not is_alias("[홍길동1]")
