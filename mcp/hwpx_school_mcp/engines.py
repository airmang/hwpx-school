"""엔진 폴더(exam·worksheet·assessment·report·form)를 각자의 uv 프로젝트로 돌린다.

엔진은 폴더마다 독립된 uv 프로젝트라서 한 파이썬 안에서 함께 import하지 않고, `uv run --project <엔진>`으로
따로 돌린다. 처음 한 번은 uv가 Python 3.13과 의존성을 받느라 몇 분 걸린다(`prepare`가 미리 해 둔다).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ENGINES = ("exam", "worksheet", "assessment", "report", "form")

# 한컴 렌더 루프는 길다(문항 수·쪽수에 따라 수 분). 잠금 대기(30분)까지 넉넉히 둔다.
LONG = 60 * 45
SHORT = 60 * 10


def repo_root() -> Path:
    """저장소(=플러그인) 뿌리 — HWPX_SCHOOL_ROOT, 없으면 이 파일에서 두 단계 위."""
    env = os.environ.get("HWPX_SCHOOL_ROOT")
    return Path(env).expanduser().resolve() if env else Path(__file__).resolve().parents[2]


def home_dir() -> Path:
    """선생님 자료 자리 — 학교 양식(킷)과 만든 문서. HWPX_SCHOOL_HOME, 없으면 ~/hwpx-school."""
    env = os.environ.get("HWPX_SCHOOL_HOME")
    return Path(env).expanduser().resolve() if env else Path.home() / "hwpx-school"


def forms_dir() -> Path:
    return home_dir() / "학교양식"


def output_dir() -> Path:
    return home_dir() / "만든문서"


def uv_path() -> str | None:
    """준비 프로그램(uv) 자리 — 시작 파일(mcp/launch)이 찾거나 받아 둔 것(HWPX_SCHOOL_UV), PATH, 흔한 설치 자리 순.
    앱에서 켠 서버는 터미널 PATH를 물려받지 않으므로 설치 자리를 직접 본다."""
    env = os.environ.get("HWPX_SCHOOL_UV")
    if env and Path(env).is_file():
        return env
    found = shutil.which("uv")
    if found:
        return found
    exe = "uv.exe" if sys.platform == "win32" else "uv"
    for d in (Path.home() / ".local" / "bin", Path.home() / ".cargo" / "bin"):
        if (d / exe).is_file():
            return str(d / exe)
    return None


@dataclass
class Run:
    code: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def text(self) -> str:
        return (self.stdout + "\n" + self.stderr).strip()


def run(engine: str, args: list[str], *, timeout: int = SHORT, module: bool = True) -> Run:
    """엔진 폴더에서 `uv run python -W ignore -m <args>`(module=False면 `uv run <args>`)."""
    if engine not in ENGINES:
        raise ValueError(f"모르는 엔진: {engine}")
    uv = uv_path()
    if uv is None:
        return Run(127, "", "UV_MISSING")
    root = repo_root() / engine
    cmd = [uv, "run", "--quiet", "--project", str(root)]
    if engine in ("worksheet", "assessment"):
        cmd += ["--python", "3.13"]
    cmd += (["python", "-W", "ignore", "-m", *args] if module else args)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    env.pop("VIRTUAL_ENV", None)  # 이 서버의 가상환경이 엔진 쪽으로 새지 않게
    try:
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return Run(124, out, "TIMEOUT", timed_out=True)
    return Run(p.returncode, p.stdout, p.stderr)


def sync(engine: str) -> Run:
    """엔진 의존성을 미리 받아 둔다(처음 한 번만 오래 걸린다)."""
    uv = uv_path()
    if uv is None:
        return Run(127, "", "UV_MISSING")
    cmd = [uv, "sync", "--quiet", "--project", str(repo_root() / engine)]
    if engine in ("worksheet", "assessment"):
        cmd += ["--python", "3.13"]
    env = {**os.environ}
    env.pop("VIRTUAL_ENV", None)
    try:
        p = subprocess.run(cmd, cwd=repo_root() / engine, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=SHORT, env=env, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return Run(124, "", "TIMEOUT", timed_out=True)
    return Run(p.returncode, p.stdout, p.stderr)


_OFFLINE = ("dns error", "failed to fetch", "failed to download", "connection refused", "connection reset",
            "timed out", "timeout", "network", "certificate", "tls", "proxy", "could not connect", "os error 10060",
            "os error 11001", "no such host")


def looks_offline(log: str) -> bool:
    """받기 실패가 인터넷(접속·인증서·프록시) 때문인지 — 아니면 설치 자리 문제 등 다른 까닭이다."""
    low = log.lower()
    return any(k in low for k in _OFFLINE)


HANCOM_PROBE = (
    "from exam_kit.render import _oracle\n"
    "try:\n"
    "    _oracle()\n"
    "    print('HANCOM_OK')\n"
    "except Exception as e:\n"
    "    print('HANCOM_NO', type(e).__name__, e)\n"
)


def hancom_available() -> tuple[bool, str]:
    """이 PC에서 엔진이 한/글(한컴오피스)에 닿는지 — exam 엔진의 렌더 오라클로 본다."""
    r = run("exam", ["python", "-c", HANCOM_PROBE], module=False, timeout=SHORT)
    return ("HANCOM_OK" in r.stdout, r.text)


def platform_name() -> str:
    return {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, sys.platform)
