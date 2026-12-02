"""손편집 대조 — 한/글에서 손으로 고친 원안지(문항지·답 표시본)를 원고로 되읽어 정본 원고와 문항별로 견준다.

    uv run python -W ignore -m exam_kit.handdiff <손편집본.hwpx> --md <정본 원고.md> --kit <학교 킷> --form <서식.hwpx> \\
        --work <산출 폴더>

산출물(hwpx)은 생성물이라 한/글에서 고친 것은 다음 조판 때 사라진다. 이 도구는 무엇을 고쳤는지 원고 자리(문항·발문·박스·
답지·배점·정답)로 알려 준다 — 그 자리를 원고에 옮겨 다시 조판한다(손편집을 원고로 되돌리는 것은 사람 몫).

양쪽을 같은 길로 읽는다: 정본 원고는 렌더 없이 조판(roundtrip.rebuild)한 뒤 되읽고, 손편집본도 되읽는다(reverse). 그래서
역변환의 표기 관례(코드 줄 번호 표시·발문 줄 잇기 등)가 차이로 잡히지 않는다. 견줌은 왕복 검사와 같은 정규화(공백 빼기·
킷 글 바꾸기·그림 파일 이름 빼기)를 쓰고, 알릴 때는 정규화 전 글을 보인다. 배치(쪽·단·간격·자간)는 견주지 않는다.

손편집본에 정답 형광펜이 없으면(문항지) 정답은 견주지 않는다. 끝 코드 0 같다 · 1 다르다 · 2 멈춤.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .kit import Kit, load_kit
from .reverse import ReverseStop, kit_profile, reverse
from .roundtrip import _그림, _items, rebuild
from .scan import Scan, scan_markdown
from .source import SourceError


@dataclass(frozen=True)
class Diff:
    where: str    # 원고 자리 — '6번 박스·표·그림'
    before: tuple  # 정본 원고 쪽 값(정규화 전)
    after: tuple   # 손편집본 쪽 값(정규화 전)


def _raw_items(s: Scan) -> dict[str, tuple]:
    """roundtrip._items와 같은 자리 이름 — 값은 정규화 전 글(보여 줄 것)."""
    def g(t: str) -> str:
        return _그림.sub(lambda m: f"[그림{m.group(1) or ''}]", t)

    out: dict[str, tuple] = {"문항 수": (len(s.questions),), "세트": tuple(st.rng for st in s.sets)}
    for st in s.sets:
        out[f"세트 {st.rng[0]}~{st.rng[1]} 지문"] = tuple(st.passage)
        out[f"세트 {st.rng[0]}~{st.rng[1]} 박스"] = tuple((b.kind, tuple(g(x) for x in b.lines)) for b in st.blocks)
    for x in s.questions:
        n = x.number
        out[f"{n}번 배점"] = (x.points,)
        out[f"{n}번 정답"] = tuple(c.mark for c in x.choices if c.correct)
        out[f"{n}번 발문"] = tuple(x.stem)
        out[f"{n}번 박스·표·그림"] = tuple((b.kind, tuple(g(t) for t in b.lines), tuple(b.attrs.get("머리") or ()))
                                         for b in x.blocks)
        out[f"{n}번 답지"] = tuple(f"{c.mark} {c.text}" for c in x.choices)
    out["보존 블록"] = tuple(tuple(b.lines) for b in s.preserved)
    return out


def handdiff(edited: Path, md: str, kit: Kit, form: Path, work: Path, image_root: Path) -> tuple[list[Diff], list[str]]:
    """(다른 곳, 알림). 다른 곳이 없으면 손편집이 원고 자리로는 없다(배치만 바뀌었거나 아무것도 안 바뀌었다)."""
    work = Path(work)
    profile = kit_profile(kit)
    original = scan_markdown(md, kit.front_matter)
    if original.errors:
        raise ValueError(f"정본 원고가 원고 문법에 맞지 않는다: L{original.errors[0].line_no} {original.errors[0].reason}")
    pristine = rebuild(md, kit, form, image_root, work / "정본_조판.hwpx")
    md_a = reverse(pristine, profile, image_dir=work / "정본_그림")
    md_b = reverse(Path(edited), profile, image_dir=work / "손편집_그림")
    (work / "정본_되읽기.md").write_text(md_a, encoding="utf-8")
    (work / "손편집_되읽기.md").write_text(md_b, encoding="utf-8")
    a, b = scan_markdown(md_a, kit.front_matter), scan_markdown(md_b, kit.front_matter)
    pairs = kit.typeset.get("text_replace") or ()
    na, nb = _items(a, pairs), _items(b, pairs)
    ra, rb = _raw_items(a), _raw_items(b)
    notes = []
    if not any(c.correct for x in b.questions for c in x.choices):
        notes.append("손편집본에 정답 형광펜이 없다(문항지) — 정답은 견주지 않았다")
        skip = {k for k in na if k.endswith("번 정답")}
    else:
        skip = set()
    diffs = [Diff(k, ra.get(k, ()), rb.get(k, ())) for k in dict.fromkeys([*na, *nb])
             if k not in skip and na.get(k) != nb.get(k)]
    return diffs, notes


def _leaves(v) -> list[str]:
    """값 → 줄 목록(블록·표는 줄마다). 블록 종류·머리 같은 짧은 값도 한 줄."""
    if isinstance(v, tuple):
        return [x for item in v for x in _leaves(item)]
    return [str(v)]


def _lines(before: tuple, after: tuple) -> list[str]:
    """두 값에서 다른 줄만(차례대로 견줌, 줄 수가 다르면 남는 줄은 '(없음)'과)."""
    import difflib

    a, b = _leaves(before), _leaves(after)
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        for k in range(max(i2 - i1, j2 - j1)):
            x = a[i1 + k] if i1 + k < i2 else "(없음)"
            y = b[j1 + k] if j1 + k < j2 else "(없음)"
            out.append(f"    정본: {x}\n    손편집: {y}")
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="손편집 대조 — 한/글에서 고친 원안지를 원고 자리로 알린다. 끝 코드 0 같다 · 1 다르다 · 2 멈춤")
    ap.add_argument("hwpx", help="손으로 고친 문항지·답 표시본 hwpx")
    ap.add_argument("--md", required=True, help="그 원안지를 조판한 정본 원고")
    ap.add_argument("--kit", required=True)
    ap.add_argument("--form", required=True, help="학교 원안지 양식 hwpx")
    ap.add_argument("--work", required=True, help="되읽은 원고 등 산출 폴더(git 미추적 자리)")
    a = ap.parse_args(argv)
    md_path = Path(a.md)
    try:
        diffs, notes = handdiff(Path(a.hwpx), md_path.read_text(encoding="utf-8"), load_kit(Path(a.kit)), Path(a.form),
                                Path(a.work), md_path.parent)
    except (ReverseStop, SourceError, ValueError) as e:
        print(f"손편집 대조 멈춤 — {e}")
        return 2
    for n in notes:
        print(f"알림: {n}")
    if not diffs:
        print("손편집 대조: 원고 자리로는 같다(배치·간격·자간은 견주지 않는다)")
        return 0
    print(f"손편집 대조: 고친 곳 {len(diffs)} — 원고에 옮겨 다시 조판한다")
    for d in diffs:
        print(f"- {d.where}")
        for ln in _lines(d.before, d.after):
            print(ln)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
