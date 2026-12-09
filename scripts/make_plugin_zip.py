"""선생님께 보낼 플러그인 파일 하나를 만든다 — Claude 앱 Customize → Plugins → 업로드에 그대로 올리는 zip.

    python3 scripts/make_plugin_zip.py            # dist/hwpx-school-plugin.zip
    python3 scripts/make_plugin_zip.py --out x.zip

git에 올라간 파일만 담는다(학교 양식·실문항은 애초에 저장소에 없다). 엔진 테스트는 빼되, 연습용 합성 원고
(exam/tests/fixtures)는 남긴다. 준비 프로그램 설치 파일(install/)은 따로 건넨다 — zip에는 넣지 않는다.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# openwebui/ 는 학교 서버(Open WebUI)용 연결이라 선생님 플러그인에 넣지 않는다.
DROP_PREFIXES = (".github/", "install/", "docs/assets/", "dist/", "openwebui/")
KEEP_UNDER_TESTS = ("exam/tests/fixtures/",)
# MCP 서버 시작 파일 — 플러그인이 확장자 없이 부른다(Windows는 옆의 launch.cmd를 고른다).
EXECUTABLE = {"mcp/launch"}


def wanted(path: str) -> bool:
    if path.startswith(DROP_PREFIXES):
        return False
    if "/tests/" in path or path.startswith("tests/"):
        return path.startswith(KEEP_UNDER_TESTS)
    return True


def files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    return sorted(p for p in out.decode("utf-8").split("\0") if p and wanted(p) and (ROOT / p).is_file())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "hwpx-school-plugin.zip")
    a = ap.parse_args(argv)
    names = files()
    for must in (".claude-plugin/plugin.json", "mcp/pyproject.toml", "mcp/launch", "mcp/launch.cmd",
                 "skills/hwpx-school/SKILL.md"):
        if must not in names:
            print(f"플러그인에 꼭 있어야 할 파일이 git에 없다: {must}", file=sys.stderr)
            return 1
    version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            info = zipfile.ZipInfo.from_file(ROOT / n, n)
            # 시작 파일은 어디서 만들든(Windows에서 받은 저장소라도) 실행 권한을 붙여 담는다 — Mac에서 바로 돈다.
            mode = 0o755 if n in EXECUTABLE else 0o644
            info.external_attr = (0o100000 | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, (ROOT / n).read_bytes())
    print(f"{a.out} — hwpx-school {version}, 파일 {len(names)}개, {a.out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
