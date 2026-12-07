"""출장 서류 견본이 도구로 이름만으로 찾아지고 채워진다."""

import asyncio
import json
import shutil

import pytest

from hwpx_school_mcp import server


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_SCHOOL_HOME", str(tmp_path / "home"))


def _call(name, args):
    r = asyncio.run(server.mcp.call_tool(name, args))
    content = r[0] if isinstance(r, tuple) else r
    return json.loads(content[0].text)


def test_trip_kit_found_by_name():
    assert server._resolve_form_kit("출장").name == "출장"


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv 없음")
def test_trip_report_fill(tmp_path):
    data = tmp_path / "복명.json"
    data.write_text(json.dumps({"서식": "출장복명서", "값": {"출장지": "○○교육지원청"},
                                "명단": {"출장자": [{"소속": "○○중학교", "직위": "교사", "성명": "김○○"}]}},
                               ensure_ascii=False), encoding="utf-8")
    d = _call("form_fill", {"fill_json": str(data), "kit": "출장", "out_file": str(tmp_path / "o.hwpx")})
    assert d["상태"] == "완성", d
    assert "복명내용" in d["안내"]
    assert (tmp_path / "o.hwpx").exists()
