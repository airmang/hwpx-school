"""시작 파일(mcp/launch·launch.cmd) — 선생님 PC에 uv가 없어도 플러그인이 스스로 서버를 띄우는 길."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MCP = ROOT / "mcp"


def test_플러그인은_시작_파일로_서버를_띄운다():
    conf = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["mcpServers"]["hwpx-school"]
    # 확장자 없이 부른다 — macOS·Linux는 launch(sh), Windows는 PATHEXT로 launch.cmd가 골라진다.
    assert conf["command"] == "${CLAUDE_PLUGIN_ROOT}/mcp/launch"
    assert (MCP / "launch").is_file() and (MCP / "launch.cmd").is_file()


def test_윈도_시작_파일은_ASCII만_쓴다():
    # cmd는 .cmd를 OEM 코드 페이지(한국어 Windows는 949)로 읽는다 — UTF-8 한글이 따옴표·괄호를 삼킬 수 있다.
    (MCP / "launch.cmd").read_bytes().decode("ascii")


def test_윈도_시작_파일은_표준_출력을_더럽히지_않는다():
    # 표준 출력은 MCP 통로다 — echo와 설치 기록은 모두 표준 오류로.
    for line in (MCP / "launch.cmd").read_text(encoding="ascii").splitlines():
        s = line.strip().lower()
        if s.startswith("echo ") and not s.startswith("echo off"):
            assert s.endswith("1>&2"), line
        if s.startswith("powershell"):
            assert "1>&2" in s and "<nul" in s, line


@pytest.mark.skipif(sys.platform == "win32", reason="sh 시작 파일")
def test_uv가_PATH에_없어도_홈의_uv를_찾아_서버를_띄운다(tmp_path):
    home = tmp_path / "home"
    bin_ = home / ".local" / "bin"
    bin_.mkdir(parents=True)
    fake = bin_ / "uv"
    fake.write_text('#!/bin/sh\necho "ROOT=$HWPX_SCHOOL_ROOT UV=$HWPX_SCHOOL_UV ARGS=$*"\n', encoding="utf-8")
    fake.chmod(0o755)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    p = subprocess.run(["sh", str(MCP / "launch")], env=env, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == (f"ROOT={ROOT} UV={fake} ARGS=run --quiet --project {MCP} hwpx-school-mcp")
    assert p.stderr == ""  # uv가 있으면 아무 말 없이 바로 넘긴다


@pytest.mark.skipif(sys.platform == "win32", reason="sh 시작 파일")
def test_uv를_받지_못하면_표준_출력은_비우고_까닭을_남긴다(tmp_path):
    # 실제 Mac에 설치된 uv는 PATH 밖의 절대 경로로도 발견된다.
    # 시험 사본의 시스템 검색 위치만 빈 홈 아래로 돌린다.
    import shutil

    script = (MCP / "launch").read_text(encoding="utf-8")
    for path in ("/opt/homebrew/bin/uv", "/usr/local/bin/uv"):
        assert path in script
        script = script.replace(path, '"$HOME' + path + '"')
    launch = tmp_path / "launch"
    launch.write_text(script, encoding="utf-8")
    (tmp_path / "dirname").symlink_to(shutil.which("dirname"))
    env = {"HOME": str(tmp_path), "PATH": str(tmp_path)}
    p = subprocess.run(["/bin/sh", str(launch)], env=env, capture_output=True, text=True, timeout=60)
    assert p.returncode != 0
    assert p.stdout == ""
    assert "UV_MISSING" in p.stderr


def test_플러그인_zip에_시작_파일이_실행_권한으로_들어간다(tmp_path):
    out = tmp_path / "p.zip"
    r = subprocess.run([sys.executable, str(ROOT / "scripts/make_plugin_zip.py"), "--out", str(out)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        assert {"mcp/launch", "mcp/launch.cmd", ".claude-plugin/plugin.json"} <= names
        assert not any(n.startswith("install/") for n in names)
        mode = z.getinfo("mcp/launch").external_attr >> 16
        assert mode & stat.S_IXUSR


def test_윈도_시작_파일은_파이썬을_AppData_밖에_둔다():
    # Store판 Claude 앱은 AppData 쓰기를 앱 전용 가상 폴더로 돌려 uv의 파이썬 연결(junction)이 깨진다.
    for f in (MCP / "launch.cmd", ROOT / "install" / "hwpx-school-setup-Windows.cmd"):
        text = f.read_text(encoding="utf-8")
        line = next(x for x in text.splitlines() if "UV_PYTHON_INSTALL_DIR=" in x)
        assert "%USERPROFILE%\\.local\\share\\uv\\python" in line and "AppData" not in line, f
        assert text.index("UV_PYTHON_INSTALL_DIR=") < text.index("python install" if "setup" in f.name else '" run ')


def test_파이썬_연결이_깨진_것은_인터넷_탓으로_말하지_않는다():
    from hwpx_school_mcp.engines import looks_offline

    store = ("error: Missing expected target directory for Python minor version link at "
             "C:\\Users\\user\\AppData\\Roaming\\uv\\python\\cpython-3.13.18-windows-x86_64-none")
    assert not looks_offline(store)
    assert looks_offline("error: Failed to fetch: https://pypi.org/simple/lxml/ dns error: no such host")
