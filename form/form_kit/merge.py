"""명단 일괄 — 명단(엑셀·CSV) 한 줄마다 서식 한 장. 상장·임명장·수료증처럼 사람만 바뀌는 문서.

`hwpx_automation.mail_merge.merge_template_rows`(공개)가 한 사람당 .hwpx 한 파일을 만든다. 여기서는 그 앞뒤만 한다:

- 명단 읽기: .xlsx·.csv(엑셀이 저장한 EUC-KR CSV도)·.json. 빈 줄은 버리고 값 앞뒤 빈칸을 뗀다.
- 열 이름 맞추기: 선생님 명단의 '이름'·'성명' 열을 서식의 {{수상자}}에 — 킷의 `별칭`, 따로 준 `열짝`으로.
  `학년`·`반` 열만 있으면 킷의 `합치기`("{학년}학년 {반}반")로 {{학년반}}을 만든다.
- 모두 같은 값(수여일·학교장 …)은 `공통`으로 한 번만. 명단에 그 사람 값이 있으면 명단이 이긴다.
- 차례 번호(상장번호)는 선생님이 준 첫 번호("2026-15")에서 끝 숫자만 하나씩 늘린다. 첫 번호가 없으면 비운다.
- 서식에 이미 적힌 앞뒤 글자(킷 `다듬기`: "제 {{상장번호}} 호")는 값에서 뗀다 — "제 제2026-15호 호"가 되지 않게.
- 모르는 값은 비운다 — 날짜·번호를 지어 넣지 않고, 빈 자리를 사람마다 알린다.
- 덤: 모두를 한 파일로 이은 `모아찍기.hwpx`(한 번에 인쇄), 킷이 정하면 수상자 명단 표(`fill`) 한 장.

킷의 서식 하나에 `일괄`을 적는다:

    "상장": {"파일": "상장.hwpx",
             "일괄": {"파일이름": "{순번}_{학년반}_{수상자}", "명단서식": "수상자명단", "명단": "수상자"}}
    킷 맨 위: "별칭": {"수상자": ["성명", "이름"]}, "합치기": {"학년반": "{학년}학년 {반}반"}
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any

from hwpx.document import HwpxDocument
from hwpx.tools.document_merge import append_document
from hwpx.tools.id_integrity import check_id_integrity
from hwpx_automation.mail_merge import (
    MailMergeFilenameCollisionError,
    inspect_mail_merge_placeholders,
    load_mail_merge_rows,
    merge_template_rows,
)

PRINT_ALL = "모아찍기.hwpx"
_FIELD = re.compile(r"\{([^{}:!]+)[^{}]*\}")


def read_rows(data: str | Path | list[dict[str, Any]]) -> list[dict[str, str]]:
    """명단을 읽어 줄마다 {열 이름: 값} — 빈 줄은 버리고, 열 이름·값의 앞뒤 빈칸을 뗀다."""
    if isinstance(data, (str, Path)) and Path(data).suffix.lower() == ".csv":
        raw = Path(data).read_bytes()
        for enc in ("utf-8-sig", "cp949"):  # 엑셀 'CSV(쉼표로 분리)'는 한국어 윈도에서 EUC-KR로 저장한다
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("명단 CSV의 글자 인코딩을 알 수 없음")
        rows: list[dict[str, Any]] = list(csv.DictReader(io.StringIO(text)))
    else:
        rows = load_mail_merge_rows(data)
    out = []
    for row in rows:
        clean = {str(k).strip(): ("" if v is None else str(v).strip()) for k, v in row.items() if k is not None and str(k).strip()}
        if any(clean.values()):
            out.append(clean)
    return out


def _alias_groups(kit: dict[str, Any], columns: dict[str, str] | None) -> dict[str, list[str]]:
    groups = {k: list(v) for k, v in (kit.get("별칭") or {}).items()}
    for key, col in (columns or {}).items():
        groups[key] = [col, *[c for c in groups.get(key, []) if c != col]]
    return groups


def _fields(pattern: str) -> list[str]:
    return [m.group(1).strip() for m in _FIELD.finditer(pattern)]


def normalize(rows: list[dict[str, str]], keys: list[str], kit: dict[str, Any], *,
              columns: dict[str, str] | None = None, common: dict[str, str] | None = None) -> tuple[list[dict[str, str]], dict[str, str]]:
    """자리표시 이름(keys)마다 값을 찾는다: 같은 이름 열 → 열짝·별칭 열 → 합치기 → 공통. 못 찾으면 비운다.

    돌려주는 짝표는 {자리표시: 어디서 왔나}(열 이름, '합치기: …', '공통', '없음')."""
    groups = _alias_groups(kit, columns)
    joins: dict[str, str] = kit.get("합치기") or {}
    common = {k: str(v).strip() for k, v in (common or {}).items() if v is not None}
    source: dict[str, str] = {}
    out = []
    for row in rows:
        new = dict(row)
        for key in keys:
            explicit = (columns or {}).get(key)
            value, came = "", "없음"
            if explicit and row.get(explicit, ""):
                value, came = row[explicit], explicit
            elif row.get(key, ""):
                value, came = row[key], key
            else:
                for col in groups.get(key, []):
                    if row.get(col, ""):
                        value, came = row[col], col
                        break
            if not value and key in joins and all(row.get(f, "") for f in _fields(joins[key])):
                value, came = joins[key].format_map({f: row[f] for f in _fields(joins[key])}), f"합치기: {joins[key]}"
            if not value and common.get(key, ""):
                value, came = common[key], "공통"
            new[key] = value
            if came != "없음" or key not in source:
                source[key] = came
        out.append(new)
    return out, source


_LAST_NUMBER = re.compile(r"(\d+)(?!.*\d)")


def number_from(first: str, step: int) -> str:
    """첫 번호의 끝 숫자만 step만큼 늘린다 — '2026-015' → '2026-016', 자릿수는 지킨다."""
    m = _LAST_NUMBER.search(first)
    if m is None:
        raise ValueError(f"첫 번호에 숫자가 없음: {first}")
    n = str(int(m.group(1)) + step).zfill(len(m.group(1)))
    return first[: m.start()] + n + first[m.end():]


def trim(value: str, head: str = "", tail: str = "") -> str:
    """'제2026-15호' → '2026-15' — 서식이 '제 {{상장번호}} 호'일 때 값의 '제'·'호'가 겹치지 않게."""
    v = value.strip()
    if head and v.startswith(head):
        v = v[len(head):].lstrip()
    if tail and v.endswith(tail):
        v = v[: -len(tail)].rstrip()
    return v


def _filename_pattern(pattern: str | None) -> str:
    p = pattern or "{순번}_{수상자}"
    p = p.replace("{순번}", "{index:03d}")
    return p if p.lower().endswith(".hwpx") else p + ".hwpx"


def _who(row: dict[str, str], keys: list[str], index: int) -> str:
    bits = [row.get(k, "") for k in keys if row.get(k, "")]
    return " ".join(bits[:2]) or f"{index}번째 줄"


def merge(data: str | Path | list[dict[str, Any]], kit_dir: str | Path, output_dir: str | Path, *,
          form: str | None = None, common: dict[str, str] | None = None, columns: dict[str, str] | None = None,
          first_numbers: dict[str, str] | None = None, preview: bool = False, print_all: bool = True) -> dict[str, Any]:
    """명단 한 줄마다 킷 서식 한 장(.hwpx)을 output_dir에 만든다. preview=True면 만들지 않고 짝짓기·빈 자리만 보인다."""
    from . import fill, load_kit  # 순환 import 피함

    kit_dir = Path(kit_dir)
    kit = load_kit(kit_dir)
    forms = kit.get("서식", {})
    batchable = [n for n, v in forms.items() if "일괄" in v]
    name = form or (batchable[0] if len(batchable) == 1 else None)
    if name not in forms:
        return {"ok": False, "까닭": "서식 이름을 모름", "서식": name, "있는서식": batchable or list(forms)}
    spec = forms[name]
    if not spec.get("파일"):
        from . import need_form

        return need_form(kit_dir, name)
    batch = spec.get("일괄") or {}
    template = kit_dir / spec["파일"]
    keys = sorted(inspect_mail_merge_placeholders(template)["keys"])

    rows = read_rows(data)
    if not rows:
        return {"ok": False, "까닭": "명단이 비어 있음"}
    header = list(dict.fromkeys(k for r in rows for k in r))
    rows, source = normalize(rows, keys, kit, columns=columns, common=common)
    for key, first in (first_numbers or {}).items():  # 명단에 번호가 없는 사람만, 명단 차례대로
        if not re.search(r"\d", str(first)):
            return {"ok": False, "까닭": "첫 번호에 숫자가 없음", "첫번호": {key: first}}
        step = 0
        for r in rows:
            if not r.get(key, ""):
                r[key] = number_from(str(first), step)
                step += 1
        if step:
            source[key] = f"첫 번호 {first}부터"
    for key, (head, tail) in (kit.get("다듬기") or {}).items():  # 서식에 이미 적힌 앞뒤 글자는 값에서 뗀다
        for r in rows:
            r[key] = trim(r.get(key, ""), head, tail)
    used = {c for c in source.values()} | set((columns or {}).values())
    used |= {f for j in (kit.get("합치기") or {}).values() for f in _fields(j)}
    who_keys = batch.get("누구", ["학년반", "수상자"])
    pattern = _filename_pattern(batch.get("파일이름"))
    all_blank = [k for k in keys if all(not r.get(k, "") for r in rows)]
    people = [{"순번": i, "누구": _who(r, who_keys, i), "빈자리": [k for k in keys if not r.get(k, "") and k not in all_blank]}
              for i, r in enumerate(rows, start=1)]
    report: dict[str, Any] = {
        "서식": name, "사람수": len(rows), "자리표시": keys,
        "열짝": source, "명단열": header, "안쓴열": [c for c in header if c not in used],
        "모두빈자리": all_blank,  # 아무에게도 값이 없는 자리 — 공통 값을 물을 곳
        "빈자리있는사람": [p for p in people if p["빈자리"]],  # 몇 사람만 빈 자리 — 명단을 고칠 곳
    }
    if preview:
        names = [pattern.replace("{index:03d}", f"{i:03d}").format_map(_Blank(r)) for i, r in enumerate(rows[:3], start=1)]
        return {"ok": True, "미리보기": True, **report, "파일이름_예": names}

    out_dir = Path(output_dir)
    try:
        result = merge_template_rows(template, rows, output_dir=out_dir, filename_pattern=pattern)
    except MailMergeFilenameCollisionError as e:
        return {"ok": False, "까닭": "파일 이름 겹침", **report, "기술": str(e)}
    files = [r["filename"] for r in result["rows"] if r["created"]]
    report["파일"] = files
    report["만든수"] = result["createdCount"]
    report["열림검사"] = bool(result["openSafety"].get("ok", True)) if isinstance(result.get("openSafety"), dict) else None

    if print_all and len(files) > 1:
        report["모아찍기"] = _print_all(files, out_dir / PRINT_ALL)
    if batch.get("명단서식") in forms:
        roster_form = batch["명단서식"]
        roster_name = batch.get("명단") or next(iter(forms[roster_form].get("명단", {})), None)
        report["명단문서"] = _roster(fill, kit, kit_dir, roster_form, roster_name, rows, common, out_dir)
    report["ok"] = not report["모두빈자리"] and not report["빈자리있는사람"] and report["만든수"] == len(rows)
    report["visualComplete"] = None
    return report


class _Blank(dict):
    def __missing__(self, key: str) -> str:
        return ""


def _print_all(files: list[str], target: Path) -> dict[str, Any]:
    """한 사람 한 장 파일들을 쪽 나눔으로 이어 한 파일로 — 한/글에서 한 번에 인쇄한다."""
    try:
        doc = HwpxDocument.open(files[0])
        for f in files[1:]:
            section = doc.sections[-1]
            start = len(section.paragraphs)
            append_document(doc, f)
            if len(section.paragraphs) > start:
                section.paragraphs[start].page_break = True
        dangling = check_id_integrity(doc).dangling
        if dangling:
            doc.close()
            return {"ok": False, "까닭": f"이은 파일의 참조 {len(dangling)}곳이 어긋남"}
        target.parent.mkdir(parents=True, exist_ok=True)
        doc.save(target)
        doc.close()
    except Exception as e:  # noqa: BLE001 — 낱장은 이미 다 만들었다. 모아찍기만 못 만든 것으로 알린다.
        return {"ok": False, "까닭": f"{type(e).__name__}: {e}"}
    return {"ok": True, "파일": str(target), "장수": len(files)}


def _roster(fill, kit: dict[str, Any], kit_dir: Path, form: str, roster: str | None, rows: list[dict[str, str]],
            common: dict[str, str] | None, out_dir: Path) -> dict[str, Any]:
    """같은 명단으로 명단 표 문서 한 장(수상자 명단 등) — 머리 이름표는 별칭으로 찾고, '연번'은 줄 차례."""
    spec = kit["서식"][form]
    header = spec.get("명단", {}).get(roster, {}).get("머리", [])
    groups = _alias_groups(kit, None)
    people = []
    for i, r in enumerate(rows, start=1):
        person = {}
        for h in header:
            v = r.get(h, "")
            if not v:
                for key, aliases in groups.items():
                    if h in aliases and r.get(key, ""):
                        v = r[key]
                        break
            if not v and h in ("연번", "순번", "번호"):
                v = str(i)
            person[h] = v
        people.append(person)
    holders = inspect_mail_merge_placeholders(kit_dir / spec["파일"])["keys"]
    values = {k: (common or {}).get(k, "") for k in holders}
    for k in holders:  # 모두에게 같은 값(상명 등)이면 명단 제목에도 쓴다
        vals = {r.get(k, "") for r in rows}
        if not values[k] and len(vals) == 1:
            values[k] = vals.pop()
    out = out_dir / f"{form}.hwpx"
    res = fill({"서식": form, "값": values, "명단": {roster: people}} if roster else {"서식": form, "값": values},
               kit_dir, out)
    return {"ok": res["ok"], "파일": res["output"], "빈칸": res["빈칸"], "실패": res["실패"]}
