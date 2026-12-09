"""uv run python -m form_kit {register,slots,kit,fill,rows,renew,survey,review,compare,check,merge,evalplan,gian,gian-check,gian-read,pseudonymize,restore} … — 결과는 JSON, 성공 0·실패 1."""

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
from .derive import inputs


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
    v = sub.add_parser("survey", help="작년 문서를 읽어 나오는 해·요일 불일치와 바꿀 목록 초안(같은 주·같은 요일 날짜, 공휴일)을 본다")
    v.add_argument("source")
    v.add_argument("--year", type=int, help="새 문서의 학년도(없으면 문서 학년도 + 1)")
    v.add_argument("--off", action="append", default=[], help="학교 쉬는 날 '2027-05-04:재량휴업일'(여러 번)")
    w = sub.add_parser("review", help="받은 문서를 결재 전에 읽기만 하고 요일·공문 꼴·맞춤법과 표기·합계·개인정보를 확인한다")
    w.add_argument("source")
    w.add_argument("--rules", help="검토 규칙 JSON(기본: kits/결재검토/검토규칙.json)")
    cp = sub.add_parser("compare", help="두 문서(계획서↔결과보고서, 공문↔붙임)의 날짜·인원·금액·이름이 어긋난 곳을 찾는다(읽기만)")
    cp.add_argument("first")
    cp.add_argument("second")
    cp.add_argument("--rules", help="대조규칙.json(기본: kits/문서대조)")
    cp.add_argument("--show-names", action="store_true", help="이름을 가리지 않고 보인다(선생님 컴퓨터 안에서만)")
    w.add_argument("--notation", help="표기 규칙 JSON(기본: kits/결재검토/표기규칙.json)")
    c = sub.add_parser("check", help="등록한 서식의 칸 이름 짝짓기를 점검한다(읽기만)")
    c.add_argument("--kit", required=True)
    c.add_argument("--standard", help="표준 칸 이름을 가진 견본 킷(예: kits/학교폭력)")
    c.add_argument("--sample-dir", help="시험 채움 파일(<서식>.시험채움.hwpx)을 남길 폴더")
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
    j = sub.add_parser("gian", help="에듀파인 기안 공문: 기안기에 붙여 넣을 제목·본문 글(공백 들여쓰기, 보관용 .txt)")
    j.add_argument("data", help='JSON: {"제목", "본문": ["글", {"글", "아래": [...]}], "붙임": [...], "요일": "맞춤"?}')
    j.add_argument("-o", "--output", required=True, help="만들 폴더")
    j.add_argument("--before", help="작년 공문 JSON(gian-read 결과) — 바뀐 곳을 낸다")
    jc = sub.add_parser("gian-check", help="다 쓴 기안 본문 글 검사(기호·들여쓰기·붙임·끝·날짜·요일·금액·표기)")
    jc.add_argument("text", help="본문 .txt 파일, '-'이면 표준 입력")
    jc.add_argument("--notation", help="표기 규칙 JSON(기본: kits/결재검토/표기규칙.json)")
    jr = sub.add_parser("gian-read", help="작년 공문(복사한 글 .txt, PC저장 .hwp/.hwpx/.odt/.html)을 구조로 읽는다")
    jr.add_argument("source", help="파일, '-'이면 표준 입력(붙여 넣은 글)")
    e = sub.add_parser("evalplan", help="교과 평가 계획서: 학교 빈 양식 + 계획 글(.md) → 채움본")
    e.add_argument("blank", help="학교(교육청) 빈 평가 계획서 양식 .hwpx")
    e.add_argument("plan", help="계획 글 .md(skills/assessment-plan/계획글_꼴.md)")
    e.add_argument("-o", "--output", required=True)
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
        rules = kit.get("따라채움", [])
        out = {"ok": True, "이름": kit.get("이름"),
               # 따라 채우기 — 비워 둔 자리(학교장·사안번호)를 이 값(학교명·학교급)에 맞춰 만든다
               **({"따라채움": rules, "따라채움이름": inputs(rules)} if rules else {}), "서식": {
            n: {"칸": list(v.get("칸", {})), "명단": {m: r["머리"] for m, r in v.get("명단", {}).items()},
                # 글 속 자리({{자리}}·체크 칸) — 값을 주지 않으면 견본 글(기본값)이 그대로 남는다
                **({"자리": v["기본값"]} if v.get("기본값") else {}),
                **({"양식필요": True, "자리표시": v.get("자리표시", [])} if not v.get("파일") else {}),
                **({"일괄": True, "자리표시": slots(Path(a.kit) / v["파일"])["자리표시"]}
                   if "일괄" in v and v.get("파일") else {})}
            for n, v in kit.get("서식", {}).items()}}
    elif a.cmd == "rows":
        out = rows(a.document, a.kit, a.name)
    elif a.cmd == "renew":
        out = renew(a.source, json.loads(Path(a.rules).read_text(encoding="utf-8")), a.output)
    elif a.cmd == "survey":
        off = dict(x.split(":", 1) if ":" in x else (x, "학교 쉬는 날") for x in a.off)
        out = survey(a.source, a.year, off)
    elif a.cmd == "review":
        out = review(a.source, load_rules(a.rules), load_notation(a.notation))
    elif a.cmd == "compare":
        from . import compare as cmp

        out = cmp.compare(a.first, a.second, cmp.load_rules(a.rules), show_names=a.show_names)
    elif a.cmd == "check":
        out = check(a.kit, a.standard, a.sample_dir)
    elif a.cmd == "gian":
        from .gian import build as gian

        out = gian(a.data, a.output, before=a.before, notation_rules=load_notation())
    elif a.cmd == "gian-check":
        from .gian import check as gian_check

        text = sys.stdin.buffer.read().decode("utf-8") if a.text == "-" else Path(a.text).read_text(encoding="utf-8")
        out = gian_check(text, load_notation(a.notation))
    elif a.cmd == "gian-read":
        from .gian import read as gian_read

        out = gian_read(text=sys.stdin.buffer.read().decode("utf-8")) if a.source == "-" else gian_read(a.source)
    elif a.cmd == "evalplan":
        from .evalplan import build

        out = build(a.blank, a.plan, a.output)
    elif a.cmd == "merge":
        out = merge(a.names, a.kit, a.output, form=a.form, preview=a.preview, print_all=not a.no_print_all,
                    common=json.loads(a.common) if a.common else None,
                    columns=json.loads(a.columns) if a.columns else None,
                    first_numbers=json.loads(a.first_numbers) if a.first_numbers else None)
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


if __name__ == "__main__":
    raise SystemExit(main())
