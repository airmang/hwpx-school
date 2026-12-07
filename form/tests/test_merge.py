"""명단 일괄(상장·임명장) — 합성 씨앗 킷(tests/fixtures/kits/상장)과 합성 명단으로 한컴 없이 검사한다."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit import merge
from form_kit.__main__ import main

KIT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "kits" / "상장"
COMMON = {"수여일": "2026. 12. 7.", "학교장": "○○중학교장", "대회명": "독서 골든벨",
          "내용": "위 학생은 독서 골든벨에서 우수한 성적을 거두었기에 이 상장을 수여함."}
ROWS = [{"학년": "2", "반": "3", "이름": "김가나", "상명": "최우수상", "상장번호": "2026-11"},
        {"학년": "2", "반": "4", "이름": "이다라", "상명": "우수상", "상장번호": "2026-12"},
        {"학년": "1", "반": "1", "이름": "박마바", "상명": "장려상", "상장번호": "2026-13"}]


def _text(path) -> str:
    return HwpxDocument.open(str(path)).text.plain()


def _csv(path: Path, rows, encoding="utf-8-sig"):
    with path.open("w", encoding=encoding, newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def test_one_file_per_person_with_aliases_joins_and_common(tmp_path):
    out = merge(ROWS, KIT, tmp_path, form="상장", common=COMMON)
    assert out["ok"], out
    assert out["만든수"] == 3 and len(out["파일"]) == 3
    assert out["열짝"]["수상자"] == "이름" and out["열짝"]["학년반"].startswith("합치기")
    first = Path(out["파일"][0])
    assert first.name == "001_2학년 3반_김가나.hwpx"
    text = _text(first)
    assert "2학년 3반  김가나" in text and "최우수상" in text and "제 2026-11 호" in text
    assert "{{" not in text and "이다라" not in text


def test_print_all_and_roster(tmp_path):
    out = merge(ROWS, KIT, tmp_path, form="상장", common=COMMON)
    allp = out["모아찍기"]
    assert allp["ok"] and allp["장수"] == 3
    doc = HwpxDocument.open(allp["파일"])
    assert sum(1 for p in doc.sections[0].paragraphs if p.page_break) == 2  # 사람마다 새 쪽
    assert [n for n in ("김가나", "이다라", "박마바") if n in doc.text.plain()] == ["김가나", "이다라", "박마바"]
    roster = out["명단문서"]
    assert roster["ok"] and roster["빈칸"] == []
    t = _text(roster["파일"])
    assert "독서 골든벨 수상자 명단" in t and "3\t1학년 1반\t박마바\t장려상" in t


def test_unknown_stays_blank_and_is_reported(tmp_path):
    rows = [dict(r) for r in ROWS]
    rows[1]["상명"] = ""
    for r in rows:
        del r["상장번호"]
    out = merge(rows, KIT, tmp_path, form="상장", common={"학교장": "○○중학교장"})
    assert not out["ok"]
    assert set(out["모두빈자리"]) == {"상장번호", "수여일", "내용"}  # 지어 넣지 않는다
    assert out["빈자리있는사람"] == [{"순번": 2, "누구": "2학년 4반 이다라", "빈자리": ["상명"]}]
    assert "제  호" in _text(out["파일"][0])


def test_preview_writes_nothing(tmp_path):
    out = merge(ROWS, KIT, tmp_path / "o", form="상장", common=COMMON, preview=True)
    assert out["ok"] and out["미리보기"] and out["사람수"] == 3
    assert out["파일이름_예"][0] == "001_2학년 3반_김가나.hwpx"
    assert not (tmp_path / "o").exists()


def test_excel_csv_in_cp949_and_blank_rows(tmp_path):
    rows = ROWS + [{k: "" for k in ROWS[0]}]
    out = merge(_csv(tmp_path / "명단.csv", rows, "cp949"), KIT, tmp_path / "o", form="상장", common=COMMON)
    assert out["사람수"] == 3 and out["ok"], out


def test_xlsx_and_explicit_column(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["학년반", "학생 성함", "직위"])
    ws.append(["3학년 2반", "최사아", "반장"])
    ws.append([None, None, None])
    wb.save(tmp_path / "임원.xlsx")
    out = merge(tmp_path / "임원.xlsx", KIT, tmp_path / "o", form="임명장", columns={"성명": "학생 성함"},
                common={"임기": "2027. 3. 1. ~ 2027. 8. 31."}, print_all=False)
    assert out["사람수"] == 1 and out["열짝"]["성명"] == "학생 성함"
    assert "모아찍기" not in out
    text = _text(out["파일"][0])
    assert "3학년 2반  최사아" in text and "직  위: 반장" in text


def test_unused_columns_are_reported(tmp_path):
    rows = [{**r, "수상자 이름": r["이름"]} for r in ROWS]  # 오타·남는 열은 알려 준다
    out = merge(rows, KIT, tmp_path, form="상장", common=COMMON, preview=True)
    assert "수상자 이름" in out["안쓴열"] and "이름" not in out["안쓴열"]


def test_cli_merge(tmp_path, capsys):
    names = _csv(tmp_path / "명단.csv", ROWS)
    args = ["merge", str(names), "--kit", str(KIT), "--form", "상장", "-o", str(tmp_path / "o"),
            "--common", json.dumps(COMMON, ensure_ascii=False)]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["만든수"] == 3
    assert main(["merge", str(names), "--kit", str(KIT), "-o", str(tmp_path / "o")]) == 1  # 일괄 서식이 둘
    assert json.loads(capsys.readouterr().out)["까닭"] == "서식 이름을 모름"
    bad = tmp_path / "명단.txt"
    bad.write_text("x", encoding="utf-8")
    assert main(["merge", str(bad), "--kit", str(KIT), "--form", "상장", "-o", str(tmp_path / "o")]) == 1
    assert json.loads(capsys.readouterr().out)["까닭"] == "명단을 읽지 못함"
    assert main(["kit", "--kit", str(KIT)]) == 0
    assert "수상자" in json.loads(capsys.readouterr().out)["서식"]["상장"]["자리표시"]


def test_seed_kit_is_reproducible(tmp_path):
    import runpy

    script = Path(__file__).resolve().parents[1] / "scripts" / "씨앗_상장.py"
    runpy.run_path(str(script), run_name="seed")["main"](str(tmp_path))
    for f in sorted(KIT.iterdir()):
        assert (tmp_path / f.name).read_bytes() == f.read_bytes(), f.name


def test_first_number_counts_up_only_where_missing(tmp_path):
    from form_kit.merge import number_from

    assert number_from("2026-015", 1) == "2026-016" and number_from("제7호", 3) == "제10호"
    rows = [{k: v for k, v in r.items() if k != "상장번호"} for r in ROWS]
    rows[1]["상장번호"] = "특별-1"
    out = merge(rows, KIT, tmp_path, form="상장", common=COMMON, first_numbers={"상장번호": "2026-15"}, print_all=False)
    assert out["ok"], out
    texts = [_text(f) for f in out["파일"]]
    assert "제 2026-15 호" in texts[0] and "제 특별-1 호" in texts[1] and "제 2026-16 호" in texts[2]


def test_number_given_with_je_and_ho_is_not_doubled(tmp_path):
    rows = [{**r, "상장번호": f"제{r['상장번호']}호"} for r in ROWS]
    out = merge(rows, KIT, tmp_path, form="상장", common=COMMON, print_all=False)
    assert "제 2026-11 호" in _text(out["파일"][0]) and "제 제" not in _text(out["파일"][0])
    rows = [{k: v for k, v in r.items() if k != "상장번호"} for r in ROWS]
    out = merge(rows, KIT, tmp_path / "b", form="상장", common=COMMON, first_numbers={"상장번호": "제2026-15호"},
                print_all=False)
    assert "제 2026-16 호" in _text(out["파일"][1])


def test_body_paragraphs_are_not_centered_or_right_aligned():
    """본문(번호·내용·직위)은 양쪽 정렬 — 앞 문단의 가운데·오른쪽 정렬을 물려받지 않는다."""
    for name, lines in (("상장", ("{{상장번호}}", "{{내용}}")), ("임명장", ("{{임명번호}}", "{{내용}}", "{{직위}}", "{{임기}}"))):
        doc = HwpxDocument.open(str(KIT / f"{name}.hwpx"))
        for p in doc.sections[0].paragraphs:
            if any(t in p.text for t in lines):
                assert p.para_pr_id_ref in ("0", 0), (name, p.text)
