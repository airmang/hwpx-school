"""성취기준 데이터(k-curriculum-2022)를 받아 `form/data/성취기준/`에 담는다 — 관리자용, 원문이 바뀔 때만.

    uv run python scripts/성취기준_받기.py                 # 기본 태그(TAG)로 받기
    uv run python scripts/성취기준_받기.py --tag v3.1.0    # 새 릴리스로 올리기
    uv run python scripts/성취기준_받기.py --from standards.json   # 이미 받은 파일로

원천: https://github.com/greatsong/k-curriculum-2022 (데이터 CC BY 4.0, 코드 MIT).
성취기준 원문의 저작권 원천은 교육부(2022 개정 교육과정 고시 제2022-33호)다. 출처 표기는 `출처.md`.

선생님 PC에서는 내려받지 않는다 — 저장소(=플러그인)에 담아 둔 파일을 쓴다. 학교 인터넷이 GitHub를 막아도
첫 실행부터 되게 하려는 것이다. 받은 원본에서 검색 보조 `keywords`와 영역 단위 `application_notes`만 빼고,
나머지 필드는 원본 그대로 `key` 차례로 담는다. 같은 입력이면 같은 바이트(gzip mtime 0) — 테스트가 본다.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

TAG = "v3.0.0"
REPO = "greatsong/k-curriculum-2022"
FIELDS = ("key", "code", "subject_group", "subject", "school_level", "grade_group", "curriculum_category",
          "area", "content", "explanation", "source_book", "source_doc")
OUT = Path(__file__).resolve().parents[1] / "data" / "성취기준"
DATA = "성취기준.json.gz"
INFO = "출처.json"


def canonical(rows: list[dict]) -> bytes:
    """담을 바이트 — 필드를 FIELDS 차례로, key 차례로, gzip mtime 0."""
    slim = sorted(({k: r.get(k, "") or "" for k in FIELDS} for r in rows), key=lambda r: r["key"])
    raw = json.dumps(slim, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return gzip.compress(raw, compresslevel=9, mtime=0)


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:  # noqa: S310 — 고정된 GitHub 주소
        return r.read()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tag", default=TAG)
    ap.add_argument("--from", dest="src", help="이미 받은 standards.json")
    ap.add_argument("--manifest", help="이미 받은 manifest.json")
    a = ap.parse_args(argv)
    base = f"https://raw.githubusercontent.com/{REPO}/{a.tag}/data/"
    body = Path(a.src).read_bytes() if a.src else _get(base + "standards.json")
    manifest = json.loads(Path(a.manifest).read_bytes() if a.manifest else _get(base + "manifest.json"))
    rows = json.loads(body)
    want = manifest["counts"]["standards"]
    if len(rows) != want or len({r["key"] for r in rows}) != want:
        print(f"건수가 manifest({want})와 다름: {len(rows)}", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / DATA).write_bytes(canonical(rows))
    info = {"원천": f"https://github.com/{REPO}", "태그": a.tag, "원본_sha256": hashlib.sha256(body).hexdigest(),
            "건수": want, "과목수": manifest["counts"]["subjects"], "스키마": manifest.get("schema_version"),
            "뺀_필드": ["keywords", "application_notes"], "남긴_필드": list(FIELDS)}
    (OUT / INFO).write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{want}건 → {OUT / DATA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
