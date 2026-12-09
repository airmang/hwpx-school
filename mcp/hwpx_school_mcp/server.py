"""hwpx-school MCP 서버.

선생님이 쓰는 AI 대화창(Claude 앱·Claude Code·Codex·Antigravity)에 붙어, 엔진 명령을 쉬운 이름의 도구로 내놓는다.
도구는 모두 `상태`·`안내`·`다음_할_일`을 선생님 말로 돌려준다. 판단(문항 내용·양식 등록 결정)은 스킬이 하고,
이 서버는 손(명령 실행·결과 옮기기)만 한다 — AGENTS.md 헌법 2.
"""

from __future__ import annotations

import inspect
import json
import re
import typing
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from . import engines
from .friendly import Answer, build_answer, lint_answer, report_answer, simple_answer, stopped

INSTRUCTIONS = """\
hwpx-school은 학교 선생님이 시험지(원안지)·학습지·수행평가 문제지·보고서와 학교폭력 사안 서류 같은 정해진 서식을 학교 한/글 양식 그대로 만들도록 돕는다.
사용자는 대부분 컴퓨터에 익숙하지 않은 선생님이다. 선생님께 말할 때:
- 도구 결과의 `안내`와 `다음_할_일`을 그대로, 또는 더 쉽게 전한다. `기술_기록`·명령어·파일 경로 문자열·오류 코드(E005, M8)·영어 낱말은 선생님께 보이지 않는다.
- 쓰지 않는 말 → 쓰는 말: 킷 → 학교 양식 설정 · 원고/md → 문제 원고 · 조판 → 시험지 짜기 · 렌더 → 한/글로 쪽 모양 확인 · 기계 잔존 0 → 자동 점검에서 걸린 곳 없음(최종 확인은 선생님이 직접) · 답표시본 → 정답 표시본.
- 한 번에 묻는 것은 세 가지 이하, '예/아니오'로 답할 수 있게. 쪽 그림(`쪽_그림`)이 있으면 글보다 그림을 먼저 보여 준다.
- 만든 파일은 경로를 읽어 주지 말고 '만든문서 폴더의 ○○ 파일'처럼 말하고, 가능하면 폴더를 직접 열어 드린다.
- 실패해도 선생님 탓으로 말하지 않는다. 다음에 하실 일 한 가지만 말한다(대개 '다시 해줘').
처음 쓰는 선생님이면 먼저 check_setup을 부른다. 시험지는 exam_* 도구, 학습지는 worksheet_build, 수행평가는 assessment_build, 보고서는 report_build.
보고서의 활동 사진·로고·조직도도 report_build로 넣는다(사진은 선생님 컴퓨터의 파일 경로, 학생 얼굴이 나온 사진은 공개 동의를 먼저 여쭌다).
학교폭력 사안 보고서·동의서, 가정통신문, 회의록처럼 정해진 서식의 빈칸을 채우는 문서는 form_* 도구(form_kit_info → form_fill), 교육청 서식 등록은 form_register.
작년 문서를 올해로 고치는 일은 renew_survey(바꿀 목록 초안 — 표로 한 번 확인받는다) → renew_document(원본은 그대로 두고 제출본과 형광펜 확인본). 계획서면 기안 공문(gian_body)도 함께 드린다.
받은 문서를 결재 전에 살펴보는 일은 review_document(읽기만, 고치지 않음).
계획서↔결과보고서·공문↔붙임의 날짜·인원·금액·이름 맞춰 보기는 compare_documents(읽기만).
받은 문서를 결재 전에 살펴보는 일(맞춤법·띄어쓰기·공문 표기 포함)은 review_document(읽기만, 고치지 않음).
교과 평가 계획서는 학교 빈 양식과 계획 글(.md)로 evalplan_build.
에듀파인 기안 공문은 gian_body로 만든다(직접 번호를 매기지 않는다). 결과는 파일이 아니라 기안기에 붙여 넣을 글 — 제목과 본문을 코드 블록 두 개로 그대로 보여 준다. 계획서·결과보고서를 만들면 기안 공문도 함께 만든다. 작년 공문을 주면 gian_read_last_year로 읽고, 선생님이 직접 쓴 본문은 gian_check로 검사한다.
회의록의 할 일(무엇을·누가·언제까지)은 회의록 '후속조치' 칸에 적고, 다음 회의 때 form_read_rows로 지난 회의록을 읽어 '지난 조치 확인'으로 잇는다(학교 조치대장 양식이 있으면 등록해 '조치대장'으로).
상장·임명장처럼 명단 한 줄마다 한 장씩 만드는 문서는 form_merge(먼저 preview=true로 확인 한 번).
반 명렬표는 form_fill(kit '명렬표'), 책상 이름표는 form_merge(kit '명렬표', form '이름표').
학생 이름 등 개인정보가 든 값은 선생님 컴퓨터 밖으로 보내지 않는다.
학생 정보가 든 문서를 맡으면 내용을 읽기 전에 pseudonymize_document로 가명 파일을 만들어 그것으로 일하고, 끝에 restore_real_names로 실명을 되돌린다(대응표는 열지 않는다).
문제 내용과 시험 파일은 선생님 컴퓨터 밖으로 보내지 않는다.
"""

mcp = FastMCP("hwpx-school", instructions=INSTRUCTIONS)


# ── 자리 찾기 ────────────────────────────────────────────────────────────────

def _kit_kind(folder: Path) -> str | None:
    if (folder / "profile.json").exists():
        return "보고서"
    kj = folder / "kit.json"
    if not kj.exists():
        return None
    try:
        d = json.loads(kj.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if "boxes" in d and "form" in d:
        return "시험지"
    if "blocks" in d:
        return "학습지"
    if "skeleton" in d:
        return "수행평가"
    if "서식" in d:
        return "서식"
    return None


def _my_kits() -> list[tuple[str, str, Path]]:
    root = engines.forms_dir()
    if not root.is_dir():
        return []
    out = []
    for f in sorted(p for p in root.iterdir() if p.is_dir()):
        kind = _kit_kind(f)
        if kind:
            out.append((f.name, kind, f))
    return out


SAMPLE_KITS = {
    "시험지": ("exam", "kits/synthetic"),
    "학습지": ("worksheet", "kits/standard"),
    "수행평가": ("assessment", "kits/standard"),
    "보고서": ("report", "kits/standard"),
}


class Need(Exception):
    """선생님께 물어야 해서 멈춘다 — Answer를 싣는다."""

    def __init__(self, answer: Answer):
        self.answer = answer


def _resolve_kit(kit: str | None, kind: str) -> Path:
    if kit:
        p = Path(kit).expanduser()
        if p.is_dir():
            return p.resolve()
        for cand in (engines.forms_dir() / kit, engines.repo_root() / SAMPLE_KITS[kind][0] / "kits" / kit):
            if cand.is_dir():
                return cand.resolve()
        raise Need(Answer("멈춤", f"'{kit}' 학교 양식 설정을 찾지 못했습니다.",
                          ["list_school_forms로 등록된 양식을 확인하거나, 양식 등록부터 합니다."]))
    mine = [p for _, k, p in _my_kits() if k == kind]
    if len(mine) == 1:
        return mine[0]
    if not mine:
        engine, rel = SAMPLE_KITS[kind]
        if kind == "시험지":
            raise Need(Answer("양식 등록 필요", "아직 우리 학교 시험지 양식이 등록되지 않았습니다.",
                              ["학교의 빈 원안지 양식 파일(.hwp 또는 .hwpx)을 대화창에 끌어다 놓고 '우리 학교 양식 등록해줘'라고 말씀해 주세요.",
                               "먼저 연습용 견본 양식으로 해 보시려면 '연습용으로 해줘'라고 말씀해 주세요."]))
        return (engines.repo_root() / engine / rel).resolve()
    names = ", ".join(p.name for p in mine)
    raise Need(Answer("선택 필요", f"등록된 {kind} 양식이 여러 개입니다: {names}. 어느 양식으로 할까요?"))


def _resolve_form(kit_dir: Path, form: str | None) -> Path:
    if form:
        p = Path(form).expanduser()
        if p.exists():
            return p.resolve()
        raise Need(Answer("멈춤", "학교 원안지 양식 파일을 찾지 못했습니다.", ["양식 파일을 대화창에 다시 끌어다 놓아 주세요."]))
    try:
        base = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))["form"]["basename"]
    except (OSError, ValueError, KeyError):
        base = None
    cands = ([kit_dir / base, kit_dir.parent / base] if base else []) + sorted(kit_dir.glob("*.hwpx"))
    for c in cands:
        if c.exists():
            return c.resolve()
    raise Need(Answer("멈춤", "이 학교 양식 설정에 짝이 되는 원안지 양식 파일이 없습니다.",
                      [f"빈 원안지 양식 파일을 '{kit_dir.name}' 폴더에 넣어 두거나 대화창에 끌어다 놓아 주세요."]))


def _file(path: str, what: str) -> Path:
    p = Path(path).expanduser()
    if not p.exists():
        raise Need(Answer("멈춤", f"{what} 파일을 찾지 못했습니다.", ["파일을 대화창에 다시 끌어다 놓아 주세요."]))
    return p.resolve()


def _out(out_dir: str | None, stem: str) -> Path:
    p = Path(out_dir).expanduser() if out_dir else engines.output_dir() / stem
    p.mkdir(parents=True, exist_ok=True)
    return p.resolve()


