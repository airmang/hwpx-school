"""도구 목록·양식 찾기 — 엔진·한/글 없이 돈다."""

import asyncio
import json
import re

import pytest

from hwpx_school_mcp import server

FIX = server.engines.repo_root() / "form" / "tests" / "fixtures" / "kits"  # 견본 없는 장르의 시험용 합성 서식


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_SCHOOL_HOME", str(tmp_path / "home"))


def _call(name, args):
    r = asyncio.run(server.mcp.call_tool(name, args))
    content = r[0] if isinstance(r, tuple) else r
    return json.loads(content[0].text)


def test_tool_names_are_ascii_with_korean_titles():
    tools = asyncio.run(server.mcp.list_tools())
    assert {"check_setup", "exam_build", "exam_check", "exam_from_hwp", "worksheet_build", "report_build"} <= {t.name for t in tools}
    for t in tools:
        assert re.fullmatch(r"[a-z_]+", t.name)  # 모든 클라이언트가 받는 이름
        assert re.search(r"[가-힣]", t.title or "")


def test_instructions_carry_teacher_wording_rules():
    assert "기술_기록" in server.INSTRUCTIONS and "선생님" in server.INSTRUCTIONS


def test_no_school_form_asks_to_register(tmp_path):
    md = tmp_path / "a.md"
    md.write_text("---\n---\n", encoding="utf-8")
    d = _call("exam_build", {"manuscript": str(md)})
    assert d["상태"] == "양식 등록 필요"


def test_missing_file_is_plain(tmp_path):
    d = _call("exam_check", {"manuscript": str(tmp_path / "없음.md")})
    assert d["상태"] == "멈춤" and "찾지 못했습니다" in d["안내"]


def test_registered_exam_form_is_found(tmp_path):
    kit = tmp_path / "home" / "학교양식" / "우리학교-원안지"
    kit.mkdir(parents=True)
    (kit / "kit.json").write_text(json.dumps({"form": {"basename": "f.hwpx"}, "boxes": {}}), encoding="utf-8")
    (kit / "f.hwpx").write_bytes(b"")
    assert server._resolve_kit(None, "시험지") == kit.resolve()
    assert server._resolve_form(kit, None) == (kit / "f.hwpx").resolve()
    d = _call("list_school_forms", {})
    assert "우리학교-원안지(시험지)" in d["안내"]


def test_sample_kit_by_name():
    assert server._resolve_kit("synthetic", "시험지").name == "synthetic"


def test_form_kit_found_by_name_and_listed(tmp_path):
    assert server._resolve_form_kit("학교폭력").name == "학교폭력"  # 저장소 견본
    mine = tmp_path / "home" / "학교양식" / "우리교육청-학교폭력"
    mine.mkdir(parents=True)
    (mine / "kit.json").write_text(json.dumps({"서식": {}}), encoding="utf-8")
    assert server._resolve_form_kit("우리교육청-학교폭력") == mine.resolve()
    assert "우리교육청-학교폭력(서식)" in _call("list_school_forms", {})["안내"]
    assert _call("form_kit_info", {"kit": "없는서식"})["상태"] == "멈춤"


@pytest.mark.skipif(__import__("shutil").which("uv") is None, reason="uv 없음")
def test_form_fill_reports_blanks_in_plain_words(tmp_path):
    data = tmp_path / "접수.json"
    data.write_text(json.dumps({"서식": "사안접수보고서", "값": {"사안번호": "○○중-2026-1호"},
                                "명단": {"관련학생": [{"학번": "20301", "성명": "김○○"}]}}, ensure_ascii=False),
                    encoding="utf-8")
    d = _call("form_fill", {"fill_json": str(data), "kit": "학교폭력", "out_file": str(tmp_path / "o.hwpx")})
    assert d["상태"] == "완성", d
    assert "비워 둔 칸" in d["안내"] and "접수일시" in d["안내"]
    assert (tmp_path / "o.hwpx").exists()


