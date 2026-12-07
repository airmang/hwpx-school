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

DROP_PREFIXES = (".github/", "install/", "docs/assets/", "dist/")
KEEP_UNDER_TESTS = ("exam/tests/fixtures/",)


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
    for must in (".claude-plugin/plugin.json", "mcp/pyproject.toml", "skills/hwpx-school/SKILL.md"):
        if must not in names:
            print(f"플러그인에 꼭 있어야 할 파일이 git에 없다: {must}", file=sys.stderr)
            return 1
    version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.write(ROOT / n, n)
    print(f"{a.out} — hwpx-school {version}, 파일 {len(names)}개, {a.out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