def _answer(fn):
    """도구 몸통의 Need·예외를 선생님 말로 — 도구는 늘 dict를 돌려준다."""
    import functools

    @functools.wraps(fn)
    def wrapped(*a, **kw):
        try:
            return fn(*a, **kw).as_dict()
        except Need as n:
            return n.answer.as_dict()
        except Exception as e:  # noqa: BLE001 — 선생님께 Traceback을 보이지 않는다
            return stopped(f"{type(e).__name__}: {e}").as_dict()

    # 도구 몸통은 Answer를 돌려주지만 밖으로는 dict다 — FastMCP가 반환 꼴을 dict로 보게 한다.
    del wrapped.__wrapped__
    wrapped.__signature__ = inspect.signature(fn, eval_str=True).replace(return_annotation=dict)
    wrapped.__annotations__ = {**typing.get_type_hints(fn), "return": dict}
    return wrapped


# ── 도구 ─────────────────────────────────────────────────────────────────────

@mcp.tool(title="준비 확인")
@_answer
def check_setup() -> Answer:
    """처음 쓰는 선생님이면 맨 먼저 부른다. 준비 프로그램·엔진·한/글 연결·등록된 학교 양식을 확인하고,
    엔진을 미리 받아 둔다(처음 한 번은 몇 분 걸린다)."""
    if engines.uv_path() is None:
        return stopped("UV_MISSING")
    runs = {e: engines.sync(e) for e in engines.ENGINES}
    failed = {e: r for e, r in runs.items() if r.code != 0}
    if failed:
        log = "\n".join(f"[{e}] {r.text[-1500:]}" for e, r in failed.items())
        if engines.looks_offline(log):
            return Answer("멈춤", "프로그램 일부를 받지 못했습니다. 인터넷 연결을 확인해 주세요.",
                          ["인터넷이 되는지 확인하신 뒤 '다시 준비해줘'라고 말씀해 주세요.",
                           "학교 인터넷이 막혀 있으면 정보 담당 선생님께 github.com·pypi.org·astral.sh 접속을 여쭤 주세요."],
                          기술_기록=log)
        return Answer("멈춤", "준비 프로그램을 설치하다가 문제가 생겼습니다. 인터넷 문제는 아닙니다.",
                      ["Claude 앱을 완전히 껐다 켠 뒤 '다시 준비해줘'라고 말씀해 주세요. 그래도 같으면 이 안내를 그대로 알려 주세요."],
                      기술_기록=log)
    ok, log = engines.hancom_available()
    forms = _my_kits()
    engines.output_dir().mkdir(parents=True, exist_ok=True)
    engines.forms_dir().mkdir(parents=True, exist_ok=True)
    lines = ["준비가 끝났습니다."]
    lines.append("한/글 연결도 확인했습니다." if ok else "다만 한/글을 찾지 못해, 쪽 모양 확인이 필요한 시험지 만들기는 아직 할 수 없습니다.")
    lines.append(f"등록된 학교 양식: {', '.join(f'{n}({k})' for n, k, _ in forms)}." if forms
                 else "아직 등록된 학교 양식은 없습니다.")
    todo = [] if ok else ["한/글이 설치되어 있다면 한 번 켰다가 끈 뒤 '다시 확인해줘'라고 말씀해 주세요."]
    if not forms:
        todo.append("학교의 빈 원안지 양식 파일을 끌어다 놓고 '우리 학교 양식 등록해줘'라고 하시면 등록해 드립니다.")
    return Answer("완성" if ok else "확인할 곳 있음", " ".join(lines), todo,
                  파일={"학교 양식 폴더": str(engines.forms_dir()), "만든 문서 폴더": str(engines.output_dir())},
                  기술_기록=f"{engines.platform_name()} · root={engines.repo_root()}\n{log[-800:]}")


@mcp.tool(title="등록된 학교 양식 보기")
@_answer
def list_school_forms() -> Answer:
    """이 컴퓨터에 등록된 학교 양식 설정(시험지·학습지·수행평가·보고서)을 보여 준다."""
    forms = _my_kits()
    if not forms:
        return Answer("완성", "아직 등록된 학교 양식이 없습니다. 연습용 견본 양식은 언제든 쓸 수 있습니다.",
                      ["학교 양식 파일을 끌어다 놓고 '우리 학교 양식 등록해줘'라고 말씀해 주세요."],
                      파일={"학교 양식 폴더": str(engines.forms_dir())})
    return Answer("완성", "등록된 학교 양식: " + ", ".join(f"{n}({k})" for n, k, _ in forms) + ".",
                  파일={n: str(p) for n, _, p in forms})


@mcp.tool(title="시험지 원고 점검")
@_answer
def exam_check(manuscript: str, kit: str | None = None) -> Answer:
    """시험지 문제 원고(md)의 표기를 점검한다(시험지를 만들지는 않는다). manuscript = 원고 파일 경로,
    kit = 학교 양식 설정 이름이나 폴더(없으면 등록된 하나를 쓴다)."""
    md = _file(manuscript, "문제 원고")
    k = _resolve_kit(kit, "시험지")
    r = engines.run("exam", ["exam_kit.lint", str(md), "--kit", str(k)])
    return lint_answer(r.code, r.text)


@mcp.tool(title="시험지 만들기")
@_answer
def exam_build(manuscript: str, kit: str | None = None, form: str | None = None, out_dir: str | None = None,
               draft: bool = False) -> Answer:
    """문제 원고(md)로 학교 양식 그대로의 문항지·정답 표시본 hwpx를 만들고 한/글로 쪽 모양을 확인한다(몇 분 걸린다).
    시행일·인쇄 매수 같은 값이 아직 안 정해졌으면 draft=True. 결과의 `쪽_그림`을 선생님께 먼저 보여 준다.
    out_dir가 없으면 '만든문서/<원고 이름>/'에 둔다."""
    md = _file(manuscript, "문제 원고")
    k = _resolve_kit(kit, "시험지")
    f = _resolve_form(k, form)
    out = _out(out_dir, md.stem)
    args = ["exam_kit.build", str(md), "--kit", str(k), "--form", str(f), "--out", str(out)]
    if draft:
        args.append("--draft")
    r = engines.run("exam", args, timeout=engines.LONG)
    return build_answer(r.code, r.text, out, md.stem)


@mcp.tool(title="한/글 원안지를 원고로 바꾸기")
@_answer
def exam_from_hwp(hwp_file: str, kit: str | None = None, out_dir: str | None = None,
                  front: list[str] | None = None) -> Answer:
    """선생님이 한/글로 이미 만든 원안지(.hwp·.hwpx)를 문제 원고(md)로 바꾼다. 학교 양식이 없으면 일반 규칙으로 읽는다.
    문서에서 못 읽은 시험 정보는 front=["학년=2", "과목=정보"]처럼 준다."""
    src = _file(hwp_file, "원안지")
    out = _out(out_dir, src.stem)
    args = ["exam_kit.reverse", str(src), "--out", str(out / "원고.md")]
    try:
        args += ["--kit", str(_resolve_kit(kit, "시험지"))]
    except Need:
        if kit:
            raise
    if front:
        args += ["--front", *front]
    r = engines.run("exam", args, timeout=engines.SHORT)
    a = simple_answer(r.code, r.text, "원안지를 문제 원고로 바꿨습니다. 한 번 훑어보시고 다르게 읽힌 곳이 있으면 말씀해 주세요.",
                      {"문제 원고": str(out / "원고.md")})
    if a.상태 != "완성" and "--front" in r.text:
        a = Answer("원고 고칠 곳 있음", "원안지에서 시험 정보(학년·과목 등) 일부를 읽지 못했습니다.",
                   ["빠진 정보를 알려 주시면 넣어서 다시 바꾸겠습니다."], 기술_기록=a.기술_기록)
    return a


@mcp.tool(title="고친 글만 바꿔 끼우기")
@_answer
def exam_patch(manuscript: str, previous_dir: str, kit: str | None = None, form: str | None = None,
               out_dir: str | None = None) -> Answer:
    """막바지 오탈자·숫자·정답만 고쳤을 때, 앞서 만든 시험지의 쪽 배치는 그대로 두고 고친 글만 바꿔 끼운다.
    배치가 바뀌어야 하면 '다시 만들어야 함'을 돌려준다 — 그때는 exam_build."""
    md = _file(manuscript, "고친 문제 원고")
    prev = _file(previous_dir, "앞서 만든 시험지 폴더")
    k = _resolve_kit(kit, "시험지")
    f = _resolve_form(k, form)
    out = _out(out_dir, md.stem + "_고침")
    r = engines.run("exam", ["exam_kit.patch", str(md), "--prev", str(prev), "--kit", str(k), "--form", str(f),
                             "--out", str(out)], timeout=engines.LONG)
    return build_answer(r.code, r.text, out, md.stem, patch=True)


