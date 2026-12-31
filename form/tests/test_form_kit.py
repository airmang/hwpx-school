"""서식 채우기 엔진 — 합성 씨앗 킷(kits/학교폭력)으로 한컴 없이 검사한다."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

from form_kit import fill, load_kit, register, slots
from form_kit.__main__ import main

KITS = Path(__file__).resolve().parents[1] / "kits"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "kits"  # 엔진 시험용 합성 서식(선생님께 내놓지 않음)
KIT = FIXTURES / "학교폭력합성"  # 엔진 시험용 합성(실제 견본은 kits/학교폭력)
REAL = KITS / "학교폭력"
KIT_DIRS = {k.name: k for root in (KITS, FIXTURES) for k in sorted(root.iterdir()) if k.is_dir()}
ALL_FORMS = [(n, f) for n, k in KIT_DIRS.items() for f, s in load_kit(k)["서식"].items() if s.get("파일")]
NO_SAMPLE = [k.name for k in sorted(KITS.iterdir()) if load_kit(k).get("견본없음")]


def _tables(path: Path) -> list[list[list[str]]]:
    doc = HwpxDocument.open(str(path))
    return [[[t.cell_map[r][c].cell.text if t.cell_map[r][c].is_anchor else "" for c in range(t.column_count)]
             for r in range(t.row_count)] for t in doc.tables.with_nested]


@pytest.mark.parametrize(("kit_name", "form"), ALL_FORMS)
def test_every_kit_field_reaches_a_cell(kit_name, form, tmp_path):
    """킷의 칸 이름마다 길이 서식의 칸에 닿는다 — 모든 칸에 값을 넣으면 실패도 빈칸도 없다."""
    kit = KIT_DIRS[kit_name]
    spec = load_kit(kit)["서식"][form]
    holders = slots(kit / spec["파일"])["자리표시"]
    values = {k: f"값-{k}" for k in [*spec.get("칸", {}), *holders]}  # 일괄 서식(상장)은 자리표시만 있다
    people = {m: [{h: f"{h}1" for h in r["머리"]}] for m, r in spec.get("명단", {}).items()}
    out = fill({"서식": form, "값": values, "명단": people}, kit, tmp_path / "out.hwpx")
    assert out["ok"], out["실패"]
    assert out["빈칸"] == []
    text = HwpxDocument.open(str(tmp_path / "out.hwpx")).text.plain()
    assert "{{" not in text


def test_blank_if_unknown_and_unknown_field(tmp_path):
    out = fill({"서식": "사안접수보고서", "값": {"사안번호": "○○중-2026-1호", "접수자": "", "없는칸": "x"}},
               KIT, tmp_path / "out.hwpx")
    assert not out["ok"]
    assert out["실패"] == [{"칸": "없는칸", "까닭": "서식에 없는 칸"}]
    assert "접수자" in out["빈칸"] and "관련학생" in out["빈칸"]
    first = _tables(tmp_path / "out.hwpx")[0]
    assert first[0] == ["사안번호", "○○중-2026-1호"]
    assert first[2] == ["접수자", ""]


def test_roster_grows_rows_when_needed(tmp_path):
    people = [{"구분": "피해" if i == 0 else "가해", "학년반": "2-3", "성명": f"학생{i}"} for i in range(5)]
    out = fill({"서식": "사안접수보고서", "값": {}, "명단": {"관련학생": people}}, KIT, tmp_path / "out.hwpx")
    assert out["명단"]["관련학생"] == {"ok": True, "사람": 5, "늘린행": 2}
    roster = next(t for t in _tables(tmp_path / "out.hwpx") if t[0][0] == "구분")
    assert [row[2] for row in roster[1:]] == [f"학생{i}" for i in range(5)]


def test_multiline_value_stays_in_one_cell(tmp_path):
    fill({"서식": "사안접수보고서", "값": {"사안개요": "첫째 줄.\n둘째 줄."}}, KIT, tmp_path / "out.hwpx")
    box = next(t for t in _tables(tmp_path / "out.hwpx") if t[0] == ["사안 개요"])
    assert box[1] == ["첫째 줄.\n둘째 줄."]


def test_register_copies_form_and_lists_blanks(tmp_path):
    kit = tmp_path / "우리교육청"
    out = register(KIT / "사안접수보고서.hwpx", kit, "접수보고")
    assert out["ok"] and (kit / "접수보고.hwpx").exists()
    paths = {s["길"] for s in out["빈칸"]}
    assert {"사안번호 > right", "사안 개요 > down"} <= paths
    saved = json.loads((kit / "kit.json").read_text(encoding="utf-8"))
    assert saved["서식"]["접수보고"] == {"파일": "접수보고.hwpx", "칸": {}}
    # 짝짓기를 쓰면 바로 채울 수 있다(스킬이 하는 일).
    saved["서식"]["접수보고"]["칸"] = {"사안번호": "사안번호 > right"}
    (kit / "kit.json").write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    assert fill({"값": {"사안번호": "1호"}}, kit, tmp_path / "o.hwpx")["채움"] == ["사안번호"]


def test_cli_json_and_exit_codes(tmp_path, capsys):
    data = tmp_path / "d.json"
    data.write_text(json.dumps({"서식": "없는서식"}, ensure_ascii=False), encoding="utf-8")
    assert main(["fill", str(data), "--kit", str(KIT), "-o", str(tmp_path / "o.hwpx")]) == 1
    assert json.loads(capsys.readouterr().out)["까닭"] == "서식 이름을 모름"
    assert main(["fill", str(tmp_path / "없음.json"), "--kit", str(KIT), "-o", str(tmp_path / "o.hwpx")]) == 1
    assert json.loads(capsys.readouterr().out)["까닭"] == "파일 없음"
    assert main(["kit", "--kit", str(KIT)]) == 0


@pytest.mark.parametrize(("script", "kits"), [("씨앗_시험용_학교폭력.py", None), ("씨앗_시험용_회의록.py", ["회의록합성"])])
def test_seed_kit_is_reproducible(script, kits, tmp_path):
    """씨앗 생성기를 다시 돌리면 저장소의 킷과 같은 바이트가 나온다."""
    import runpy

    path = Path(__file__).resolve().parents[1] / "scripts" / script
    main = runpy.run_path(str(path), run_name="seed")["main"]
    if kits is None:
        main(str(tmp_path / "학교폭력합성"))
        kits, root = ["학교폭력합성"], FIXTURES
    else:
        main(str(tmp_path))
        root = FIXTURES
    for name in kits:
        for f in sorted((root / name).iterdir()):
            assert (tmp_path / name / f.name).read_bytes() == f.read_bytes(), f"{name}/{f.name}"


def test_letter_body_keeps_line_breaks_and_school_name_everywhere(tmp_path):
    """실제 학교 가정통신문 서식 — 학교명은 머리와 회신란 '귀하'에, 본문은 줄을 바꿔 넣고, 쓰는 법 안내 글은 남지 않는다."""
    kit = KITS / "가정통신문"
    out = fill({"서식": "가정통신문_회신서", "값": {"학교명": "○○초등학교", "제목": "현장체험학습 안내",
                                              "본문": "첫 문단.\n\n둘째 문단.", "회신제목": "참가 동의서"}},
               kit, tmp_path / "o.hwpx")
    assert out["ok"]
    text = HwpxDocument.open(str(tmp_path / "o.hwpx")).text.plain()
    assert text.count("○○초등학교") == 2 and "첫 문단.\n\n둘째 문단." in text and "자 르 는 선" in text
    assert "{{" not in text and "씁니다" not in text and "Middle School" not in text and "example.kr" not in text
    assert {"회신안내", "작성일", "인사말"} <= set(out["빈칸"])
    # 안내만 하는 통신문에는 회신란이 없다. 원본의 설문 문항도 지웠다.
    plain = HwpxDocument.open(str(kit / "가정통신문.hwpx")).text.plain()
    assert "자 르 는 선" not in plain and "문항" not in plain


@pytest.mark.parametrize("greeting", ["학부모님 안녕하십니까? 봄을 맞아 체험학습을 안내드립니다.",
                                      "학부모님, 안녕하십니까. 봄을 맞아 체험학습을 안내드립니다.",
                                      "봄을 맞아 체험학습을 안내드립니다."])
def test_letter_greeting_is_printed_once(greeting, tmp_path):
    """서식에 '학부모님 안녕하십니까?'가 이미 있다 — 인사말 값이 같은 인사로 시작해도 인쇄물에는 한 번만 나온다."""
    out = fill({"서식": "가정통신문", "값": {"제목": "현장체험학습 안내", "인사말": greeting}},
               KITS / "가정통신문", tmp_path / "g.hwpx")
    text = HwpxDocument.open(str(tmp_path / "g.hwpx")).text.plain()
    assert "인사말" in out["채움"]
    assert text.count("안녕하십니까") == 1 and "학부모님 안녕하십니까?\n봄을 맞아 체험학습을 안내드립니다." in text


def test_real_minutes_fills_item_table_and_asks_for_ledger_form(tmp_path):
    """실제 학교 회의록 서식 — 항목 표 오른쪽 칸을 채우고, 조치대장은 견본이 없어 학교 양식을 달라고 한다."""
    kit = KITS / "회의록"
    out = fill({"서식": "회의록", "값": {"제목": "2027학년도 제1차 정보과 교과협의회 회의록", "회의명": "정보과 교과협의회",
                                     "안건": "1. 평가 계획\n2. 기자재", "후속조치": "- 채점 기준표 공유(담당: 1학년 담당, 기한: 3. 11.)",
                                     "작성자": "김○○"}}, kit, tmp_path / "m.hwpx")
    assert out["ok"] and set(out["채움"]) == {"제목", "회의명", "안건", "후속조치", "작성자"}
    text = HwpxDocument.open(str(tmp_path / "m.hwpx")).text.plain()
    assert "회 의 명\t정보과 교과협의회" in text and "작 성 자:  김○○  (서명)" in text and "○○○○" not in text
    assert fill({"서식": "조치대장", "값": {}}, kit, tmp_path / "l.hwpx")["까닭"] == "학교 양식 필요"


@pytest.mark.parametrize(("form", "fields"), [("사안접수보고서", ["기타사항", "타학교통보", "신고자"]), ("종결동의서", None)])
def test_filled_text_is_black_where_the_form_had_gray_guidance(tmp_path, form, fields):
    """칸에 회색(#BFBFBF·#7F7F7F) 안내 글이나 회색 빈칸이 있던 자리도 채운 글은 검정이고, 글자 크기는 그대로다."""
    kit = KITS / "학교폭력"
    fields = fields or list(json.loads((kit / "kit.json").read_text(encoding="utf-8"))["서식"][form]["칸"])
    out = fill({"서식": form, "값": {k: f"채운 값 {k}\n둘째 줄" for k in fields}}, kit, tmp_path / "f.hwpx")
    assert out["ok"], out["실패"]
    doc = HwpxDocument.open(str(tmp_path / "f.hwpx"))
    runs = [r for t in doc.tables.with_nested for row in t.rows for c in row.cells if c.text.startswith("채운 값")
            for p in c.paragraphs for r in p.runs if r.text.strip()]
    assert len(runs) >= len(fields)
    styles = [doc.styles.char_property(r.char_pr_id_ref) for r in runs]
    assert {s.attributes["textColor"] for s in styles} == {"#000000"}


def test_sample_forms_flow_in_hancom():
    """한/글 2024로 확인한 표 배치 — 회의록 항목 표는 쪽 경계에서 나뉘고, 통신문 틀 밖 글은 제목과 겹치지 않는다."""
    doc = HwpxDocument.open(str(KITS / "회의록" / "회의록.hwpx"))
    items = next(t for t in doc.tables.with_nested if t.cell_map[0][0].cell.text == "회 의 명")
    assert items.treat_as_char is False and items.page_split == "CELL"
    for name in ("가정통신문", "가정통신문_회신서"):
        frame = HwpxDocument.open(str(KITS / "가정통신문" / f"{name}.hwpx")).sections[0].paragraphs[0].tables[0]
        assert frame.text_wrap == "TOP_AND_BOTTOM"
        body = next(t for t in frame.cell(3, 0).tables if "{{본문}}" in t.cell(0, 0).text)
        assert body.treat_as_char is False and body.page_split == "CELL"  # 긴 본문의 끝 줄이 잘리지 않는다


NOTICE = """1. 방학 기간: 2026. 12. 31.(목) ~ 2027. 2. 28.(일)
2. 개학일: 2027. 3. 2.(화)

■ 방학 중 생활 안전 수칙
1. 교통안전: 빙판길에서는 천천히 걷고, 자전거·전동킥보드를 탈 때는 안전모를 씁니다(전동킥보드는 면허 필요).
2. 화재·난방 안전: 전기난로·전기장판을 켜 둔 채 잠들거나 외출하지 않습니다.
3. 겨울 놀이 안전: 얼어붙은 강·저수지에 들어가지 않고, 스키·눈썰매는 보호장비를 갖추고 탑니다.
4. 건강: 손을 자주 씻고, 감염병 증상이 있으면 진료를 받고 쉽니다. 규칙적인 생활 리듬을 지킵니다.
5. 사이버 안전: 불법 도박, 다른 사람의 사진·영상 합성·유포(딥페이크), 사이버 따돌림은 범죄가 될 수 있습니다.
6. 유해 환경: 흡연·음주·약물 오남용을 하지 않고, 청소년 출입 금지 업소에 가지 않습니다.
7. 외출: 행선지·동행자·귀가 시각을 보호자께 알리고, 늦은 밤에는 다니지 않습니다.

■ 도움이 필요할 때: 학교폭력은 117, 긴급 상황은 112·119로 알리고 담임 선생님께도 연락해 주십시오.

가정에서도 자녀와 위 내용을 함께 읽어 주시기 바랍니다. 가정에 건강과 행복이 함께하시길 빕니다."""


@pytest.mark.parametrize(("form", "values"), [
    ("가정통신문", {"본문": NOTICE + "\n한 줄 더\n한 줄 더", "핵심안내": "개학 2027. 3. 2.(화)\n등교 08:40까지"}),
    ("가정통신문_회신서", {"본문": "\n".join(f"{i}. 안내 항목" for i in range(1, 13)), "핵심안내": "회신서 제출 - 3. 10.(수)까지",
                    "회신내용": "□ 참가합니다   □ 참가하지 않습니다", "회신안내": "3. 10.(수)까지 담임 선생님께 내 주십시오."}),
])
def test_letter_keeps_its_last_lines_on_page_one(tmp_path, form, values):
    """본문이 한 쪽을 거의 채워도 끝줄이 1쪽에 남는다(예전 견본은 둘 다 2쪽). 본문 글은 상자 위아래 선에서 떨어져 있다."""
    from hwpx.layout.pages import estimate_pages

    values = values | {"작성일": "2026. 12. 30.", "학교장": "가 온 중 학 교 장",
                       "인사말": "겨울방학을 맞아 자녀들이 건강하고 안전하게 지낼 수 있도록 방학 기간과 생활 안전 수칙을 안내해 드립니다."}
    out = tmp_path / "o.hwpx"
    assert fill({"서식": form, "값": values}, KITS / "가정통신문", out)["ok"]
    assert estimate_pages(str(out)).pages == 1
    frame = HwpxDocument.open(str(out)).sections[0].paragraphs[0].tables[0]
    assert all(line in frame.cell(4, 0).text for line in ("2026. 12. 30.", "가 온 중 학 교 장", values.get("회신안내", "")))
    margins = frame.cell(3, 0).paragraphs[-1].tables[0].cell(0, 0).margins
    assert (margins.top, margins.bottom) == (566, 566)


def test_long_roster_flows_across_pages(tmp_path):
    """명단이 쪽보다 길면 표를 쪽을 넘어 흐르게 고친다 — 한/글이 아래를 잘라 뒷사람이 인쇄되지 않는 일을 막는다."""
    people = [{"구분": "목격", "학년반": "2-3", "성명": f"학생{i}"} for i in range(60)]
    out = fill({"서식": "사안접수보고서", "값": {"사안개요": "\n".join(["줄"] * 30)}, "명단": {"관련학생": people}},
               KIT, tmp_path / "out.hwpx")
    assert out["쪽넘김표"] >= 1
    doc = HwpxDocument.open(str(tmp_path / "out.hwpx"))
    roster = next(t for t in doc.tables.with_nested if t.cell_map[0][0].cell.text == "구분")
    assert roster.treat_as_char is False and roster.page_split == "CELL"
    short = fill({"서식": "사안접수보고서", "값": {"사안번호": "1호"}}, KIT, tmp_path / "short.hwpx")
    assert short["쪽넘김표"] == 0  # 쪽 안에 드는 서식은 건드리지 않는다


@pytest.mark.parametrize(("kit_name", "form"), [(k, f) for k, f in ALL_FORMS if "출처" not in load_kit(KIT_DIRS[k])])
def test_empty_seed_form_fits_one_page(kit_name, form):
    """빈 견본 서식은 한 쪽이다(python-hwpx 쪽 수 추정 — 최종은 한/글 렌더)."""
    from hwpx.layout.pages import estimate_pages

    spec = load_kit(KIT_DIRS[kit_name])["서식"][form]
    assert estimate_pages(str(KIT_DIRS[kit_name] / spec["파일"])).pages == 1


@pytest.mark.parametrize("kit_name", NO_SAMPLE)
def test_kit_without_sample_asks_for_school_form(kit_name, tmp_path):
    """학교마다 양식이 다른 장르는 견본 서식이 없다 — 채우기·일괄은 지어 낸 모양 대신 '학교 양식 필요'로 멈춘다."""
    from form_kit import merge

    kit = KITS / kit_name
    assert [f.name for f in kit.iterdir()] == ["kit.json"]
    for form, spec in load_kit(kit)["서식"].items():
        assert "파일" not in spec
        out = fill({"서식": form, "값": {}}, kit, tmp_path / "o.hwpx")
        assert out == {"ok": False, "까닭": "학교 양식 필요", "서식": form, "킷": kit_name}
        if "일괄" in spec:
            assert merge([{"성명": "가"}], kit, tmp_path / "m", form=form)["까닭"] == "학교 양식 필요"


def test_mark_turns_sample_text_into_placeholders(tmp_path):
    """등록한 학교 서식의 보기 글(상장 '홍길동')을 자리표시로 바꾼다 — 못 찾은 글은 알린다."""
    from form_kit import mark

    kit = tmp_path / "우리학교-상장"
    register(FIXTURES / "상장" / "상장.hwpx", kit, "상장")
    out = mark(kit, "상장", {"{{수상자}}": "성명", "없는 글": "학년반"})
    assert out["바꿈"] == {"{{성명}}": 1} and out["못찾음"] == ["없는 글"] and not out["ok"]
    assert "성명" in out["자리표시"] and "수상자" not in out["자리표시"]

def test_table_captions_keep_with_table():
    """'관련학생' 같은 표 이름 줄은 표와 같은 쪽에 남는다(다음 문단과 함께) — 이름만 쪽 끝에 홀로 남지 않게."""
    import re
    import zipfile

    for form in ("사안접수보고서", "전담기구심의결과보고서", "결과보고서"):
        z = zipfile.ZipFile(KIT / f"{form}.hwpx")
        header = z.read("Contents/header.xml").decode()
        section = z.read("Contents/section0.xml").decode()
        ref = re.search(r'<hp:p [^>]*paraPrIDRef="(\d+)"[^>]*>(?:(?!</hp:p>).)*?<hp:t>관련학생</hp:t>', section, re.S).group(1)
        pr = re.search(rf'<hh:paraPr id="{ref}".*?</hh:paraPr>', header, re.S).group(0)
        assert 'keepWithNext="1"' in pr, form


def test_roster_header_repeats_and_unknown_column_is_reported(tmp_path):
    out = fill({"서식": "사안접수보고서", "명단": {"관련학생": [{"성명": "김○○", "학번": "20301"}]}}, KIT, tmp_path / "o.hwpx")
    assert out["실패"] and "학번" in out["실패"][0]["칸"]
    doc = HwpxDocument.open(str(tmp_path / "o.hwpx"))
    roster = next(t for t in doc.tables.with_nested if t.cell_map[0][0].cell.text == "구분")
    assert roster.repeat_header


def test_real_violence_forms_fill_checks_and_roster(tmp_path):
    """실제 교육청 서식 견본 — □ 자리는 값을 주면 ■, 안 주면 □가 남고, 관련학생이 4명을 넘으면 명단 칸 안에서 행이 는다."""
    people = [{"학교명": "○○중", "학번": f"2030{i}", "성명": f"학생{i}"} for i in range(1, 6)]
    out = fill({"서식": "사안접수보고서", "값": {"사안번호": "○○중-2026-3호", "유형_언어폭력": "■"},
                "명단": {"관련학생": people}}, REAL, tmp_path / "o.hwpx")
    assert out["ok"] and out["명단"]["관련학생"]["늘린행"] == 1
    text = HwpxDocument.open(str(tmp_path / "o.hwpx")).text.plain()
    assert "○○중-2026-3호" in text and "■언어폭력" in text and "□폭행" in text and "OO고등학교" in text
    assert "{{" not in text and text.index("학생5") < text.index("기타 사항")
    roster = next(t for t in HwpxDocument.open(str(tmp_path / "o.hwpx")).tables.with_nested if t.cell_map[0][0].cell.text == "관련학생"
                  and t.column_count > 2)  # 1쪽 표와 나눈 둘째 쪽 표
    label = next(roster.cell_map[r][0] for r in range(roster.row_count) if roster.cell_map[r][0].cell.text == "관련학생")
    assert label.row_span == 6  # 세로 병합 이름칸도 같이 는다


def test_rows_reads_follow_up_cell_of_last_minutes(tmp_path):
    """지난 회의록의 '후속 조치' 칸을 읽어 다음 회의록의 '지난 조치 확인'으로 잇는다 — 조치대장 서식이 없어도 된다."""
    from form_kit import rows

    kit = KITS / "회의록"
    todo = "- 채점 기준표 공유(담당: 1학년 담당, 기한: 3. 11.)\n- 노트북 점검 요청(담당: 정보부장, 기한: 3. 15.)"
    fill({"서식": "회의록", "값": {"회의명": "3월 정보과 교과협의회", "후속조치": todo}}, kit, tmp_path / "m.hwpx")
    got = rows(tmp_path / "m.hwpx", kit, "회의록")
    assert got["ok"] and got["칸"]["후속조치"] == todo and got["칸"]["회의명"] == "3월 정보과 교과협의회"
    assert got["칸"]["장소"] == "" and got["명단"] == {}
    assert rows(tmp_path / "m.hwpx", kit)["까닭"] == "서식 이름을 모름"  # 회의록·조치대장 둘 중 하나를 고른다


@pytest.mark.parametrize(("kit", "form", "names"), [
    ("회의록", "회의록", ["제목", "부서", "작성일", "작성자", "확인자"]),
    ("학교폭력", "사안접수보고서", ["학교명", "사안번호", "유형_폭행"]),
    ("가정통신문", "가정통신문", ["제목", "본문", "학교명"]),
])
def test_kit_info_shows_text_slots(kit, form, names, capsys):
    """칸 이름 안내에 글 속 자리(기본값)도 나온다 — 빠지면 AI가 못 채워 견본 글(20○○학년도 …)이 남는다."""
    assert main(["kit", "--kit", str(KITS / kit)]) == 0
    info = json.loads(capsys.readouterr().out)["서식"][form]
    assert set(names) <= set(info["칸"]) | set(info.get("자리", {}))


def test_form_keeps_a_preexisting_cut_table(tmp_path):
    source = tmp_path / "form.hwpx"
    (tmp_path / "kit.json").write_text(json.dumps({"이름": "검사", "서식": {"신청": {"파일": source.name}}}))
    with HwpxDocument.new() as doc:
        table = doc.add_table(1, 1, treat_as_char=True)
        table.set_row_height(0, 140000)
        table.cell(0, 0).text = "{{이름}}"
        source.write_bytes(doc.to_bytes())
    output = tmp_path / "out.hwpx"
    result = fill({"서식": "신청", "값": {"이름": "확인"}}, tmp_path, output)
    assert result["ok"] and result["쪽넘김표"] == 0
    assert any("마지막 행" in note for note in result["경고"])
    with HwpxDocument.open(output) as doc:
        assert doc.tables[0].treat_as_char and doc.tables[0].cell(0, 0).text == "확인"


def test_only_new_overflow_changes_in_a_mixed_document(tmp_path: Path):
    from form_kit import _cut_indices, _flow_new_tables
    from hwpx import HwpxDocument

    source = tmp_path / "mixed.hwpx"
    with HwpxDocument.new() as doc:
        old = doc.add_table(1, 1, treat_as_char=True)
        old.page_split = "NONE"
        old.cell(0, 0).add_table(1, 1).cell(0, 0).text = "안쪽 표"
        old.set_row_height(0, 140000)
        doc.add_table(1, 1, treat_as_char=True)
        doc.add_table(1, 1, treat_as_char=True)
        source.write_bytes(doc.to_bytes())
    with HwpxDocument.open(source) as doc:
        doc.tables[0].insert_rows(0, 1, copy_content=True)
        assert len(doc.tables.all) == 3 and len(doc.tables.with_nested) == 5
        doc.tables[0].set_row_height(0, 150000)
        doc.tables[1].set_row_height(0, 140000)
        assert _flow_new_tables(doc, _cut_indices(source)) == (1, True)
        data = doc.to_bytes()
    with HwpxDocument.open(data) as doc:
        old, new, short = doc.tables.all
        assert old.treat_as_char and old.page_split == "NONE"
        assert not new.treat_as_char and new.page_split == "CELL"
        assert short.treat_as_char
