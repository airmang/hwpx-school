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