@mcp.tool(title="한/글에서 손으로 고친 곳 찾기")
@_answer
def exam_find_hand_edits(edited_hwpx: str, manuscript: str, kit: str | None = None, form: str | None = None) -> Answer:
    """선생님이 한/글에서 직접 고친 시험지 파일과 원래 원고를 견줘, 고친 곳을 원고 자리로 알려 준다.
    결과를 원고에 옮긴 뒤 exam_build로 다시 만든다(손으로 고친 것은 다시 만들면 사라지므로)."""
    hw = _file(edited_hwpx, "고친 시험지")
    md = _file(manuscript, "문제 원고")
    k = _resolve_kit(kit, "시험지")
    f = _resolve_form(k, form)
    work = _out(None, md.stem + "_손편집")
    r = engines.run("exam", ["exam_kit.handdiff", str(hw), "--md", str(md), "--kit", str(k), "--form", str(f),
                             "--work", str(work)], timeout=engines.LONG)
    if r.code == 0:
        return Answer("완성", "한/글에서 고친 곳이 없습니다. 원고와 같습니다.", 기술_기록=r.text[-1500:])
    if r.code == 1:
        return Answer("확인할 곳 있음", "한/글에서 고치신 곳을 찾았습니다. 원고에 옮겨 적고 다시 만들겠습니다.",
                      ["'반영해줘'라고 하시면 원고를 고치고 시험지를 다시 만듭니다."], 기술_기록=r.text[-4000:])
    return stopped(r.text)


@mcp.tool(title="학교 양식 살펴보기")
@_answer
def form_scan(form_file: str) -> Answer:
    """학교 빈 원안지 양식(.hwpx)을 해부해 보고서를 만든다 — 양식 등록의 첫 단계. 보고서는 에이전트가 읽고,
    선생님께는 판단이 필요한 몇 가지만 그림과 함께 묻는다(skills/exam/references/학교-등록.md)."""
    f = _file(form_file, "학교 양식")
    out = _out(None, "양식살펴보기") / f"{f.stem}_해부.md"
    r = engines.run("exam", ["exam_kit.onboard", "scan", str(f), "--out", str(out)])
    return simple_answer(r.code, r.text, "양식을 살펴봤습니다. 몇 가지만 여쭤보고 등록을 마치겠습니다.", {"해부 보고": str(out)})


@mcp.tool(title="학습지 만들기")
@_answer
def worksheet_build(manuscript: str, kit: str | None = None, out_file: str | None = None) -> Answer:
    """학습지 원고(md)로 학습지를 만든다. out_file 확장자가 .docx면 워드, 없으면 한/글(.hwpx)."""
    md = _file(manuscript, "학습지 원고")
    k = _resolve_kit(kit, "학습지")
    out = Path(out_file).expanduser() if out_file else _out(None, md.stem) / f"{md.stem}.hwpx"
    r = engines.run("worksheet", ["worksheet.cli", "compose", str(md), "--kit", str(k), "-o", str(out)])
    if r.code != 0:
        return stopped(r.text)
    c = engines.run("worksheet", ["worksheet.cli", "check", str(md), "--kit", str(k), "--out", str(out)])
    if c.code == 1:
        return Answer("확인할 곳 있음", "학습지를 만들었습니다. 자동 점검에서 살펴볼 곳이 나왔습니다.",
                      ["살펴볼 곳을 쉬운 말로 정리해 드릴게요."], 파일={"학습지": str(out)}, 기술_기록=c.text[-3000:])
    return simple_answer(c.code, c.text, "학습지를 만들었습니다. 열어 보시고 고칠 곳을 말씀해 주세요.", {"학습지": str(out)})


@mcp.tool(title="수행평가 문제지 만들기")
@_answer
def assessment_build(manuscript: str, kit: str | None = None, out_file: str | None = None) -> Answer:
    """수행평가 원고(md)로 학생용·정답용 문제지(hwpx)를 만든다."""
    md = _file(manuscript, "수행평가 원고")
    k = _resolve_kit(kit, "수행평가")
    out = Path(out_file).expanduser() if out_file else _out(None, md.stem) / f"{md.stem}.hwpx"
    r = engines.run("assessment", ["assessment.cli", "compose", str(md), "--kit", str(k), "-o", str(out)])
    files = {"문제지": str(out)} | {p.stem: str(p) for p in out.parent.glob(f"{out.stem}*.hwpx")}
    return simple_answer(r.code, r.text, "수행평가 문제지를 만들었습니다. 열어 보시고 고칠 곳을 말씀해 주세요.", files)


@mcp.tool(title="보고서·계획서 만들기")
@_answer
def report_build(plan_json: str, kit: str | None = None, out_file: str | None = None) -> Answer:
    """보고서·계획서 계획(JSON, skills/report/SKILL.md 형식)으로 견본 서식 그대로의 문서(hwpx)를 만든다.
    일정표·예산표·실적표는 블록의 rows(줄마다 칸 이름 → 값)로 줄 수만큼 늘린다. 빈칸과 합계 어긋남을 알려 준다.
    사진·로고는 블록의 pictures/picture(사진 파일 경로, 계획 파일 옆 기준), 조직도 부서는 columns로 넣는다."""
    plan = _file(plan_json, "보고서 계획")
    k = _resolve_kit(kit, "보고서")
    out = Path(out_file).expanduser() if out_file else _out(None, plan.stem) / f"{plan.stem}.hwpx"
    r = engines.run("report", ["report_kit", "make", str(plan), "--kit", str(k), "-o", str(out)])
    d = _json(r.stdout)
    if r.code != 0 or d is None or not d.get("ok"):
        return simple_answer(r.code, r.text, "문서를 만들었습니다. 열어 보시고 고칠 곳을 말씀해 주세요.", {"문서": str(out)})
    return report_answer(d.get("warnings") or [], out, r.text)


# ── 정해진 서식 채우기(학교폭력 사안 서류·회의록·동의서 …) ─────────────────────

def _resolve_form_kit(kit: str) -> Path:
    p = Path(kit).expanduser()
    if p.is_dir() and (p / "kit.json").exists():
        return p.resolve()
    for cand in (engines.forms_dir() / kit, engines.repo_root() / "form" / "kits" / kit):
        if (cand / "kit.json").exists():
            return cand.resolve()
    raise Need(Answer("멈춤", f"'{kit}' 서식 설정을 찾지 못했습니다.",
                      ["list_school_forms로 등록된 서식을 확인하거나, 서식 파일을 끌어다 놓고 등록부터 합니다."]))


def _need_school_form(d: dict | None, text: str) -> Answer | None:
    """견본 없는 장르(상장·출장·체험학습 신청서 …)는 학교마다 모양이 달라 선생님 학교 양식이 있어야 한다."""
    if not d or d.get("까닭") != "학교 양식 필요":
        return None
    form = d.get("서식") or "이 서식"
    return Answer("멈춤", f"{form}은(는) 학교마다 모양이 달라서 기본 양식을 두지 않았습니다.",
                  [f"선생님 학교에서 쓰는 빈 {form} 파일(.hwp도 됩니다)을 대화창에 끌어다 놓아 주세요. "
                   "한 번 넣어 두면 다음부터는 바로 채워 드립니다."], 기술_기록=text[-2000:])


def _json(text: str) -> dict | None:
    try:
        return json.loads(text[text.index("{"):])
    except ValueError:
        return None


@mcp.tool(title="서식 칸 이름 보기")
@_answer
def form_kit_info(kit: str) -> Answer:
    """서식 설정(예: '학교폭력' — 우리 교육청 서식으로 등록했으면 그 이름)에 든 서식과 채울 칸 이름을 보여 준다.
    form_fill에 넘길 값의 이름은 기술_기록 서식마다의 '채울이름'(칸 + 글 속 자리: 제목·학교명·작성자·체크 칸 …)을 쓴다.
    '자리'는 값을 주지 않으면 남는 견본 글이다 — 선생님이 말한 값은 빠짐없이 채우고, 모르는 것만 비운다.
    '따라채움'이 있는 서식은 학교명·학교급만 주면 비워 둔 학교장 줄·사안번호 앞머리가 그 학교에 맞춰진다."""
    k = _resolve_form_kit(kit)
    r = engines.run("form", ["form_kit", "kit", "--kit", str(k)])
    d = _json(r.stdout)
    if r.code != 0 or d is None:
        return stopped(r.text)
    names = ", ".join(d["서식"])
    need = [n for n, v in d["서식"].items() if v.get("양식필요")]
    msg = f"'{d.get('이름') or k.name}' 서식 설정에는 {names}이(가) 있습니다."
    # 채울 이름 = 칸 + 글 속 자리(제목·학교명·체크 칸 …). 자리에 값을 주지 않으면 견본 글(○○·□)이 그대로 남는다.
    for v in d["서식"].values():
        v["채울이름"] = v["칸"] + [x for x in v.get("자리", {}) if x not in v["칸"]]
        # 따라 채우기가 읽는 값(학교명·학교급) — 주면 비워 둔 학교장·사안번호가 그 학교에 맞춰진다
        v["채울이름"] += [x for x in d.get("따라채움이름", []) if x not in v["채울이름"]]
    todo = []
    if need:
        msg += f" 이 가운데 {', '.join(need)}은(는) 학교마다 모양이 달라 기본 양식이 없습니다."
        todo = ["쓰실 서식의 빈 양식 파일(.hwp도 됩니다)을 대화창에 끌어다 놓아 주세요. 한 번만 넣어 두시면 됩니다."]
    return Answer("완성", msg, todo, 파일={"서식 설정": str(k)}, 기술_기록=json.dumps(d["서식"], ensure_ascii=False))


