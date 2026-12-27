"""엔진 출력 → 선생님이 읽을 말.

엔진은 개발자 말(끝 코드, E005 L13, RenderUnavailable, front-matter…)로 답한다. 이 모듈은 그것을
  - 상태 한 낱말(완성 · 확인할 곳 있음 · 원고 고칠 곳 있음 · 다시 만들어야 함 · 멈춤)
  - 선생님께 그대로 전해도 되는 안내 문장
  - 다음에 하실 일
로 옮긴다. 원래 출력은 `기술_기록`에 남겨 에이전트가 볼 수 있게 하되, 선생님께 보이지 않는 것이 원칙이다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# 원고 규칙 검사 줄: "E005 L13 1번 정답 표기 0개"
LINT_LINE = re.compile(r"^\s*([EWM]\d{3}[a-z]?)\s+L(\d+)\s+(.*)$")

# 원고 규칙 코드 → 고치는 법(선생님 말). 코드 뜻의 정본은 skills/exam/references/검사-레지스트리.md.
LINT_HINTS: dict[str, str] = {
    "E001": "원고 표기 방식에 맞지 않는 줄이 있습니다. 그 줄을 보여 주시면 고쳐 드릴게요.",
    "E002": "문제 번호가 1번부터 빠짐없이 차례대로인지 봐 주세요.",
    "E003": "문제 머리에 배점을 [3.0점]처럼 적어 주세요.",
    "W003": "배점은 [3.0점]처럼 소수 한 자리로 적는 것을 권합니다.",
    "E004": "문제 배점을 모두 더한 값과 만점이 같아야 합니다.",
    "E005": "정답 보기 앞에 * 를 하나만 붙여 주세요(예: *② ㄱ, ㄷ).",
    "W005": "정답 표시(*)가 없는 문제가 있습니다. 최종본 전에 정답을 표시해 주세요.",
    "E006": "보기는 ①부터 ⑤까지 다섯 개를 한 줄에 하나씩 적어 주세요.",
    "E007": "한 번호에 정답이 너무 몰려 있습니다. 정답 번호를 고르게 나눠 주세요.",
    "W007": "정답 번호별 개수가 모두 똑같습니다. 의도하신 것인지 확인해 주세요.",
    "E008": "자료·표·그림 → 〈보기〉 → 보기(①~⑤) 순서로 놓아 주세요.",
    "E009": "짝짓기 답항표의 칸 수가 맞지 않습니다.",
    "E010": "그림 파일이 원고와 같은 폴더에 있는지 봐 주세요.",
    "E011": "세트 문항의 번호 묶음이 맞지 않습니다.",
    "E012": "[7~8]처럼 범위를 쓸 때 물결은 '∼' 글자를 씁니다. 제가 고쳐 드릴 수 있습니다.",
    "E013": "〈보기〉 항목은 ㄱ. ㄴ. ㄷ. 으로 시작해 주세요.",
    "E014": "학교 문항 규칙에서 쓰지 않는 낱말(예: 적합하다·올바르다)이 들어 있습니다.",
    "E015": "부정 발문(옳지 않은 것은?)에는 '가장'을 쓰지 않습니다.",
    "E016": "'않은'·'아닌'·'틀린' 같은 말은 밑줄로 표시하고, 굵은 글씨는 쓰지 않습니다.",
    "E017": "'다음'은 상자 자료에만 씁니다(예: '다음 그림' 대신 '그림').",
    "E018": "'위 글'은 '윗글'로 씁니다.",
    "W019": "보기가 길이순·가나다순이 아닙니다. 의도하신 순서인지 확인해 주세요.",
    "W020": "발문이 물음표(?)로 끝나지 않습니다.",
    "E021": "1번 문제에는 단 나눔·쪽 나눔을 걸 수 없습니다.",
    "E024": "보기·상자 글에는 굵은 글씨(**)를 쓸 수 없습니다. 별표가 그대로 찍힙니다.",
    "E025": "수식 표기가 맞지 않는 곳이 있습니다.",
    "E026": "원본에서 옮긴 서술형 구간 파일이 원고 옆에 없습니다.",
    "E030": "표가 너무 넓습니다(7열까지). 행과 열을 바꿔 세로로 놓아 주세요.",
    "W022": "그림을 원래보다 줄여 넣습니다. 글자가 읽히는지 확인해 주세요.",
    "W023": "그림을 원래보다 늘려 넣습니다. 인쇄하면 흐려질 수 있습니다.",
}


@dataclass
class Answer:
    상태: str
    안내: str
    다음_할_일: list[str] = field(default_factory=list)
    고칠_곳: list[str] = field(default_factory=list)
    확인할_곳: list[str] = field(default_factory=list)
    파일: dict[str, str] = field(default_factory=dict)
    쪽_그림: list[str] = field(default_factory=list)
    자료: list[dict] = field(default_factory=list)  # 찾은 원문(예: 성취기준) — 그대로 옮겨 쓰라고 준다
    출처: str = ""  # 자료의 출처 표기(라이선스) — 문서에 옮길 때 함께 적는다
    기술_기록: str = ""

    def as_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if v not in ("", [], {})}
        d.setdefault("상태", self.상태)
        d.setdefault("안내", self.안내)
        return d


def _tail(text: str, n: int = 40) -> str:
    lines = text.strip().splitlines()
    return "\n".join(lines[-n:])


def lint_items(text: str) -> tuple[list[str], list[str]]:
    """규칙 검사 줄들 → (오류 안내, 경고 안내)."""
    errs, warns = [], []
    for ln in text.splitlines():
        m = LINT_LINE.match(ln)
        if not m:
            continue
        code, line_no, msg = m.groups()
        hint = LINT_HINTS.get(code, "")
        item = f"원고 {line_no}번째 줄: {msg}" + (f" — {hint}" if hint else "")
        (errs if code.startswith("E") else warns).append(item)
    return errs, warns


# 알려진 멈춤 → (상태, 안내, 다음 할 일). 위에서부터 먼저 맞는 것.
_STOPS: list[tuple[re.Pattern, str, list[str]]] = [
    (re.compile(r"UV_MISSING"),
     "hwpx-school을 돌릴 준비 프로그램(uv)이 이 컴퓨터에 없습니다.",
     ["인터넷이 되는지 확인하신 뒤 'hwpx-school 준비 확인해줘'라고 다시 말씀해 주세요.",
      "학교 인터넷이 막혀 있으면 정보 담당 선생님께 astral.sh·github.com 접속을 여쭤 주세요."]),
    (re.compile(r"HancomBusy|잠금을 .*넘게 쥐고"),
     "다른 작업이 한/글을 쓰고 있어 차례를 기다리다 멈췄습니다.",
     ["한/글로 하시던 작업을 마치신 뒤 '다시 해줘'라고 말씀해 주세요."]),
    (re.compile(r"RenderUnavailable|오라클을 쓸 수 없다|HANCOM_NO"),
     "한/글(한컴오피스)을 찾지 못했습니다.",
     ["한/글이 설치되어 있는지 확인해 주세요.",
      "설치되어 있다면 한/글을 한 번 켰다가 끈 뒤 '다시 해줘'라고 말씀해 주세요."]),
    (re.compile(r"HANCOM_HUNG|last_hang"),
     "한/글이 응답하지 않습니다.",
     ["한/글 창을 모두 닫고(필요하면 컴퓨터를 다시 시작하고) '다시 해줘'라고 말씀해 주세요."]),
    (re.compile(r"PermissionError|다른 프로그램에 열려"),
     "만든 파일이 한/글에 열려 있어 새로 바꿀 수 없습니다.",
     ["한/글에서 그 시험지 파일을 닫으신 뒤 '다시 해줘'라고 말씀해 주세요."]),
    (re.compile(r"front-matter가 없다|front-matter를 닫는"),
     "원고 맨 위의 시험 정보 칸(학년·과목 등)이 없거나 닫히지 않았습니다.",
     ["제가 시험 정보 칸을 채워 드릴 수 있습니다. 학년·학기·차·과목·시행일을 알려 주세요."]),
    (re.compile(r"TIMEOUT"),
     "작업이 너무 오래 걸려 멈췄습니다.",
     ["한/글에 열린 대화상자가 없는지 봐 주시고 '다시 해줘'라고 말씀해 주세요."]),
    (re.compile(r"킷 파일|load_kit|TODO|schema"),
     "학교 양식 설정에 빠진 곳이 있습니다.",
     ["'학교 양식 설정 다시 봐줘'라고 말씀해 주세요."]),
    (re.compile(r"FileNotFoundError|No such file"),
     "말씀하신 파일을 찾지 못했습니다.",
     ["파일을 대화창에 다시 끌어다 놓아 주세요."]),
]

_MISSING_KEYS = re.compile(r"필수 키 누락: \[([^\]]*)\]")
_UNKNOWN_KEYS = re.compile(r"모르는 키: \[([^\]]*)\]")


def _keys(s: str) -> str:
    return ", ".join(k.strip().strip("'\"") for k in s.split(",") if k.strip())


def stopped(text: str) -> Answer:
    """예외·멈춤 출력 → 선생님 말. 모르는 멈춤이면 일반 안내."""
    m = _MISSING_KEYS.search(text)
    if m:
        return Answer("원고 고칠 곳 있음", f"원고 맨 위 시험 정보 칸에 빠진 것이 있습니다: {_keys(m.group(1))}.",
                      ["빠진 값을 알려 주시면 제가 채워 넣겠습니다."], 기술_기록=_tail(text))
    m = _UNKNOWN_KEYS.search(text)
    if m:
        return Answer("원고 고칠 곳 있음", f"원고 맨 위 시험 정보 칸에 이 양식이 모르는 항목이 있습니다: {_keys(m.group(1))}.",
                      ["그 줄을 지우거나 이름을 고치면 됩니다. 제가 고쳐 드릴 수 있습니다."], 기술_기록=_tail(text))
    for pat, msg, todo in _STOPS:
        if pat.search(text):
            return Answer("멈춤", msg, list(todo), 기술_기록=_tail(text))
    return Answer("멈춤", "예상하지 못한 문제로 멈췄습니다.",
                  ["'다시 해줘'라고 말씀해 주세요. 같은 문제가 또 나면 개발자에게 알릴 내용을 정리해 드리겠습니다."],
                  기술_기록=_tail(text))


def _is_traceback(text: str) -> bool:
    return "Traceback (most recent call last)" in text or text.strip().startswith("오류:")


def lint_answer(code: int, text: str) -> Answer:
    if code not in (0, 1) or (_is_traceback(text) and not LINT_LINE.search(text)):
        return stopped(text)
    errs, warns = lint_items(text)
    if errs:
        return Answer("원고 고칠 곳 있음", f"원고에 고칠 곳이 {len(errs)}군데 있습니다. 고치기 전에는 시험지를 만들지 않습니다.",
                      ["아래 고칠 곳을 확인해 주세요. '고쳐줘'라고 하시면 제가 원고를 고칩니다."],
                      고칠_곳=errs, 확인할_곳=warns, 기술_기록=_tail(text))
    return Answer("문제없음", "원고 표기에 문제가 없습니다." + (f" 다만 살펴볼 곳이 {len(warns)}군데 있습니다." if warns else ""),
                  확인할_곳=warns, 기술_기록=_tail(text))


def _report_checks(report: Path) -> list[str]:
    """보고.md의 '확인 필요' 절 → 항목들(굵게 표시는 걷는다)."""
    if not report.exists():
        return []
    out, inside = [], False
    for ln in report.read_text(encoding="utf-8").splitlines():
        if ln.startswith("## "):
            inside = ln.startswith("## 확인 필요")
            continue
        if inside and ln.startswith("- ") and ln.strip() != "- 없음":
            out.append(ln[2:].replace("**", "").strip())
    return out


def exam_outputs(out_dir: Path, stem: str) -> tuple[dict[str, str], list[str]]:
    files = {}
    for label, name in (("문항지", f"{stem}_문항지.hwpx"), ("정답 표시본", f"{stem}_답표시본.hwpx"), ("보고서", "보고.md")):
        p = out_dir / name
        if p.exists():
            files[label] = str(p)
    pages = sorted(str(p) for p in (out_dir / "렌더").glob(f"{stem}_문항지_p*.png")) if (out_dir / "렌더").is_dir() else []
    return files, pages


def build_answer(code: int, text: str, out_dir: Path, stem: str, *, patch: bool = False) -> Answer:
    """exam build(·patch) 끝 코드: 0 기계 잔존 0 · 1 원고 규칙 오류 · 2 기계 잔존 · 3(patch) 다시 조판 · 4(patch) 달라진 곳 없음."""
    # 잡히지 않은 예외도 끝 코드 1로 끝나므로, 끝 코드보다 Traceback을 먼저 본다.
    if code not in (0, 1, 2, 3, 4) or _is_traceback(text):
        a = stopped(text)
        a.안내 += " 앞서 만든 시험지 파일은 그대로 남아 있습니다." if (out_dir / f"{stem}_문항지.hwpx").exists() else ""
        return a
    files, pages = exam_outputs(out_dir, stem)
    checks = _report_checks(out_dir / "보고.md")
    if code == 1:
        errs, warns = lint_items(text)
        return Answer("원고 고칠 곳 있음", f"원고에 고칠 곳이 {len(errs)}군데 있어 시험지를 만들지 않았습니다.",
                      ["'고쳐줘'라고 하시면 제가 원고를 고친 뒤 다시 만들겠습니다."],
                      고칠_곳=errs, 확인할_곳=warns, 기술_기록=_tail(text))
    if code == 3:
        return Answer("다시 만들어야 함", "고친 내용 때문에 쪽 배치가 달라져서, 고친 글만 바꿔 끼울 수 없습니다.",
                      ["'처음부터 다시 만들어줘'라고 하시면 시험지를 새로 짭니다."], 기술_기록=_tail(text))
    if code == 4:
        return Answer("바뀐 곳 없음", "고친 원고에서 앞서 만든 시험지와 달라진 글이나 정답을 찾지 못해, 새 파일을 만들지 않았습니다.",
                      ["원고에 고친 내용이 저장되어 있는지, 앞서 만든 시험지 폴더가 맞는지 제가 확인하겠습니다."], 기술_기록=_tail(text))
    state = "완성" if code == 0 and not checks else "확인할 곳 있음"
    what = "고친 글을 바꿔 끼웠습니다" if patch else "시험지를 만들었습니다"
    msg = f"{what}. 문항지와 정답 표시본 두 파일입니다."
    if code == 2:
        msg += " 자동 점검에서 걸린 곳이 있어 보고서에 적어 두었습니다."
    if checks:
        msg += f" 직접 봐 주셔야 할 곳이 {len(checks)}군데 있습니다."
    msg += " 자동 점검은 보조일 뿐이니, 내기 전에 꼭 직접 확인해 주세요."
    return Answer(state, msg, ["쪽 그림을 보시고 고칠 곳을 말씀해 주세요."], 확인할_곳=checks,
                  파일=files, 쪽_그림=pages, 기술_기록=_tail(text, 15))


_FORM_CHECK = re.compile(r"^양식 칸 점검: 고칠 곳 \d+$", re.M)


def form_check_answer(code: int, text: str, name: str) -> Answer:
    """exam onboard check 끝 코드: 0 문제없음 · 1 고칠 곳. 예외도 1로 끝나므로 점검 줄이 있는지 먼저 본다."""
    if code not in (0, 1) or _is_traceback(text) or not _FORM_CHECK.search(text):
        return stopped(text)
    checks = [ln[2:] for ln in text[_FORM_CHECK.search(text).end():].splitlines() if ln.startswith("- ")]
    if code == 0 and not checks:
        return Answer("완성", f"'{name}' 양식 등록에 빠진 곳이 없습니다. 이제 시험지를 만들 수 있습니다.", 기술_기록=_tail(text, 15))
    return Answer("확인할 곳 있음", f"'{name}' 양식 등록에서 맞추지 못한 자리가 {len(checks)}군데 있습니다. 제가 마저 맞추겠습니다.",
                  확인할_곳=checks, 기술_기록=_tail(text))


def simple_answer(code: int, text: str, ok_msg: str, files: dict[str, str] | None = None,
                  ok_codes: tuple[int, ...] = (0,)) -> Answer:
    if code in ok_codes and not _is_traceback(text):
        return Answer("완성", ok_msg, 파일=files or {}, 기술_기록=_tail(text, 15))
    return stopped(text)


_PICTURE_SAYS = {
    "PICTURE_MISSING": "사진을 받지 않아 사진 칸을 비워 두었습니다",
    "PICTURE_NOT_FOUND": "사진 파일을 찾지 못했습니다",
    "PICTURE_FORMAT": "그림 파일이 아니거나 한/글이 못 여는 형식입니다(JPG·PNG로 바꿔 주세요. 아이폰 HEIC 사진은 JPG로 저장하거나 보내기 해 주세요)",
    "PICTURE_BROKEN": "사진 파일이 깨져 있어 읽지 못했습니다",
    "PICTURE_NO_FRAME": "그 자리에는 사진 칸이 없어 사진을 넣지 못했습니다",
}


def _picture_notes(warnings: list[str]) -> list[str]:
    """사진·로고 경고 → 선생님 말(파일 이름만 남긴다)."""
    notes: list[str] = []
    for w in warnings:
        code, _, rest = w.partition(": ")
        if code in _PICTURE_SAYS:
            name = rest.split()[-1] if code in ("PICTURE_NOT_FOUND", "PICTURE_FORMAT", "PICTURE_BROKEN") else ""
            notes.append(_PICTURE_SAYS[code] + (f": {name}" if name else ""))
    return notes


def report_answer(warnings: list[str], out: Path, text: str) -> Answer:
    """보고서·계획서 결과 — 빈칸과 합계 어긋남을 선생님 말로 알린다(고치지는 않는다)."""
    blanks: list[str] = []
    for w in warnings:
        m = re.match(r"MARKED_SLOT_EMPTY: no value for \{\{(.+?)\}\}", w)
        if m:
            blanks.append(m.group(1).replace(".", " "))
        m = re.match(r"MARKED_ROW_EMPTY: (\S+) (\d+)(행|열) \[(.*)\]", w)
        if m:
            cols = ", ".join(c.strip(" '") for c in m.group(4).split(","))
            blanks.append(f"{m.group(1)} {m.group(2)}째 {'줄' if m.group(3) == '행' else '칸'}({cols})")
    sums = [w.split(": ", 1)[1] for w in warnings if w.startswith("SUM_MISMATCH")]
    pictures = _picture_notes(warnings)
    msg = "문서를 만들었습니다."
    if blanks:
        msg += f" 비워 둔 칸이 {len(blanks)}곳 있습니다: {'; '.join(blanks)}."
    todo = ["열어 보시고 고칠 곳을 말씀해 주세요. ○○로 비운 곳은 알려 주시면 채워 드립니다."]
    if pictures:
        todo.append("사진은 대화창에 올려 주시거나 사진이 든 폴더를 알려 주시면 넣어 드립니다. "
                    "한/글에서 회색 사진 칸을 누르고 [입력]-[그림]으로 직접 넣으셔도 됩니다.")
    files = {"문서": str(out)}
    if sums or pictures:
        notes = pictures + sums
        msg += " 표의 합계가 줄마다 더한 값과 다릅니다." if sums else ""
        return Answer("확인할 곳 있음", msg, todo, 확인할_곳=notes, 파일=files, 기술_기록=_tail(text, 15))
    return Answer("완성", msg, todo, 파일=files, 기술_기록=_tail(text, 15))
