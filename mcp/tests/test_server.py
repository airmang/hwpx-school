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