@mcp.tool(title="서식 채우기")
@_answer
def form_fill(fill_json: str, kit: str, out_file: str | None = None) -> Answer:
    """채울 값 파일(JSON: {"서식": 이름, "값": {칸 이름: 값}, "명단": {명단 이름: [{머리: 값}]}})로
    정해진 서식의 빈칸을 채운다. 모르는 값은 비워 두고(지어 넣지 않는다) 빈 칸을 알려 준다."""
    data = _file(fill_json, "채울 값")
    k = _resolve_form_kit(kit)
    out = Path(out_file).expanduser() if out_file else _out(None, data.stem) / f"{data.stem}.hwpx"
    r = engines.run("form", ["form_kit", "fill", str(data), "--kit", str(k), "-o", str(out)])
    d = _json(r.stdout)
    if d is None or "채움" not in d:
        if need := _need_school_form(d, r.text):
            return need
        if d and d.get("까닭") == "서식 이름을 모름":
            return Answer("멈춤", "어느 서식을 채울지 정해지지 않았습니다.",
                          [f"서식 이름을 다음 중 하나로 정합니다: {', '.join(d.get('있는서식', []))}."], 기술_기록=r.text[-2000:])
        return stopped(r.text)
    blank = [b for b in d["빈칸"]]
    failed = [f"{f['칸']}: {f['까닭']}" for f in d["실패"]]
    msg = f"{d['서식']}를 채웠습니다(채운 칸 {len(d['채움'])}개)."
    if blank:
        msg += f" 비워 둔 칸이 {len(blank)}개 있습니다: {', '.join(blank)}."
    todo = ["열어 보시고 고칠 곳을 말씀해 주세요. 내기 전에 꼭 직접 확인해 주세요."]
    if failed:
        return Answer("확인할 곳 있음", msg + " 서식에서 자리를 찾지 못한 값이 있습니다.", todo,
                      확인할_곳=failed, 파일={"문서": str(out)}, 기술_기록=r.text[-3000:])
    return Answer("완성", msg, todo, 파일={"문서": str(out)}, 기술_기록=r.text[-3000:])


@mcp.tool(title="명단으로 상장·임명장 한꺼번에 만들기")
@_answer
def form_merge(names_file: str, kit: str = "상장", form: str | None = None, common: dict[str, str] | None = None,
               columns: dict[str, str] | None = None, first_numbers: dict[str, str] | None = None,
               preview: bool = False, out_dir: str | None = None) -> Answer:
    """명단(엑셀 .xlsx·.csv·.json) 한 줄마다 서식 한 장(.hwpx)을 만든다 — 상장·임명장·수료증.
    form은 서식 설정 안의 서식 이름('상장'·'임명장'). common은 모두 같은 값(수여일·학교장·내용 …, 선생님이 말한 것만),
    columns는 명단 열 이름이 다를 때 {자리 이름: 열 이름}. first_numbers는 선생님이 말한 첫 번호({"상장번호": "2026-15"},
    명단에 번호가 없는 사람에게 차례로 하나씩 늘려 붙인다 — 선생님이 말하지 않았으면 넘기지 않는다). 먼저 preview=true로 짝짓기·빈 자리를 보고 선생님께 한 번 확인한다.
    모두를 이은 '모아찍기' 파일(한 번에 인쇄)과, 서식 설정이 정하면 수상자 명단 표도 함께 만든다."""
    names = _file(names_file, "명단")
    k = _resolve_form_kit(kit)
    out = Path(out_dir).expanduser() if out_dir else engines.output_dir() / f"{form or k.name}_{names.stem}"
    args = ["form_kit", "merge", str(names), "--kit", str(k), "-o", str(out)]
    args += (["--form", form] if form else []) + (["--preview"] if preview else [])
    args += ["--common", json.dumps(common, ensure_ascii=False)] if common else []
    args += ["--columns", json.dumps(columns, ensure_ascii=False)] if columns else []
    args += ["--first-numbers", json.dumps(first_numbers, ensure_ascii=False)] if first_numbers else []
    r = engines.run("form", args)
    d = _json(r.stdout)
    if d is None or "사람수" not in d:
        if need := _need_school_form(d, r.text):
            return need
        why = (d or {}).get("까닭")
        if why == "서식 이름을 모름":
            return Answer("선택 필요", "어느 서식으로 만들지 정해 주세요: " + ", ".join(d.get("있는서식", [])) + ".",
                          기술_기록=r.text[-2000:])
        if why == "첫 번호에 숫자가 없음":
            return Answer("멈춤", "첫 번호에 숫자가 없어 차례로 늘릴 수 없습니다.",
                          ["첫 번호를 '2026-15'처럼 숫자가 들어가게 알려 주세요."], 기술_기록=r.text[-2000:])
        if why in ("명단이 비어 있음", "명단을 읽지 못함"):
            return Answer("멈춤", "명단 파일에서 사람을 읽지 못했습니다.",
                          ["엑셀(.xlsx) 파일로, 첫 줄에 '이름'·'학년'·'반'·'상명' 같은 제목을 적어 다시 주세요."],
                          기술_기록=r.text[-2000:])
        return stopped(r.text)
    who = [f"{p['누구']}: {', '.join(p['빈자리'])}" for p in d["빈자리있는사람"]]
    blank_all = d["모두빈자리"]
    if d.get("미리보기"):
        msg = f"명단에서 {d['사람수']}명을 읽었습니다. {d['서식']} {d['사람수']}장을 만들 수 있습니다."
        todo = ["이대로 만들까요? 틀린 것만 말씀해 주세요."]
        if blank_all:
            todo.insert(0, f"모두 비는 자리가 있습니다: {', '.join(blank_all)}. 알려 주시면 넣고, 아니면 비워 둡니다.")
        if d["안쓴열"]:
            msg += f" 쓰지 않는 열: {', '.join(d['안쓴열'])}."
        return Answer("확인할 곳 있음" if (blank_all or who) else "완성", msg, todo, 확인할_곳=who,
                      기술_기록=json.dumps(d, ensure_ascii=False)[-3000:])
    files = {"만든 폴더": str(out)}
    if (d.get("모아찍기") or {}).get("ok"):
        files["한 번에 인쇄할 파일"] = d["모아찍기"]["파일"]
    if (d.get("명단문서") or {}).get("파일"):
        files["명단"] = d["명단문서"]["파일"]
    msg = f"{d['서식']} {d['만든수']}장을 만들었습니다(한 사람 한 파일)."
    if "한 번에 인쇄할 파일" in files:
        msg += " 모두를 이은 '모아찍기' 파일도 만들었습니다."
    if blank_all:
        msg += f" 모두 비워 둔 자리: {', '.join(blank_all)}."
    todo = ["열어 보시고 이름이 넘치거나 줄이 밀린 곳이 있으면 말씀해 주세요. 인쇄 전에 꼭 직접 확인해 주세요."]
    if who or blank_all or d["만든수"] != d["사람수"]:
        return Answer("확인할 곳 있음", msg, todo, 확인할_곳=who, 파일=files, 기술_기록=r.text[-3000:])
    return Answer("완성", msg, todo, 파일=files, 기술_기록=r.text[-3000:])


@mcp.tool(title="교육청·학교 서식 등록하기")
@_answer
def form_register(form_file: str, kit: str, name: str | None = None) -> Answer:
    """교육청·학교 서식 파일(.hwp 또는 .hwpx)을 서식 설정 kit(학교양식 폴더 아래 이름)에 넣고 빈칸 목록을 만든다.
    칸 이름 짝짓기는 에이전트가 빈칸 목록을 보고 kit.json에 적는다(skills/form/SKILL.md)."""
    f = _file(form_file, "서식")
    k = Path(kit).expanduser() if Path(kit).expanduser().is_absolute() else engines.forms_dir() / kit
    args = ["form_kit", "register", str(f), "--kit", str(k)] + (["--name", name] if name else [])
    r = engines.run("form", args)
    d = _json(r.stdout)
    if r.code != 0 or d is None:
        return stopped(r.text)
    return Answer("완성", f"서식을 넣었습니다. 빈칸 {len(d['빈칸'])}곳을 찾았습니다. 칸 이름을 맞춰 두겠습니다.",
                  파일={"서식 설정": str(k), "빈칸 목록": str(k / f"{d['서식']}.빈칸.json")},
                  기술_기록=r.text[-3000:])


@mcp.tool(title="등록한 서식의 보기 글을 채울 자리로 바꾸기")
@_answer
def form_mark(kit: str, name: str, pairs: dict[str, str]) -> Answer:
    """form_register로 넣은 학교 서식에서, 칸이 아니라 글 속에 있는 자리(상장의 '제   호'·보기 이름 '홍길동'·
    '○○상')를 채울 자리로 바꾼다. pairs = {서식에 적힌 글 그대로: 자리 이름}. 자리 이름은 표준 서식 설정
    (form_kit_info)의 자리 이름을 쓴다. 등록한 서식 파일만 고친다."""
    k = _resolve_form_kit(kit)
    r = engines.run("form", ["form_kit", "mark", "--kit", str(k), "--name", name,
                             json.dumps(pairs, ensure_ascii=False)])
    d = _json(r.stdout)
    if d is None or "바꿈" not in d:
        if d and d.get("까닭") == "서식 이름을 모름":
            return Answer("멈춤", f"'{name}' 서식을 이 서식 설정에서 찾지 못했습니다.",
                          ["먼저 서식 파일을 등록합니다."], 기술_기록=r.text[-2000:])
        return stopped(r.text)
    if d["못찾음"]:
        return Answer("확인할 곳 있음", f"채울 자리 {len(d['바꿈'])}곳을 만들었습니다. 서식에서 찾지 못한 글이 있습니다.",
                      ["서식에 적힌 글자를 띄어쓰기까지 그대로 다시 보고 고칩니다."], 확인할_곳=d["못찾음"],
                      파일={"서식 설정": str(k)}, 기술_기록=r.text[-2000:])
    return Answer("완성", f"채울 자리 {len(d['바꿈'])}곳을 만들었습니다.", 파일={"서식 설정": str(k)},
                  기술_기록=r.text[-2000:])