@pytest.mark.skipif(__import__("shutil").which("uv") is None, reason="uv 없음")
def test_form_check_mapping_reads_sample_kit_and_flags_unmapped(tmp_path):
    d = _call("form_check_mapping", {"kit": "학교폭력"})
    assert d["상태"] == "완성", d
    assert "칸마다 이름" in d["다음_할_일"][0]
    mine = tmp_path / "home" / "학교양식" / "가상교육청-학교폭력"
    sample = FIX / "학교폭력합성"  # 자리표시 없는 남의 서식처럼 — 등록만 하고 아직 짝짓지 않음
    d = _call("form_register", {"form_file": str(sample / "결과보고서.hwpx"), "kit": "가상교육청-학교폭력",
                                "name": "자체해결결과보고서"})
    assert d["상태"] == "완성", d
    d = _call("form_check_mapping", {"kit": "가상교육청-학교폭력"})
    assert d["상태"] == "확인할 곳 있음" and "자체해결결과보고서" in d["안내"]
    rec = json.loads(d["기술_기록"])
    assert "사안접수보고서" in rec["표준에만있는서식"]  # 장르 이름으로 표준 견본을 찾았다
    assert "사안조사내용" in rec["서식"][0]["표준에서빠짐"]
    assert (mine / "kit.json").exists()


def test_renew_document_flags_weekdays_and_leftovers(tmp_path):
    src = tmp_path / "작년.hwpx"
    make = ("from hwpx.document import HwpxDocument; d = HwpxDocument.new(seed=0); "
            "d.add_paragraph('2026학년도 상담 주간: 2026. 3. 23.(월), 담당 김○○'); d.save(r'%s')" % src)
    assert server.engines.run("form", ["python", "-c", make], module=False).code == 0  # 엔진 쪽 python-hwpx로 만든다
    rules = tmp_path / "r.json"
    rules.write_text(json.dumps({"바꾸기": [{"찾기": "2026", "바꿀글": "2027"}], "옛값": ["김○○"]}), encoding="utf-8")
    d = _call("renew_document", {"source_file": str(src), "rules_json": str(rules), "out_file": str(tmp_path / "o.hwpx")})
    assert d["상태"] == "확인할 곳 있음", d
    assert any("화요일" in c for c in d["확인할_곳"]) and any("김○○" in c for c in d["확인할_곳"])
    assert src.exists() and (tmp_path / "o.hwpx").exists()


@pytest.mark.skipif(__import__("shutil").which("uv") is None, reason="uv 없음")
def test_review_document_reports_without_changing(tmp_path):
    sample = server.engines.repo_root() / "form" / "kits" / "결재검토" / "견본_검토할공문.hwpx"
    before = sample.read_bytes()
    d = _call("review_document", {"source_file": str(sample)})
    assert d["상태"] == "확인할 곳 있음", d
    assert any("월요일" in c for c in d["확인할_곳"]) and any("더하면 258" in c for c in d["확인할_곳"])
    assert not any("1234-5678" in c for c in d["확인할_곳"])
    assert any("'일일히' → '일일이'" in c for c in d["확인할_곳"])
    assert any(c.startswith("[이중피동·고쳐야 함]") for c in d["확인할_곳"])
    assert sample.read_bytes() == before


def test_compare_documents_lists_mismatches_in_plain_words():
    kit = server.engines.repo_root() / "form" / "kits" / "문서대조"
    plan, result = kit / "견본_계획서.hwpx", kit / "견본_결과보고서.hwpx"
    before = plan.read_bytes(), result.read_bytes()
    d = _call("compare_documents", {"first_file": str(plan), "second_file": str(result)})
    assert d["상태"] == "확인할 곳 있음", d
    fixes = " ".join(d["고칠_곳"])
    assert "30명" in fixes and "28명" in fixes and "1,450,000원" in fixes and "3번째 글자만 다름" in fixes
    assert "박마버" not in fixes and "2027. 7. 30." in " ".join(d["확인할_곳"])
    assert (plan.read_bytes(), result.read_bytes()) == before
    same = _call("compare_documents", {"first_file": str(plan), "second_file": str(plan)})
    assert same["상태"] == "완성"


