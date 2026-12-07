"""uv run python -m form_kit {register,slots,kit,fill,check} … — 결과는 JSON, 성공 0·실패 1."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import fill, load_kit, register, slots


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
    c = sub.add_parser("check", help="다 쓴 문서를 킷의 점검 규칙으로 본다(읽기만)")
    c.add_argument("document")
    c.add_argument("--kit", required=True)
    c.add_argument("--name", help="서식 이름(점검 규칙이 있는 서식이 하나면 생략)")
    c.add_argument("--standards", help="교육과정 성취기준 목록 파일(글 안의 [코드]만 읽는다)")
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
        out = _check(a)
    else:
        out = fill(json.loads(Path(a.data).read_text(encoding="utf-8")), a.kit, a.output)
    return out


def _check(a: argparse.Namespace) -> dict:
    from .check import check, read_standards

    forms = {n: v for n, v in load_kit(a.kit).get("서식", {}).items() if v.get("점검")}
    name = a.name or (next(iter(forms)) if len(forms) == 1 else None)
    if name not in forms:
        return {"ok": False, "까닭": "점검 규칙이 있는 서식을 모름", "서식": name, "있는서식": list(forms)}
    standards = read_standards(a.standards) if a.standards else None
    return {"서식": name, **check(a.document, forms[name]["점검"], standards)}


if __name__ == "__main__":
    raise SystemExit(main())