def _standard_kit(k: Path, standard: str | None) -> Path | None:
    """표준 칸 이름 견본 — 주어진 이름, kit.json의 "표준", 또는 '<교육청>-<장르>'의 장르 이름으로 찾는다."""
    names = [standard] if standard else []
    try:
        names.append(json.loads((k / "kit.json").read_text(encoding="utf-8")).get("표준"))
    except (OSError, ValueError):
        pass
    names.append(k.name.rsplit("-", 1)[-1])
    for n in filter(None, names):
        cand = engines.repo_root() / "form" / "kits" / n
        if (cand / "kit.json").exists() and cand.resolve() != k.resolve():
            return cand.resolve()
    return None


@mcp.tool(title="등록한 서식 칸 맞춤 점검")
@_answer
def form_check_mapping(kit: str, standard: str | None = None) -> Answer:
    """form_register로 넣은 서식의 칸 이름 짝짓기(kit.json)가 서식과 맞는지 점검한다(읽기만).
    모든 칸에 [칸 이름]을 넣은 시험 채움 파일을 만든다. 기술_기록(JSON)의 실패·안짝지은빈칸·제안·표준에서빠짐을 보고
    에이전트가 kit.json을 고친 뒤 다시 부른다. 표준은 견본 장르 이름(예: '학교폭력') — 비우면 서식 설정 이름에서 찾는다."""
    k = _resolve_form_kit(kit)
    std = _standard_kit(k, standard)
    sample = _out(None, f"{k.name}-시험채움")
    args = ["form_kit", "check", "--kit", str(k), "--sample-dir", str(sample)] + (["--standard", str(std)] if std else [])
    r = engines.run("form", args)
    d = _json(r.stdout)
    if d is None or "서식" not in d:
        if d and d.get("까닭") == "등록된 서식이 없음":
            return Answer("멈춤", "이 서식 설정에는 아직 넣은 서식이 없습니다.",
                          ["교육청 서식 파일을 대화창에 끌어다 놓아 주세요."], 기술_기록=r.text[-2000:])
        return stopped(r.text)
    forms = d["서식"]
    bad = [f["서식"] for f in forms if not f["ok"]]
    if d["ok"]:
        return Answer("완성", f"서식 {len(forms)}개의 칸 이름이 모두 제자리를 찾았습니다. 칸마다 [칸 이름]을 넣은 시험 파일을 만들었습니다.",
                      ["시험 파일을 열어 보시고, 칸마다 이름이 맞게 들어갔는지만 봐 주세요."],
                      파일={"시험 채움 폴더": str(sample)}, 기술_기록=json.dumps(d, ensure_ascii=False))
    return Answer("확인할 곳 있음", f"서식 {len(bad)}개({', '.join(bad)})의 칸 이름 맞추기가 덜 끝났습니다. 제가 마저 맞추겠습니다.",
                  ["잠시만 기다려 주세요. 다 맞추면 시험 파일을 보여 드리겠습니다."],
                  파일={"시험 채움 폴더": str(sample)}, 기술_기록=json.dumps(d, ensure_ascii=False))


# ── 작년 문서를 올해로 ───────────────────────────────────────────────────────

@mcp.tool(title="작년 문서 살펴보기")
@_answer
def renew_survey(source_file: str, year: int | None = None, school_days_off: str | None = None,
                 last_result_file: str | None = None) -> Answer:
    """작년 한/글 문서(.hwp/.hwpx)를 읽고 '바꿀 목록 초안'을 짠다 — 학년도, 날짜(작년과 같은 주·같은 요일로 옮김),
    해만 적힌 말, 관련 공문 번호. 올해 공휴일·대체공휴일(또는 school_days_off의 재량휴업일)에 걸리는 날짜는 표시한다.
    사람·회차·예산·작년 결과처럼 선생님만 아는 것은 물을 거리로 돌려준다. 내용은 짓지 않는다.
    year: 새 문서의 학년도(없으면 문서 학년도 + 1). school_days_off: '2027-05-04 재량휴업일, 2027-06-04 개교기념일'.
    last_result_file: 작년 결과보고서(.hwp/.hwpx) — 글을 자료[1]로 돌려준다. 계획서의 '전년도 운영 결과'(참여 인원·만족도·
    개선점)를 그 글의 숫자로 바꾸는 줄을 규칙에 더한다(지어내지 않는다, 없는 숫자는 ○○).
    결과 자료[0]의 '규칙'을 선생님 확인대로 고쳐 JSON 파일로 저장한 뒤 renew_document에 넘긴다."""
    f = _file(source_file, "작년 문서")
    args = ["form_kit", "survey", str(f)]
    if year:
        args += ["--year", str(year)]
    for part in re.split(r"[,\n]", school_days_off or ""):
        m = re.match(r"\s*(\d{4})[-.]\s*(\d{1,2})[-.]\s*(\d{1,2})\.?\s*(.*)", part)
        if m:
            args += ["--off", f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}:{m[4].strip() or '학교 쉬는 날'}"]
    r = engines.run("form", args)
    d = _json(r.stdout)
    if r.code != 0 or d is None:
        return stopped(r.text)
    draft = d.get("초안") or {}
    if not draft.get("ok"):
        return Answer("확인할 곳 있음", "문서에서 학년도나 날짜를 찾지 못했습니다. 올해 몇 학년도 문서로 만들지 알려 주세요.",
                      기술_기록=json.dumps(d, ensure_ascii=False)[-12000:])
    rows = draft["바꿀목록"]
    extra: list[dict] = []
    if last_result_file:
        rf = _file(last_result_file, "작년 결과보고서")
        rr = _json(engines.run("form", ["form_kit", "survey", str(rf)]).stdout)
        if rr and rr.get("글"):
            extra.append({"작년결과보고서_글": rr["글"][:12000]})
    holiday = [f"작년 {x['찾기']}: {x['확인']}" for x in rows if "다른 날을 알려" in x.get("확인", "")]
    asks = [x["물음"] + (" (" + ", ".join(x["글"][:8]) + ")" if x.get("글") else "") for x in draft["물어볼것"]]
    msg = (f"{draft['작년']}학년도 문서를 {draft['올해']}학년도로 바꿀 목록을 짰습니다({len(rows)}가지). "
           "날짜는 작년과 같은 주·같은 요일로 옮겼습니다. 아래 표를 선생님께 한 번 보여 드리고, 틀린 곳과 더할 것만 말씀해 달라고 하세요.")
    return Answer("확인할 곳 있음" if holiday else "완성", msg,
                  ["표에서 틀린 날짜·바뀐 담당자·올해 예산을 말씀해 주시면 반영해 새 파일을 만듭니다."],
                  확인할_곳=holiday + asks,
                  자료=[{"보일표": draft["보일표"], "규칙": draft["규칙"], "그대로둠": draft["그대로둠"]}, *extra],
                  기술_기록=json.dumps({k: d[k] for k in ("해", "요일확인", "글")}, ensure_ascii=False)[-12000:])


@mcp.tool(title="작년 문서를 올해로 바꾸기")
@_answer
def renew_document(source_file: str, rules_json: str, out_file: str | None = None) -> Answer:
    """작년 문서를 바꿀 목록(JSON — renew_survey 자료[0]의 '규칙'을 고친 것: {"바꾸기": [{"찾기", "바꿀글", "정규식"?}],
    "옛값", "그대로", "기준해", "요일": "맞춤", "예산": "맞춤"})대로 본문·표·머리말까지 바꿔 새 파일(제출본)로 저장한다.
    요일은 달력으로 맞추고, 예산표 금액·합계는 산출 근거로 다시 계산한다. 바뀐 곳에 형광펜을 칠한 확인본도 만든다.
    남은 작년 해, 글이 길어져 줄이 는 표 칸을 알려 준다. 원본은 그대로 둔다."""
    f = _file(source_file, "작년 문서")
    rules = _file(rules_json, "바꿀 목록")
    out = Path(out_file).expanduser() if out_file else _out(None, f.stem) / f"{f.stem}_새해.hwpx"
    r = engines.run("form", ["form_kit", "renew", str(f), str(rules), "-o", str(out)])
    d = _json(r.stdout)
    if d is None or "바꿈" not in d:
        return stopped(r.text)
    total = sum(x["개수"] for x in d["바꿈"])
    fixed = [f"요일을 고쳤습니다: {x['글']} → {x['고친글']}" for x in d.get("요일고침", [])]
    fixed += [f"{x['항목']} 금액을 {x['적힌금액'] or '(빈칸)'} → {x['계산금액']}(으)로 고쳤습니다"
              + (f" — 산출 근거 {x['산출근거']}" if x.get("산출근거") else "") for x in d.get("예산확인", []) if x["고침"]]
    checks = [f"{x['항목']}: 적힌 금액 {x['적힌금액']}, 계산하면 {x['계산금액']}" for x in d.get("예산확인", []) if not x["고침"]]
    checks += [f"작년 해가 남아 있음: '{x['글']}' {x['개수']}곳 — {x['앞뒤'][0]}" for x in d.get("남은작년해", [])]
    checks += [f"'{x['글']}'이(가) 아직 {x['개수']}곳 남아 있음: {x['앞뒤'][0]}" for x in d["남은옛값"]]
    checks += [f"{x['글']} — {x['까닭']}" for x in d["요일확인"]]
    checks += [f"'{x}'은(는) 문서에서 찾지 못함" for x in d["못찾음"]]
    checks += [f"표 칸 글이 길어져 줄이 늘었습니다({x['줄']}줄): '{x['글']}' — 한/글에서 쪽 넘김을 봐 주세요"
               for x in d.get("줄늘어난칸", [])]
    files = {"제출본": str(out)}
    if d.get("확인본"):
        files["확인본(바뀐 곳 형광펜)"] = d["확인본"]
    msg = (f"새 파일을 만들었습니다({total}곳을 바꿨습니다). 작년 파일은 그대로 두었습니다. "
           "바뀐 곳에 형광펜을 칠한 확인본을 함께 만들었으니, 확인본으로 살펴보시고 올리실 때는 제출본을 쓰세요.")
    todo = ["확인본을 한/글로 열어 형광펜 칠한 곳을 훑어봐 주세요. 고칠 곳은 말씀만 하시면 작년 파일에서 다시 만듭니다.",
            "계획서라면 에듀파인에 올릴 기안 공문 본문도 함께 드립니다."]
    return Answer("확인할 곳 있음" if checks else "완성", msg + (f" 살펴볼 곳이 {len(checks)}군데 있습니다." if checks else ""),
                  todo, 고칠_곳=[], 확인할_곳=fixed + checks, 파일=files, 기술_기록=r.text[-3000:])


