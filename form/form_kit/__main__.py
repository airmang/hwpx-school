"""uv run python -m form_kit {register,slots,kit,fill,rows,renew,survey,review,compare,gist,check,audit,merge,neis,standards,pseudonymize,restore} … — 결과는 JSON, 성공 0·실패 1."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import fill, load_kit, mark, register, rows, slots
from .renew import renew, survey
from .review import load_notation, load_rules, review
from .check import check
from .merge import merge


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="form_kit", description="고정 서식의 빈칸 채우기")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("register", help="서식(.hwp/.hwpx)을 킷에 넣고 빈칸 목록을 낸다")
    r.add_argument("form")
    r.add_argument("--kit", required=True)
    r.add_argument("--name")
    mk = sub.add_parser("mark", help="등록한 서식의 보기 글을 {{자리표시}}로 바꾼다(상장 '제   호' 등)")
    mk.add_argument("--kit", required=True)
    mk.add_argument("--name", required=True)
    mk.add_argument("pairs", help='JSON: {"서식에 적힌 글": "자리 이름"}')
    s = sub.add_parser("slots", help="서식의 빈칸·자리표시를 읽는다")
    s.add_argument("form")
    k = sub.add_parser("kit", help="킷의 서식과 칸 이름을 보인다")
    k.add_argument("--kit", required=True)
    f = sub.add_parser("fill", help="채울 값(JSON)으로 서식을 채운다")
    f.add_argument("data")
    f.add_argument("--kit", required=True)
    f.add_argument("-o", "--output", required=True)
    o = sub.add_parser("rows", help="다 쓴 문서에서 서식의 명단 표를 읽는다(읽기만) — 예: 지난 조치대장")
    o.add_argument("document")
    o.add_argument("--kit", required=True)
    o.add_argument("--name", help="서식 이름(명단이 있는 서식이 하나면 생략)")
    n = sub.add_parser("renew", help="작년 문서의 해·날짜를 바꾸고 남은 옛 값·요일을 확인한다")
    n.add_argument("source")
    n.add_argument("rules")
    n.add_argument("-o", "--output", required=True)
    v = sub.add_parser("survey", help="작년 문서를 읽어 나오는 해·요일 불일치를 본다")
    v.add_argument("source")
    w = sub.add_parser("review", help="받은 문서를 결재 전에 읽기만 하고 요일·공문 꼴·맞춤법과 표기·합계·개인정보를 확인한다")
    w.add_argument("source")
    w.add_argument("--rules", help="검토 규칙 JSON(기본: kits/결재검토/검토규칙.json)")
    cp = sub.add_parser("compare", help="두 문서(계획서↔결과보고서, 공문↔붙임)의 날짜·인원·금액·이름이 어긋난 곳을 찾는다(읽기만)")
    cp.add_argument("first")
    cp.add_argument("second")
    cp.add_argument("--rules", help="대조규칙.json(기본: kits/문서대조)")
    cp.add_argument("--show-names", action="store_true", help="이름을 가리지 않고 보인다(선생님 컴퓨터 안에서만)")
    gs = sub.add_parser("gist", help="공문을 읽어 요약할 재료(제목·수신·기한·붙임·본문)를 낸다(읽기만)")
    gs.add_argument("source")
    gs.add_argument("--rules", help="대조규칙.json(기본: kits/문서대조)")
    gs.add_argument("--today", help="남은 날을 셀 오늘(YYYY-MM-DD, 기본: 오늘)")
    w.add_argument("--notation", help="표기 규칙 JSON(기본: kits/결재검토/표기규칙.json)")
    c = sub.add_parser("check", help="등록한 서식의 칸 이름 짝짓기를 점검한다(읽기만)")
    c.add_argument("--kit", required=True)
    c.add_argument("--standard", help="표준 칸 이름을 가진 견본 킷(예: kits/학교폭력)")
    c.add_argument("--sample-dir", help="시험 채움 파일(<서식>.시험채움.hwpx)을 남길 폴더")
    d = sub.add_parser("audit", help="다 쓴 문서를 킷의 점검 규칙으로 본다(읽기만)")
    d.add_argument("document")
    d.add_argument("--kit", required=True)
    d.add_argument("--name", help="서식 이름(점검 규칙이 있는 서식이 하나면 생략)")
    d.add_argument("--standards", help="성취기준 목록 파일(글 안의 [코드]만 읽는다) 또는 범위 글('9과01, 9과02')")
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
    n = sub.add_parser("neis", help="학생부 문구의 글자 수·나이스 바이트·한도·확인할 곳(고치지 않는다)")
    n.add_argument("data")
    n.add_argument("--kit", required=True)
    n.add_argument("--out", help="나이스_붙여넣기.txt를 둘 폴더")
    g = sub.add_parser("pseudonymize", help="이름·주민번호·전화·주소를 가명(학생A)으로 바꾼 새 파일과 대응표를 만든다(원본 그대로)")
    g.add_argument("source")
    g.add_argument("-o", "--output", help="가명 파일(기본: <원본>_가명.hwpx)")
    g.add_argument("--map", help="대응표 파일(기본: <가명 파일>_대응표.json) — 선생님 컴퓨터에만 둔다")
    g.add_argument("--names-file", help="더 찾을 이름 명단(.txt·.csv·.xlsx)")
    g.add_argument("--style", default="학생A", choices=["학생A", "성○○"], help="이름 가명 꼴")
    g.add_argument("--keep", action="append", default=[], help="바꾸지 않을 가명(짐작이 틀렸을 때, 예: 학생C)")
    g.add_argument("--rules", help="가명 규칙 JSON(기본: kits/가명화/가명규칙.json)")
    b = sub.add_parser("restore", help="가명 문서·글을 대응표로 실명으로 되돌린 새 파일을 만든다")
    b.add_argument("source")
    b.add_argument("--map", required=True)
    b.add_argument("-o", "--output")
    t = sub.add_parser("standards", help="2022 개정 교육과정 성취기준 원문 찾기 — 코드·앞머리(9과01)·낱말·문서 파일")
    t.add_argument("query", nargs="*", help="[9과01-01] · 9과01 · 광합성 · 시험지.hwpx")
    t.add_argument("--subject", help="과목 또는 교과군(예: 국어·공통수학1)")
    t.add_argument("--grade", help="학년군(초1-2·초3-4·초5-6·중1-3·고공통·고선택)")
    t.add_argument("--level", help="학교급(초·중·고)")
    t.add_argument("--explain", action="store_true", help="성취기준 해설도 붙인다")
    t.add_argument("--limit", type=int, default=30)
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
    elif a.cmd == "mark":
        out = mark(a.kit, a.name, json.loads(a.pairs))
    elif a.cmd == "slots":
        out = {"ok": True, **slots(a.form)}
    elif a.cmd == "kit":
        kit = load_kit(a.kit)
        out = {"ok": True, "이름": kit.get("이름"), "서식": {
            n: {"칸": list(v.get("칸", {})), "명단": {m: r["머리"] for m, r in v.get("명단", {}).items()},
                **({"양식필요": True, "자리표시": v.get("자리표시", [])} if not v.get("파일") else {}),
                **({"일괄": True, "자리표시": slots(Path(a.kit) / v["파일"])["자리표시"]}
                   if "일괄" in v and v.get("파일") else {})}
            for n, v in kit.get("서식", {}).items()}}
    elif a.cmd == "rows":
        out = rows(a.document, a.kit, a.name)
    elif a.cmd == "renew":
        out = renew(a.source, json.loads(Path(a.rules).read_text(encoding="utf-8")), a.output)
    elif a.cmd == "survey":
        out = survey(a.source)
    elif a.cmd == "review":
        out = review(a.source, load_rules(a.rules), load_notation(a.notation))
    elif a.cmd in ("compare", "gist"):
        import datetime as dt

        from . import compare as cmp

        rules = cmp.load_rules(a.rules)
        if a.cmd == "compare":
            out = cmp.compare(a.first, a.second, rules, show_names=a.show_names)
        else:
            out = cmp.gist(a.source, rules, dt.date.fromisoformat(a.today) if a.today else None)
    elif a.cmd == "check":
        out = check(a.kit, a.standard, a.sample_dir)
    elif a.cmd == "audit":
        out = _audit(a)
    elif a.cmd == "merge":
        out = merge(a.names, a.kit, a.output, form=a.form, preview=a.preview, print_all=not a.no_print_all,
                    common=json.loads(a.common) if a.common else None,
                    columns=json.loads(a.columns) if a.columns else None,
                    first_numbers=json.loads(a.first_numbers) if a.first_numbers else None)
    elif a.cmd == "standards":
        from .standards import find

        if not (a.query or a.subject or a.grade or a.level):
            return {"ok": False, "까닭": "찾을 것이 없음"}
        out = find(a.query, subject=a.subject, grade=a.grade, level=a.level, explain=a.explain, limit=a.limit)
    elif a.cmd == "neis":
        from .neis import run

        out = run(a.data, a.kit, a.out)
    elif a.cmd == "pseudonymize":
        from .pseudonym import load_rules as pseudonym_rules, pseudonymize

        out = pseudonymize(a.source, a.output, names_file=a.names_file, style=a.style, keep=a.keep,
                           rules=pseudonym_rules(a.rules), map_file=a.map)
    elif a.cmd == "restore":
        from .pseudonym import restore

        out = restore(a.source, a.map, a.output)
    else:
        out = fill(json.loads(Path(a.data).read_text(encoding="utf-8")), a.kit, a.output)
    return out


def _audit(a: argparse.Namespace) -> dict:
    from .audit import check, read_standards

    forms = {n: v for n, v in load_kit(a.kit).get("서식", {}).items() if v.get("점검")}
    name = a.name or (next(iter(forms)) if len(forms) == 1 else None)
    if name not in forms:
        return {"ok": False, "까닭": "점검 규칙이 있는 서식을 모름", "서식": name, "있는서식": list(forms)}
    try:
        standards = read_standards(a.standards) if a.standards else None
    except ValueError as e:
        return {"ok": False, "까닭": "성취기준 범위를 모름", "기술": str(e)}
    return {"서식": name, **check(a.document, forms[name]["점검"], standards)}


if __name__ == "__main__":
    raise SystemExit(main())
