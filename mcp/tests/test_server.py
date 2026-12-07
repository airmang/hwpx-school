"""도구 목록·양식 찾기 — 엔진·한/글 없이 돈다."""

import asyncio
import json
import re

import pytest

from hwpx_school_mcp import server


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
                                "명단": {"관련학생": [{"구분": "피해", "성명": "김○○"}]}}, ensure_ascii=False),
                    encoding="utf-8")
    d = _call("form_fill", {"fill_json": str(data), "kit": "학교폭력", "out_file": str(tmp_path / "o.hwpx")})
    assert d["상태"] == "완성", d
    assert "비워 둔 칸" in d["안내"] and "접수일시" in d["안내"]
    assert (tmp_path / "o.hwpx").exists()


@pytest.mark.skipif(__import__("shutil").which("uv") is None, reason="uv 없음")
def test_form_merge_preview_then_make(tmp_path):
    names = tmp_path / "명단.csv"
    names.write_text("학년,반,이름,상명\n2,3,김가나,최우수상\n2,4,이다라,우수상\n", encoding="utf-8-sig")
    common = {"수여일": "2026. 12. 7.", "학교장": "○○중학교장", "대회명": "독서 골든벨", "내용": "위 학생은 …"}
    pre = _call("form_merge", {"names_file": str(names), "form": "상장", "common": common, "preview": True})
    assert "2명" in pre["안내"] and "상장번호" in " ".join(pre["다음_할_일"])  # 지어 넣지 않고 묻는다
    assert not (tmp_path / "home" / "만든문서").exists() or not any((tmp_path / "home" / "만든문서").rglob("*.hwpx"))
    d = _call("form_merge", {"names_file": str(names), "form": "상장", "common": {**common, "상장번호": "2026-1"},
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
    assert _call("form_merge", {"names_file": str(bad), "form": "상장"})["상태"] == "멈춤"