# ── 학생 개인정보 가명화 ───────────────────────────────────────────────────

def _pseudonym_dir() -> Path:
    p = engines.output_dir() / "가명문서"
    p.mkdir(parents=True, exist_ok=True)
    return p.resolve()


@mcp.tool(title="학생 개인정보 가명으로 바꾸기")
@_answer
def pseudonymize_document(source_file: str, names_file: str | None = None, style: str = "학생A",
                          keep: list[str] | None = None) -> Answer:
    """학생 정보가 든 한/글 문서(.hwp/.hwpx)의 이름·주민등록번호·전화·전자우편·주소를 가명(학생A·교사A·보호자A,
    전화1·주소1)으로 바꾼 **새 파일**과 대응표를 만든다. 원본은 그대로 둔다. 문서 내용을 읽기 **전에** 먼저 부른다 —
    결과에는 원래 값이 없고(홍○○처럼 가린 값만), 원래 값은 선생님 컴퓨터의 대응표 파일에만 있다. 대응표는 열지 않는다.
    names_file은 더 찾을 이름 명단(.txt·.csv·.xlsx, 선생님 컴퓨터의 파일). style '성○○'이면 김○○ 꼴.
    keep은 짐작이 틀려 바꾸지 않을 가명(예: ["학생C"]) — 같은 원본으로 다시 부를 때만 쓴다."""
    f = _file(source_file, "가명으로 바꿀 문서")
    args = ["form_kit", "pseudonymize", str(f), "-o", str(_pseudonym_dir()), "--style", style]
    if names_file:
        args += ["--names-file", str(_file(names_file, "이름 명단"))]
    for k in keep or []:
        args += ["--keep", k]
    r = engines.run("form", args)
    d = _json(r.stdout)
    if d is None or "바꿈" not in d:
        if d and d.get("까닭") == "명단을 읽지 못함":
            return Answer("멈춤", "이름 명단 파일을 읽지 못했습니다.",
                          ["엑셀(.xlsx) 파일로, 첫 줄에 '이름'이라고 적어 다시 주세요."], 기술_기록=r.text[-2000:])
        return stopped(r.text)
    names = [f"{x['가명']}({x['가린값']})" for x in d["바꿈"] if x["종류"] == "이름"]
    others = {k: v for k, v in d["센것"].items() if k != "이름"}
    msg = f"가명으로 바꾼 새 파일을 만들었습니다. 이름 {len(names)}명"
    msg += "".join(f", {k} {v}개" for k, v in others.items()) + "를 바꿨습니다. 원본은 그대로 두었습니다."
    if names:
        msg += " " + ", ".join(names) + "."
    checks = [f"[짐작] {x['가명']}({x['가린값']})은 본문에서 짐작한 이름입니다 — 이름이 아니면 '{x['가명']}은 그대로 둬'라고 말씀해 주세요."
              for x in d["짐작"]]
    checks += [f"[남음] {x['가명'] + ': ' if x['가명'] else ''}{x['까닭']} {x['곳']}곳"
               + (f"({x['가린값']})" if x.get("가린값") else "") for x in d["남은것"]]
    todo = ["가명 파일을 열어 실명이 남은 곳이 없는지 한 번 봐 주세요.",
            "대응표 파일에는 실명이 있습니다. 선생님 컴퓨터에만 두시고, 다른 분이나 AI에게 보내지 마세요.",
            "다 쓴 뒤 '실명으로 되돌려줘'라고 하시면 원래 이름으로 바꿔 드립니다."]
    files = {"가명 문서": d["output"], "대응표(보내지 마세요)": d["대응표"]}
    rec = json.dumps({k: d[k] for k in ("센것", "바꿈", "남은것")}, ensure_ascii=False)[-4000:]
    if checks:
        return Answer("확인할 곳 있음", msg + f" 살펴볼 곳이 {len(checks)}군데 있습니다.", todo,
                      확인할_곳=checks, 파일=files, 기술_기록=rec)
    return Answer("완성", msg, todo, 파일=files, 기술_기록=rec)


@mcp.tool(title="가명을 실명으로 되돌리기")
@_answer
def restore_real_names(source_file: str, map_file: str | None = None, out_file: str | None = None) -> Answer:
    """가명(학생A·전화1)으로 쓴 한/글 문서나 글 파일(.txt·.md)을 대응표로 실명으로 되돌린 새 파일을 만든다.
    map_file을 주지 않으면 만든문서/가명문서 폴더의 대응표가 하나일 때 그것을 쓴다. 결과에는 원래 값이 없다."""
    f = _file(source_file, "되돌릴 문서")
    if map_file:
        m = _file(map_file, "대응표")
    else:
        maps = sorted(_pseudonym_dir().glob("*_대응표.json"))
        near = f.with_name(f.stem + "_대응표.json")
        if near.exists():
            maps = [near]
        if len(maps) != 1:
            if not maps:
                return Answer("멈춤", "대응표 파일을 찾지 못했습니다.",
                              ["가명으로 바꿀 때 함께 만든 '…_대응표.json' 파일을 대화창에 끌어다 놓아 주세요."])
            return Answer("선택 필요", "대응표가 여러 개입니다. 어느 문서의 대응표인가요? "
                          + ", ".join(p.name for p in maps[:10]) + ".")
        m = maps[0]
    args = ["form_kit", "restore", str(f), "--map", str(m)]
    if out_file:
        args += ["-o", str(Path(out_file).expanduser())]
    r = engines.run("form", args)
    d = _json(r.stdout)
    if d is None or "되돌림" not in d:
        return stopped(r.text)
    total = sum(x["개수"] for x in d["되돌림"])
    msg = f"실명으로 되돌린 새 파일을 만들었습니다({total}곳). 가명 파일은 그대로 두었습니다."
    checks = [f"'{x}'이(가) 아직 남아 있습니다." for x in d["남은가명"]]
    todo = ["열어 보시고 이름·연락처가 맞게 들어갔는지 확인해 주세요."]
    if not d["되돌림"]:
        return Answer("확인할 곳 있음", "이 파일에서 가명(학생A 같은 말)을 찾지 못했습니다. 다른 대응표일 수 있습니다.",
                      ["가명으로 바꿀 때 만든 대응표가 맞는지 확인해 주세요."], 파일={"문서": d["output"]},
                      기술_기록=r.stdout[-2000:])
    if checks:
        return Answer("확인할 곳 있음", msg, todo, 확인할_곳=checks, 파일={"문서": d["output"]}, 기술_기록=r.stdout[-2000:])
    return Answer("완성", msg, todo, 파일={"문서": d["output"]}, 기술_기록=r.stdout[-2000:])


# ── 받은 문서 결재 전 검토 ───────────────────────────────────────────────────

_REVIEW_KINDS = (("요일", "날짜와 요일"), ("공문꼴", "공문 쓰는 법"), ("표기", "맞춤법·표기"), ("숫자합", "표의 합계"),
                 ("개인정보", "개인정보"))


