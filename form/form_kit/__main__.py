"""uv run python -m form_kit {register,slots,kit,fill,merge} … — 결과는 JSON, 성공 0·실패 1."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import fill, load_kit, register, slots
from .merge import merge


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
    m = sub.add_parser("merge", help="명단(.xlsx·.csv·.json) 한 줄마다 서식 한 장 — 상장·임명장")
    m.add_argument("names")
    m.add_argument("--kit", required=True)
    m.add_argument("--form", help="킷 안의 서식 이름(일괄 서식이 하나면 생략)")
    m.add_argument("-o", "--output", required=True, help="만들 폴더")
    m.add_argument("--common", help='모두 같은 값 JSON: {"수여일": "…", "학교장": "…"}')
    m.add_argument("--columns", help='열 짝 JSON: {"수상자": "학생 이름"}')
    m.add_argument("--first-numbers", help='차례 번호의 첫 번호 JSON: {"상장번호": "2026-15"}')
    m.add_argument("--preview", action="store_true", help="만들지 않고 짝짓기·빈 자리만 보인다")
    m.add_argument("--no-print-all", action="store_true", help="모아찍기 파일을 만들지 않는다")
    a = ap.parse_args(argv)

    try:
        out = _run(a)
    except FileNotFoundError as e:
        out = {"ok": False, "까닭": "파일 없음", "파일": str(e.filename)}
    except json.JSONDecodeError as e:
        out = {"ok": False, "까닭": "값 JSON을 읽지 못함", "기술": str(e)}
    except ValueError as e:  # 명단 파일 꼴(.txt 등)·인코딩
        out = {"ok": False, "까닭": "명단을 읽지 못함", "기술": str(e)}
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
            n: {"칸": list(v.get("칸", {})), "명단": {m: r["머리"] for m, r in v.get("명단", {}).items()},
                **({"일괄": True, "자리표시": slots(Path(a.kit) / v["파일"])["자리표시"]} if "일괄" in v else {})}
            for n, v in kit.get("서식", {}).items()}}
    elif a.cmd == "merge":
        out = merge(a.names, a.kit, a.output, form=a.form, preview=a.preview, print_all=not a.no_print_all,
                    common=json.loads(a.common) if a.common else None,
                    columns=json.loads(a.columns) if a.columns else None,
                    first_numbers=json.loads(a.first_numbers) if a.first_numbers else None)
    else:
        out = fill(json.loads(Path(a.data).read_text(encoding="utf-8")), a.kit, a.output)
    return out


if __name__ == "__main__":
    raise SystemExit(main())