def test_read_official_letter_gives_deadlines():
    letter = server.engines.repo_root() / "form" / "kits" / "문서대조" / "견본_공문.hwpx"
    d = _call("read_official_letter", {"source_file": str(letter)})
    assert d["상태"] == "완성", d
    assert "독서 동아리" in d["안내"] and any("2027. 3. 19.(금)" in x for x in d["확인할_곳"])
    assert json.loads(d["기술_기록"])["수신"] == "관내 중학교장"


def test_form_check_lists_fixes_in_plain_words(tmp_path):
    data = tmp_path / "계획.json"
    data.write_text(json.dumps({"서식": "평가계획서", "값": {}, "명단": {"평가영역": [
        {"구분": "지필", "평가 영역": "1회", "반영 비율": "50", "만점": "100", "평가 시기": "4월"},
        {"구분": "수행", "평가 영역": "발표", "반영 비율": "40", "만점": "40", "평가 시기": "5월"}]}},
        ensure_ascii=False), encoding="utf-8")
    plan = tmp_path / "계획.hwpx"
    assert _call("form_fill", {"fill_json": str(data), "kit": str(FIX / "평가계획"), "out_file": str(plan)})["상태"] == "완성"
    d = _call("form_check", {"document": str(plan), "kit": str(FIX / "평가계획")})
    assert d["상태"] == "확인할 곳 있음", d
    assert any("합이 90입니다" in x for x in d["고칠_곳"])
    assert any("성취기준 목록을 받지 않아" in x for x in d["확인할_곳"])


def test_form_read_rows_carries_action_ledger(tmp_path):
    data = tmp_path / "조치.json"
    data.write_text(json.dumps({"서식": "조치대장", "값": {"회의명": "3월 교과협의회"}, "명단": {"조치": [
        {"번호": "1", "조치 사항": "채점 기준표 공유", "담당": "1학년 담당", "기한": "3. 11.", "조치 결과": "완료"}]}},
        ensure_ascii=False), encoding="utf-8")
    ledger = tmp_path / "조치대장.hwpx"
    # 기본 회의록 설정에는 조치대장 견본이 없다 — 학교 양식을 달라고 멈춘다.
    assert _call("form_fill", {"fill_json": str(data), "kit": "회의록", "out_file": str(ledger)})["상태"] == "멈춤"
    kit = str(FIX / "회의록합성")
    assert _call("form_fill", {"fill_json": str(data), "kit": kit, "out_file": str(ledger)})["상태"] == "완성"
    d = _call("form_read_rows", {"document": str(ledger), "kit": kit, "name": "조치대장"})
    assert d["상태"] == "완성" and "조치 1줄" in d["안내"], d
    assert json.loads(d["기술_기록"])["명단"]["조치"][0]["조치 결과"] == "완료"
    d = _call("form_read_rows", {"document": str(ledger), "kit": kit})
    assert d["상태"] == "멈춤" and "조치대장" in d["다음_할_일"][0]


def test_form_merge_preview_then_make(tmp_path):
    names = tmp_path / "명단.csv"
    names.write_text("학년,반,이름,상명\n2,3,김가나,최우수상\n2,4,이다라,우수상\n", encoding="utf-8-sig")
    common = {"수여일": "2026. 12. 7.", "학교장": "○○중학교장", "대회명": "독서 골든벨", "내용": "위 학생은 …"}
    pre = _call("form_merge", {"names_file": str(names), "kit": str(FIX / "상장"), "form": "상장", "common": common, "preview": True})
    assert "2명" in pre["안내"] and "상장번호" in " ".join(pre["다음_할_일"])  # 지어 넣지 않고 묻는다
    assert not (tmp_path / "home" / "만든문서").exists() or not any((tmp_path / "home" / "만든문서").rglob("*.hwpx"))
    d = _call("form_merge", {"names_file": str(names), "kit": str(FIX / "상장"), "form": "상장",
                             "common": {**common, "상장번호": "2026-1"},
                             "out_dir": str(tmp_path / "o")})
    assert d["상태"] == "완성", d
    assert "2장" in d["안내"] and "한 번에 인쇄할 파일" in d["파일"]
    assert len(list((tmp_path / "o").glob("00*.hwpx"))) == 2