@mcp.tool(title="결재 전에 문서 살펴보기")
@_answer
def review_document(source_file: str) -> Answer:
    """받은 한/글 문서(.hwp/.hwpx)를 읽기만 하고 날짜·요일, 공문 쓰는 법(항목 기호 차례·끝 표시·붙임·날짜·금액),
    맞춤법·띄어쓰기·이중피동(되어지다)·공문 시각 표기·어려운 공문 말,
    표의 계·합계·소계, 개인정보(주민등록번호·전화·실명 칸)를 확인해 알려 준다. 파일은 고치지 않는다.
    개인정보 값은 가려서만 돌려준다. 자세한 결과는 기술_기록(JSON)에 있다."""
    f = _file(source_file, "살펴볼 문서")
    r = engines.run("form", ["form_kit", "review", str(f)])
    d = _json(r.stdout)
    if r.code != 0 or d is None or "센것" not in d:
        return stopped(r.text)
    checks: list[str] = []
    for x in d["요일"]:
        checks.append(f"[날짜와 요일] {x['글']} — {x['까닭']}")
    for x in d["공문꼴"]:
        checks.append(f"[공문 쓰는 법] {x['까닭']}" + (f": {x['글']}" if x["글"] else ""))
    for x in d.get("표기", []):
        more = f" ({x['곳']}곳)" if x["곳"] > 1 else ""
        checks.append(f"[{x['묶음']}·{x['정도']}] '{x['글']}' → '{x['바르게']}': {x['까닭']}{more}")
    for x in d["숫자합"]:
        checks.append(f"[표의 합계] {x['표']}번째 표 {x['칸']}: 적힌 값 {x['적힌값']}, 더하면 {x['더한값']}")
    for x in d["개인정보"]:
        checks.append(f"[개인정보] {x['자리']}에 {x['종류']} {x['곳']}곳({x['가린값']})")
    summary = ", ".join(f"{name} {d['센것'][k]}곳" for k, name in _REVIEW_KINDS if d["센것"][k])
    tail = "파일은 고치지 않았습니다."
    if not checks:
        return Answer("완성", f"날짜와 요일, 공문 쓰는 법, 맞춤법·표기, 표의 합계, 개인정보를 살펴봤는데 눈에 띄는 곳이 없습니다. {tail}",
                      ["내용이 맞는지는 선생님이 한 번 더 읽어 봐 주세요."], 기술_기록=r.stdout[-6000:])
    return Answer("확인할 곳 있음", f"살펴볼 곳이 {len(checks)}군데 있습니다({summary}). {tail}",
                  ["보내신 분께 고쳐 달라고 할 내용을 정리해 드릴까요?", "기계가 찾은 것이라 틀릴 수 있으니 한 번 더 봐 주세요."],
                  확인할_곳=checks, 기술_기록=r.stdout[-6000:])


# ── 두 문서 맞춰 보기 · 공문 읽기 ──────────────────────────────────────────

@mcp.tool(title="두 문서 맞춰 보기")
@_answer
def compare_documents(first_file: str, second_file: str) -> Answer:
    """같은 일을 적은 한/글 문서 두 개(계획서↔결과보고서, 공문↔붙임, 신청서↔명단)를 읽기만 하고
    날짜·인원·금액·이름이 서로 어긋난 곳을 찾는다. 같은 이름표(기간=일시=일정, 금액=예산=집행액, 표의 '강사료 · 금액')
    아래 값이 다르면 '어긋남', 한쪽에만 나오는 값은 '한쪽에만'. 이름은 가려서(김○○)만 돌려주고 한 글자만 다르면
    오타일 수 있다고 알린다. 파일은 고치지 않는다. 자세한 결과는 기술_기록(JSON)에 있다."""
    a = _file(first_file, "첫째 문서")
    b = _file(second_file, "둘째 문서")
    r = engines.run("form", ["form_kit", "compare", str(a), str(b)])
    d = _json(r.stdout)
    if r.code != 0 or d is None or "센것" not in d:
        return stopped(r.text)
    na, nb = a.stem, b.stem
    fix: list[str] = []
    look: list[str] = []
    for x in d["어긋남"]:
        fix.append(f"[{x['종류']}] {x['이름표']}: {na}에는 {', '.join(x['가'])}, {nb}에는 {', '.join(x['나'])}")
    for x in d["이름"]:
        if "가" in x and "나" in x:
            fix.append(f"[이름] {na} {x['가자리']}의 '{x['가']}'와 {nb} {x['나자리']}의 '{x['나']}' — {x['까닭']}")
        else:
            side = "가" if "가" in x else "나"
            look.append(f"[이름] '{x[side]}'이(가) {na if side == '가' else nb}에만 있음({x[side + '자리']})")
    for x in d["한쪽에만"]:
        where = na if x["있는쪽"] == "가" else nb
        look.append(f"[{x['종류']}] {x['값']}이(가) {where}에만 있음" + (f" — '{x['이름표']}'" if x["이름표"] else ""))
    n = d["센것"]
    tail = "파일은 고치지 않았습니다."
    if not fix and not look:
        return Answer("완성", f"두 문서의 날짜·인원·금액·이름을 맞춰 봤는데 어긋난 곳이 없습니다({n['맞음']}가지가 같음). {tail}",
                      ["기계는 숫자와 이름만 봅니다. 내용은 선생님이 한 번 더 읽어 봐 주세요."], 기술_기록=r.stdout[-6000:])
    return Answer("확인할 곳 있음",
                  f"어긋난 곳 {len(fix)}군데, 한쪽에만 있는 것 {len(look)}가지를 찾았습니다({n['맞음']}가지는 같음). {tail}",
                  ["계획과 결과는 원래 다를 수 있습니다. 어느 쪽이 맞는지 알려 주시면 고칠 문장을 정리해 드릴게요.",
                   "기계가 찾은 것이라 틀릴 수 있으니 한 번 더 봐 주세요."],
                  고칠_곳=fix, 확인할_곳=look[:15], 기술_기록=r.stdout[-6000:])


_SHIFT_TAB = ("둘째 줄을 첫 글자에 맞추려면 기안기에서 그 항목 내용 첫 글자 앞에 커서를 두고 "
              "Shift+Tab을 누르세요.")


def _gian_problems(d: dict) -> list[str]:
    out = [f"{p['줄']}번째 줄: {p['까닭']}" for p in d.get("형식", [])]
    out += [f"'{w['글']}' → {w['바르게']} ({w['까닭']})" for w in d.get("표기", []) if w.get("정도") == "고쳐야 함"]
    return out


@mcp.tool(title="에듀파인 기안 공문 만들기")
@_answer
def gian_body(body_json: str, out_dir: str | None = None, last_year_json: str | None = None) -> Answer:
    """K-에듀파인 기안기에 그대로 붙여 넣을 기안 공문 제목·본문 글을 공문서 작성 규칙대로 맞춘다 — 항목 기호
    (1. 가. 1) 가) (1) (가) ① ㉮, 가나다는 하 다음 거 너 더), 단계마다 공백 2칸 들여쓰기, 항목이 하나면 기호 없음,
    붙임(1건 '붙임  이름 1부.', 여러 건은 둘째 줄부터 공백 6칸), 끝 표시 "  끝.", 날짜 "2027. 4. 15.(목)",
    시각 "14:00", 물결표 붙임, 금액 "금12,500원(금일만이천오백원)". 만든 뒤 검사까지 한다.
    body_json: {"제목": "…", "본문": ["글", {"글": "…", "아래": [...]}], "붙임": ["이름 1부"], "요일": "맞춤"(작년 공문을
    새로 쓸 때만 — 틀린 요일을 고친다)}. 수신·경유·발신 명의·결재란은 넣지 않는다(기안기 서식에 있다).
    last_year_json: gian_read_last_year로 읽은 작년 구조(JSON 파일) — 주면 바뀐 곳 목록을 낸다.
    결과의 제목과 본문을 선생님께 **코드 블록 두 개**(제목, 본문)로 그대로 보여 준다. 파일은 보관용 .txt뿐이다
    (기안기는 파일 불러오기에서 꺼지므로 한/글 파일을 만들지 않는다)."""
    data = _file(body_json, "기안 본문 내용")
    out = Path(out_dir).expanduser() if out_dir else _out(None, "기안")
    args = ["form_kit", "gian", str(data), "-o", str(out)]
    if last_year_json:
        args += ["--before", str(_file(last_year_json, "작년 공문"))]
    r = engines.run("form", args)
    d = _json(r.stdout)
    if d is None or not d.get("ok"):
        return stopped(r.text)
    msg = ("기안기에 붙여 넣을 제목과 본문입니다.\n\n제목\n```\n" + (d["제목"] or "○○") + "\n```\n\n본문\n```\n"
           + d["본문"] + "\n```")
    todo = ["제목은 기안기 제목 칸에, 본문은 본문 칸에 각각 복사해 붙여 넣으세요."]
    if d.get("두줄넘는항목"):
        todo.append(_SHIFT_TAB)
    look = list(d["확인할곳"]) + _gian_problems(d.get("검사", {}))
    changed = [f"{c['곳']}: {c['전'] or '(없음)'} → {c['후'] or '(없음)'}" for c in d.get("바뀐곳", [])]
    if changed:
        msg += f"\n\n작년 공문에서 바뀐 곳 {len(changed)}군데:\n" + "\n".join("- " + c for c in changed)
    files = {"글 파일(보관용)": d["글파일"]}
    if look:
        return Answer("확인할 곳 있음", msg, todo, 확인할_곳=look, 파일=files, 기술_기록=r.text[-2000:])
    return Answer("완성", msg, todo, 파일=files, 기술_기록=r.text[-2000:])


