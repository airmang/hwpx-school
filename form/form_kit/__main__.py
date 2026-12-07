"""uv run python -m form_kit {register,slots,kit,fill,check} … — 결과는 JSON, 성공 0·실패 1."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import fill, load_kit, register, slots
from .check import check


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="form_kit", description="고정 서식의 빈칸 채우기")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("register", help="서식(.hwp/.hwpx)을 킷에 넣고 빈칸 목록을 낸다")
    r.add_argument("form")
    r.add_argument("--kit", required=True)
    r.add_argument("--name")
    s = sub.add_parser("slots", help="서식의 빈칸·자리표시를 읽는다")
    s.add_argument("form")
    k = sub.add_parser("kit", help="킷의 서식과 칸 이름을 보인다")
    k.add_argument("--kit", required=True)
    f = sub.add_parser("fill", help="채울 값(JSON)으로 서식을 채운다")
    f.add_argument("data")
    f.add_argument("--kit", required=True)
    f.add_argument("-o", "--output", required=True)
    c = sub.add_parser("check", help="등록한 서식의 칸 이름 짝짓기를 점검한다(읽기만)")
    c.add_argument("--kit", required=True)
    c.add_argument("--standard", help="표준 칸 이름을 가진 견본 킷(예: kits/학교폭력)")
    c.add_argument("--sample-dir", help="시험 채움 파일(<서식>.시험채움.hwpx)을 남길 폴더")
    a = ap.parse_args(argv)

    try:
        out = _run(a)
    except FileNotFoundError as e:
        out = {"ok": False, "까닭": "파일 없음", "파일": str(e.filename)}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0 if out.get("ok") else 1


def _run(a: argparse.Namespace) -> dict:
    if a.cmd == "register":
        out = register(a.form, a.kit, a.name)
    elif a.cmd == "slots":
        out = {"ok": True, **slots(a.form)}
    elif a.cmd == "kit":
        kit = load_kit(a.kit)
        out = {"ok": True, "이름": kit.get("이름"), "서식": {
            n: {"칸": list(v.get("칸", {})), "명단": {m: r["머리"] for m, r in v.get("명단", {}).items()}}
            for n, v in kit.get("서식", {}).items()}}
    elif a.cmd == "check":
        out = check(a.kit, a.standard, a.sample_dir)
    else:
        out = fill(json.loads(Path(a.data).read_text(encoding="utf-8")), a.kit, a.output)
    return out


if __name__ == "__main__":
    raise SystemExit(main())