@pytest.mark.skipif(__import__("shutil").which("uv") is None, reason="uv 없음")
def test_form_merge_asks_which_form_and_bad_names(tmp_path):
    names = tmp_path / "명단.csv"
    names.write_text("이름\n김가나\n", encoding="utf-8")
    assert _call("form_merge", {"names_file": str(names)})["상태"] == "선택 필요"
    bad = tmp_path / "명단.txt"
    bad.write_text("x", encoding="utf-8")
    assert _call("form_merge", {"names_file": str(bad), "kit": str(FIX / "상장"), "form": "상장"})["상태"] == "멈춤"


def test_record_check_reports_over_and_flags(tmp_path, monkeypatch):
    from hwpx_school_mcp import engines

    out = {"ok": False, "학년도기준": 2026, "근거": "", "넘음": 1, "확인": 1, "알림": [],
           "붙여넣기": str(tmp_path / "나이스_붙여넣기.txt"),
           "글": [{"번호": "1", "성명": "김○○", "영역": "행특", "과목": "", "글자": 310, "바이트": 930, "한도": 300,
                  "넘은글자": 10, "확인": [{"낱말": "토익", "까닭": "공인어학시험"}]}]}
    seen = {}

    def fake_run(engine, args, **kw):
        seen["args"] = args
        return engines.Run(1, json.dumps(out, ensure_ascii=False), "")

    monkeypatch.setattr(engines, "run", fake_run)
    data = tmp_path / "글.json"
    data.write_text("{}", encoding="utf-8")
    d = _call("record_check", {"records_json": str(data), "out_dir": str(tmp_path)})
    assert seen["args"][:2] == ["form_kit", "neis"] and seen["args"][4].endswith("학생부")
    assert d["상태"] == "확인할 곳 있음"
    assert "1번 행특: 10자 넘음" in d["확인할_곳"]
    assert "나이스" in d["다음_할_일"][0]


def test_report_build_tells_blanks_and_wrong_total(tmp_path):
    plan = tmp_path / "예산.json"
    plan.write_text(json.dumps({"blocks": [
        {"role": "예산표", "rows": [{"항목": "강사비", "금액": "300,000"}, {"항목": "인쇄비", "금액": "100,000"}],
         "values": {"합계": "500,000"}},
    ]}, ensure_ascii=False), encoding="utf-8")
    d = _call("report_build", {"plan_json": str(plan), "out_file": str(tmp_path / "o.hwpx")})
    assert d["상태"] == "확인할 곳 있음", d
    assert "합계" in d["안내"] and "400,000" in d["확인할_곳"][0]
    assert "산출근거" in d["안내"]  # 비운 칸을 알린다
    assert (tmp_path / "o.hwpx").exists()


def test_report_build_puts_photos_and_says_what_is_missing(tmp_path):
    import struct
    import zlib

    def png(w, h):
        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
        raw = (b"\0" + b"\x80" * 3 * w) * h
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))

    (tmp_path / "사진").mkdir()
    (tmp_path / "사진" / "1.png").write_bytes(png(40, 30))
    plan = tmp_path / "결과.json"
    plan.write_text(json.dumps({"blocks": [
        {"role": "사진", "pictures": [{"file": "사진/1.png", "caption": "공개 수업"}, "사진/없음.jpg"]},
        {"role": "조직도", "values": {"위": "교장"}, "columns": [{"부서": "교무", "사람": ""}]},
    ]}, ensure_ascii=False), encoding="utf-8")
    d = _call("report_build", {"plan_json": str(plan), "out_file": str(tmp_path / "o.hwpx")})
    assert d["상태"] == "확인할 곳 있음", d
    assert d["확인할_곳"] == ["사진 파일을 찾지 못했습니다: 없음.jpg"]
    assert "조직도 1째 칸(사람)" in d["안내"]
    assert any("[입력]-[그림]" in t for t in d["다음_할_일"])
    assert "PICTURE" not in json.dumps(d["안내"], ensure_ascii=False)