@mcp.tool(title="기안 본문 검사")
@_answer
def gian_check(text: str) -> Answer:
    """이미 쓴 기안 본문 글(에듀파인에 붙여 넣을 글)이 공문서 규칙에 맞는지 검사한다 — 항목 기호 차례, 들여쓰기 칸 수,
    기호 뒤 공백, 빈 줄, 붙임 꼴, 끝 표시, 날짜·요일·시각·금액·쌍점·물결표, 맞춤법·띄어쓰기(표기 규칙). 고치지 않는다.
    text: 본문 글 그대로(제목 빼고), 또는 그 글이 든 .txt 파일 경로."""
    p = Path(text).expanduser()
    if "\n" not in text and p.suffix.lower() == ".txt" and p.exists():
        src = p.resolve()
    else:
        src = _out(None, "기안") / "검사할_본문.txt"
        src.write_text(text, encoding="utf-8")
    r = engines.run("form", ["form_kit", "gian-check", str(src)])
    d = _json(r.stdout)
    if d is None or "형식" not in d:
        return stopped(r.text)
    probs = _gian_problems(d)
    soft = [f"'{w['글']}' → {w['바르게']} ({w['까닭']})" for w in d.get("표기", []) if w.get("정도") != "고쳐야 함"]
    if not probs and not soft:
        return Answer("완성", "공문서 규칙에 맞습니다. 그대로 붙여 넣으셔도 됩니다.", 기술_기록=r.text[-2000:])
    return Answer("확인할 곳 있음", f"고칠 곳 {len(probs)}군데, 고치면 좋은 곳 {len(soft)}군데를 찾았습니다.",
                  ["고친 본문을 바로 만들어 드릴까요?"], 고칠_곳=probs, 확인할_곳=soft, 기술_기록=r.text[-2000:])


@mcp.tool(title="작년 기안 공문 읽기")
@_answer
def gian_read_last_year(source: str | None = None, text: str | None = None) -> Answer:
    """작년 기안 공문을 읽어 gian_body에 넣을 구조(제목·본문 항목 나무·붙임)와 바꿀거리(해·날짜·금액)를 낸다.
    source: 기안기 'PC저장' 파일(.hwp/.hwpx/.odt/.html) 또는 .txt 경로. text: 에듀파인 문서 화면에서 복사해 대화창에
    붙여 넣은 글. 둘 중 하나. 들여쓰기가 흐트러져도 항목 기호 꼴로 단계를 정하고, 수신·결재란 등은 뺀다.
    결과 '파일'의 JSON을 고쳐(해·날짜·담당·회차) 바꿀 목록을 선생님께 한 번 확인받은 뒤 gian_body(body_json=고친 JSON,
    last_year_json=이 파일)로 새 공문을 만든다. 요일은 직접 고치지 말고 고친 JSON에 "요일": "맞춤"을 넣는다."""
    out = _out(None, "기안")
    if text and text.strip():
        src = out / "작년_공문_붙여넣은글.txt"
        src.write_text(text, encoding="utf-8")
    elif source:
        src = _file(source, "작년 공문")
    else:
        return Answer("멈춤", "작년 공문이 없습니다.",
                      ["에듀파인 문서 화면에서 본문을 복사해 붙여 넣거나, 'PC저장'으로 받은 파일을 끌어다 놓아 주세요."])
    r = engines.run("form", ["form_kit", "gian-read", str(src)])
    d = _json(r.stdout)
    if d is None:
        return stopped(r.text)
    if not d.get("ok"):
        why = d.get("까닭", "")
        if why == "명단을 읽지 못함":  # 읽을 수 없는 파일 꼴
            return Answer("멈춤", "이 파일은 읽을 수 없습니다.",
                          ["에듀파인 문서 화면에서 본문을 복사해 대화창에 붙여 넣어 주세요."], 기술_기록=r.text[-2000:])
        return Answer("멈춤", "작년 공문에서 본문을 찾지 못했습니다.",
                      ["본문(1. 2. 항목이 있는 부분)을 복사해 붙여 넣어 주세요."], 기술_기록=r.text[-2000:])
    saved = out / "작년_공문.json"
    saved.write_text(json.dumps({k: d[k] for k in ("제목", "본문", "붙임")}, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    w = d["바꿀거리"]
    bits = []
    if w["해"]:
        bits.append("해 " + ", ".join(f"{y}({n}곳)" for y, n in w["해"].items()))
    if w["날짜"]:
        bits.append(f"날짜 {len(w['날짜'])}개")
    if w["금액"]:
        bits.append(f"금액 {len(w['금액'])}개")
    msg = f"작년 공문 '{d['제목'] or '(제목 없음)'}'을(를) 읽었습니다. 바꿀 만한 곳: " + (", ".join(bits) or "없음") + "."
    return Answer("완성", msg, ["바꿀 목록(학년도, 날짜, 담당, 회차, 금액)을 정리해 선생님께 한 번 확인받겠습니다."],
                  확인할_곳=w["날짜"] + w["금액"], 파일={"작년 공문 구조": str(saved)}, 기술_기록=r.text[-2000:])


@mcp.tool(title="평가 계획서 만들기")
@_answer
def evalplan_build(blank_form: str, plan_md: str, out_file: str | None = None) -> Answer:
    """교과 평가 계획서를 학교(교육청) 빈 양식(.hwpx/.hwp) 그대로 채운다 — 운영 계획표, 성취기준·성취수준, 성취율,
    반영 비율, 영역별 세부 채점 기준, 글 칸, 제목·담당 교사·정의적 능력 표를 채우고 양식의 안내 글(빨간 글씨·보기 제목)을 걷는다.
    plan_md는 skills/assessment-plan/계획글_꼴.md 꼴로 쓴 계획 글(선생님이 먼저 읽고 확인한 것). 양식 원본은 그대로 둔다."""
    blank = _file(blank_form, "빈 평가 계획서 양식")
    plan = _file(plan_md, "계획 글")
    out = Path(out_file).expanduser() if out_file else _out(None, plan.stem) / f"{plan.stem}_평가계획.hwpx"
    r = engines.run("form", ["form_kit", "evalplan", str(blank), str(plan), "-o", str(out)], timeout=engines.LONG)
    d = _json(r.stdout)
    if d and d.get("까닭") == "계획 글을 읽지 못함":
        return Answer("멈춤", "계획 글에서 운영 계획표·성취기준·세부 기준을 찾지 못했습니다.",
                      ["계획 글을 정해진 꼴(Ⅰ. 교수학습 운영 계획 표, 1.~11. 절)로 다시 정리하겠습니다."], 기술_기록=r.text[-2000:])
    if d is None or not d.get("ok"):
        return stopped(r.text)
    n = d["채운것"]
    msg = (f"평가 계획서를 학교 양식에 채웠습니다(운영 계획 {n['운영계획_행']}줄, 성취기준 {n['성취기준']}개, "
           f"세부 기준 {n['세부기준_영역']}영역, 반영 비율 {n['반영비율_행']}줄).")
    todo = ["한/글로 열어 표가 밀리지 않았는지, 내용이 맞는지 직접 확인해 주세요. 자동으로 채운 것은 보조입니다."]
    if d["확인할곳"]:
        return Answer("확인할 곳 있음", msg + f" 직접 보셔야 할 곳이 {len(d['확인할곳'])}군데 있습니다.", todo,
                      확인할_곳=d["확인할곳"], 파일={"문서": d["파일"]}, 기술_기록=r.text[-3000:])
    return Answer("완성", msg, todo, 파일={"문서": d["파일"]}, 기술_기록=r.text[-3000:])


@mcp.tool(title="다 쓴 서식의 명단 표 읽기")
@_answer
def form_read_rows(document: str, kit: str, name: str | None = None) -> Answer:
    """다 쓴 서식 문서(.hwpx/.hwp)에서 명단 표와 칸을 읽어 값으로 돌려준다 — 읽기만 한다.
    예: 지난 회의록(kit '회의록', name '회의록')의 '후속조치' 칸을 읽어 다음 회의록 협의 내용의 '지난 조치 확인'으로 잇는다.
    학교 조치대장 양식을 등록했으면 그 표(name '조치대장')도 읽는다. 선생님이 한/글에서 손으로 적은 글도 읽힌다.
    읽은 값은 기술_기록의 JSON("명단", "칸")에 있다."""
    doc = _file(document, "읽을 문서")
    k = _resolve_form_kit(kit)
    r = engines.run("form", ["form_kit", "rows", str(doc), "--kit", str(k)] + (["--name", name] if name else []))
    d = _json(r.stdout)
    if d is None or ("명단" not in d and d.get("까닭") != "서식 이름을 모름"):
        return stopped(r.text)
    if "명단" not in d:
        return Answer("멈춤", "어느 서식의 표를 읽을지 정해지지 않았습니다.",
                      [f"서식 이름을 다음 중 하나로 정합니다: {', '.join(d.get('있는서식', []))}."], 기술_기록=r.text[-2000:])
    filled = {k: v for k, v in d.get("칸", {}).items() if v}
    counts = ", ".join([f"{m} {len(v)}줄" for m, v in d["명단"].items()] + ([f"칸 {len(filled)}개"] if filled else []))
    rec = json.dumps({"서식": d["서식"], "명단": d["명단"], "칸": d.get("칸", {})}, ensure_ascii=False)
    if d.get("못찾은명단"):
        return Answer("확인할 곳 있음", f"{d['서식']}의 표를 다 찾지 못했습니다({counts or '읽은 표 없음'}).",
                      ["이 문서가 그 서식으로 만든 것이 맞는지 확인해 주세요."],
                      확인할_곳=[f"{m} 표를 찾지 못함" for m in d["못찾은명단"]], 파일={"문서": str(doc)}, 기술_기록=rec)
    return Answer("완성", f"{d['서식']}에서 표를 읽었습니다({counts}). 문서는 고치지 않았습니다.", 파일={"문서": str(doc)},
                  기술_기록=rec)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