@pytest.mark.skipif(__import__("shutil").which("uv") is None, reason="uv 없음")
def test_pseudonymize_and_restore_never_return_real_names(tmp_path):
    sample = server.engines.repo_root() / "form" / "kits" / "가명화" / "견본_가명화할문서.hwpx"
    src = tmp_path / "홍길동_사안기록.hwpx"
    src.write_bytes(sample.read_bytes())
    d = _call("pseudonymize_document", {"source_file": str(src)})
    assert d["상태"] == "확인할 곳 있음", d
    assert "홍길동" not in json.dumps(d, ensure_ascii=False) and "010-0000-0001" not in json.dumps(d, ensure_ascii=False)
    assert "학생A(홍○○)" in d["안내"] and any("[짐작] 학생C" in c for c in d["확인할_곳"])
    made = d["파일"]["가명 문서"]
    assert made.endswith("학생A_사안기록_가명.hwpx")
    b = _call("restore_real_names", {"source_file": made})  # 대응표 하나 — 저절로 찾는다
    assert b["상태"] == "완성", b
    assert "홍길동" not in json.dumps(b, ensure_ascii=False)
    assert b["파일"]["문서"].endswith("학생A_사안기록_실명.hwpx")
def test_find_standards_gives_verbatim_text_with_attribution():
    d = _call("find_standards", {"query": "[9과01-01], 9과77-01"})
    assert d["상태"] == "확인할 곳 있음", d
    assert d["자료"][0]["코드"] == "[9과01-01]" and d["자료"][0]["성취기준"].endswith("있다.")
    assert "CC BY 4.0" in d["출처"] and "교육부" in d["출처"]
    assert any("[9과77-01]" in x for x in d["확인할_곳"])
    assert _call("find_standards", {})["상태"] == "선택 필요"
    d = _call("find_standards", {"query": "광합성", "school_level": "중"})
    assert d["상태"] == "완성" and all(x["학교급"] == "중학교" for x in d["자료"])


@pytest.mark.skipif(__import__("shutil").which("uv") is None, reason="uv 없음")
def test_form_check_with_standards_scope(tmp_path):
    data = tmp_path / "계획.json"
    data.write_text(json.dumps({"서식": "평가계획서", "값": {}, "명단": {
        "평가영역": [{"구분": "지필", "평가 영역": "1회", "반영 비율": "100", "만점": "100", "평가 시기": "4월"}],
        "성취기준": [{"성취기준": "[9과01-01] …", "평가 영역": "1회", "평가 방법": "선택형"}]}}, ensure_ascii=False),
        encoding="utf-8")
    plan = tmp_path / "계획.hwpx"
    assert _call("form_fill", {"fill_json": str(data), "kit": str(FIX / "평가계획"), "out_file": str(plan)})["상태"] == "완성"
    d = _call("form_check", {"document": str(plan), "kit": str(FIX / "평가계획"), "standards_scope": "9과01"})
    assert any("빠진 성취기준" in x and "[9과01-02]" in x for x in d["고칠_곳"]), d
    d = _call("form_check", {"document": str(plan), "kit": str(FIX / "평가계획"), "standards_scope": "9수99"})
    assert d["상태"] == "멈춤" and "9수99" in d["안내"]


def test_form_read_rows_reads_follow_up_of_last_minutes(tmp_path):
    data = tmp_path / "회의.json"
    data.write_text(json.dumps({"서식": "회의록", "값": {"회의명": "3월 교과협의회",
                                                   "후속조치": "- 채점 기준표 공유(담당: 1학년 담당, 기한: 3. 11.)"}},
                               ensure_ascii=False), encoding="utf-8")
    minutes = tmp_path / "회의록.hwpx"
    assert _call("form_fill", {"fill_json": str(data), "kit": "회의록", "out_file": str(minutes)})["상태"] == "완성"
    d = _call("form_read_rows", {"document": str(minutes), "kit": "회의록", "name": "회의록"})
    assert d["상태"] == "완성" and "칸 2개" in d["안내"], d
    assert json.loads(d["기술_기록"])["칸"]["후속조치"].startswith("- 채점 기준표 공유")
