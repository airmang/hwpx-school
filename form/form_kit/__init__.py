"""서식 채우기 — 교육청·학교가 정해 둔 고정 서식(표 칸·자리표시)을 그대로 두고 빈칸만 채운다.

학교폭력 사안 접수 보고서, 회의록, 동의서처럼 "모양은 정해져 있고 칸만 채우는" 한/글 문서가 대상이다.
판단(어느 칸에 무엇을, 어떤 문체로)은 스킬이 하고, 여기서는 python-hwpx 공개 API로 손만 쓴다(AGENTS.md 헌법 1·2).

킷 = 폴더 하나: kit.json + 서식 파일(.hwpx) 여럿.

    {"이름": "...", "서식": {"사안접수보고서": {
        "파일": "사안접수보고서.hwpx",
        "칸": {"사안번호": "사안번호 > right", ...},            # 표준 이름 → 이름표 길(fill_by_path)
        "명단": {"관련학생": {"머리": ["구분", "학년반", "성명"]}}  # 머리 행 아래로 한 사람씩, 모자라면 행을 늘린다
    }}}

서식 안의 {{이름}} 자리표시는 값의 같은 이름으로 바뀐다. 모르는 값은 비워 둔다(지어 넣지 않는다).
"""

from __future__ import annotations

import inspect
import json
import re
import shutil
from pathlib import Path
from typing import Any

from hwpx.document import HwpxDocument
from hwpx_automation.forms.labels import fill_by_path, find_cell_by_label, form_slots
from hwpx_automation.mail_merge import inspect_mail_merge_placeholders

from .derive import derive, inputs

KIT_FILE = "kit.json"
NEED_FORM = "학교 양식 필요"


_LOOSE = re.compile(r"[\s,.?!·…~]")  # 겹침을 볼 때 띄어쓰기·문장부호는 보지 않는다


def _drop_repeat(value: str, above: str) -> str:
    """서식이 자리 바로 위에 이미 찍어 둔 글(예: '학부모님 안녕하십니까?')로 값이 시작하면 그 앞부분을 뺀다.

    에이전트가 인사말 칸에 인사를 또 쓰면 인쇄물에 같은 인사가 두 번 나온다. 서식 글은 그대로 두고 값만 다듬는다.
    """
    want = _LOOSE.sub("", above)
    if len(want) < 4 or not _LOOSE.sub("", value).startswith(want):
        return value
    got = 0
    for i, ch in enumerate(value):
        if not _LOOSE.match(ch):
            got += 1
            if got == len(want):
                return value[i + 1:].lstrip(" \t,.?!·…~\n")
    return value


def _line_above(plain: str, key: str) -> str:
    """plain 글에서 {{key}} 바로 위(빈 줄은 건너뜀) 한 줄 — 다른 자리표시가 있는 줄이면 빈 글."""
    at = plain.find("{{" + key + "}}")
    if at < 0:
        return ""
    line_start = plain.rfind("\n", 0, at) + 1
    if plain[line_start:at].strip():  # 같은 줄 앞에 글이 있으면 그 글이 '위'다
        above = plain[line_start:at]
    else:
        lines = [ln for ln in plain[:line_start].split("\n") if ln.strip()]
        above = lines[-1] if lines else ""
    return "" if "{{" in above else above.strip()


def need_form(kit_dir: str | Path, name: str) -> dict[str, Any]:
    """견본 서식이 없는 표준 킷(학교마다 양식이 다른 장르) — 선생님 학교 양식을 등록해야 채울 수 있다."""
    return {"ok": False, "까닭": NEED_FORM, "서식": name, "킷": Path(kit_dir).name}


def _norm(text: str) -> str:
    """이름표 비교용 — 빈칸·끝 쌍점을 뺀다('성  명:' == '성명')."""
    return re.sub(r"\s+", "", text or "").rstrip(":：")


def open_form(path: str | Path) -> HwpxDocument:
    """서식 파일을 연다 — .hwp도 python-hwpx가 바로 HWPX로 읽는다."""
    return HwpxDocument.open(str(path))


def load_kit(kit_dir: str | Path) -> dict[str, Any]:
    p = Path(kit_dir) / KIT_FILE
    if not p.exists():
        return {"이름": Path(kit_dir).name, "서식": {}}
    return json.loads(p.read_text(encoding="utf-8"))


def _save_kit(kit_dir: Path, kit: dict[str, Any]) -> None:
    (kit_dir / KIT_FILE).write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def slots(form: str | Path | HwpxDocument) -> dict[str, Any]:
    """서식의 빈칸(이름표 옆·아래 빈 칸과 그 길)과 {{자리표시}}를 읽는다 — 읽기만 한다."""
    doc = form if isinstance(form, HwpxDocument) else open_form(form)
    found = form_slots(doc)["slots"]
    holders = inspect_mail_merge_placeholders(doc)["keys"]
    return {
        "빈칸": [{"이름표": s["label"], "길": s["path"], "표": s["table_index"],
                 "행": s["target_cell"]["row"], "열": s["target_cell"]["col"], "너비mm": s["width_mm"]} for s in found],
        "자리표시": holders,
        "표": [{"표": i, "행수": t.row_count, "열수": t.column_count,
               "첫행": [_cell_text(t, 0, c) for c in range(t.column_count)]}
              for i, t in enumerate(doc.tables.with_nested)],
    }


def register(form_file: str | Path, kit_dir: str | Path, name: str | None = None) -> dict[str, Any]:
    """학교·교육청 서식(.hwp/.hwpx)을 킷에 넣는다 — HWPX로 저장하고 빈칸 목록을 돌려준다.

    칸 이름 짝짓기(표준 이름 → 길)는 스킬이 빈칸 목록을 보고 kit.json의 "칸"에 쓴다.
    """
    src = Path(form_file)
    kit_dir = Path(kit_dir)
    kit_dir.mkdir(parents=True, exist_ok=True)
    name = name or src.stem
    target = kit_dir / f"{name}.hwpx"
    if src.suffix.lower() == ".hwpx":
        if src.resolve() != target.resolve():
            shutil.copyfile(src, target)
        doc = open_form(target)
    else:
        doc = open_form(src)
        doc.save(target)
        doc = open_form(target)
    found = slots(doc)
    kit = load_kit(kit_dir)
    entry = kit.setdefault("서식", {}).setdefault(name, {})
    entry["파일"] = target.name
    entry.setdefault("칸", {})
    _save_kit(kit_dir, kit)
    (kit_dir / f"{name}.빈칸.json").write_text(json.dumps(found, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "서식": name, "파일": str(target), **found}


def mark(kit_dir: str | Path, name: str, pairs: dict[str, str]) -> dict[str, Any]:
    """등록한 학교 서식의 보기 글을 {{자리표시}}로 바꾼다 — 상장의 '제   호'·'홍길동'처럼 칸이 아닌 글자리.

    pairs = {"서식에 적힌 글 그대로": "자리 이름"} — 값에 {{…}}가 있으면 그 글 그대로(앞뒤 글 포함). 찾은 곳마다 바꾸고,
    못 찾은 글은 돌려준다. 자리 이름만 준 짝은 원래 글을 kit.json "기본값"에 적어, 채울 때 값이 없으면 원래 글이 남는다.
    """
    kit_dir = Path(kit_dir)
    spec = load_kit(kit_dir).get("서식", {}).get(name)
    if spec is None or not spec.get("파일"):
        return {"ok": False, "까닭": "서식 이름을 모름", "서식": name}
    target = kit_dir / spec["파일"]
    doc = open_form(target)
    done: dict[str, int] = {}
    missing: list[str] = []
    kit = load_kit(kit_dir)
    defaults = kit["서식"][name].setdefault("기본값", {})
    for text, key in pairs.items():
        holder = key if "{{" in key else "{{" + key + "}}"
        count = doc.text.replace(text, holder, everywhere=True)
        if count:
            done[holder] = done.get(holder, 0) + count
            if "{{" not in key:  # 값을 안 주면 원래 글이 남게(빈 □·'OO고등학교'가 지워지지 않게)
                defaults[key] = text
        else:
            missing.append(text)
    doc.save(target)
    if not defaults:
        kit["서식"][name].pop("기본값")
    _save_kit(kit_dir, kit)
    return {"ok": not missing, "서식": name, "바꿈": done, "못찾음": missing,
            "자리표시": inspect_mail_merge_placeholders(open_form(target))["keys"]}


def _cell_text(table: Any, row: int, col: int) -> str:
    pos = table.cell_map[row][col]
    return pos.cell.text if pos.is_anchor else ""


def _find_roster_table(doc: HwpxDocument, header: list[str]) -> tuple[Any, int, list[int]] | None:
    """머리 이름표가 모두 든 행을 가진 표 — (표, 머리 행, 열 번호들)."""
    want = [_norm(h) for h in header]
    for table in doc.tables.with_nested:
        grid = table.cell_map
        for r, row in enumerate(grid):
            texts = {}
            for c, pos in enumerate(row):
                if pos.is_anchor:
                    texts.setdefault(_norm(pos.cell.text), c)
            cols = [texts.get(h, next((c for t, c in texts.items() if t.startswith(h)), None)) for h in want]
            if None not in cols:  # 머리 칸에 안내 글이 붙어도('비고 ※중복체크 가능') 앞머리로 찾는다
                return table, r, cols
    return None


def _roster_rows(table: Any, head_row: int, cols: list[int]) -> int:
    """머리 행 아래로 명단 행이 몇 줄인지 — 머리 칸과 같은 자리·너비의 칸이 이어지는 동안."""
    grid = table.cell_map
    spans = [grid[head_row][c].col_span for c in cols]
    n = 0
    for r in range(head_row + 1, table.row_count):
        row = grid[r]
        if not all(row[c].is_anchor and row[c].col_span == w for c, w in zip(cols, spans)):
            break
        n += 1
    return n


def _fill_roster(doc: HwpxDocument, header: list[str], people: list[dict[str, Any]]) -> dict[str, Any]:
    hit = _find_roster_table(doc, header)
    if hit is None:
        return {"ok": False, "까닭": "머리 행을 찾지 못함", "머리": header}
    table, head_row, cols = hit
    room = _roster_rows(table, head_row, cols)
    if len(people) > room:  # 명단 칸 아래에 다른 칸(기타 사항 등)이 이어지는 서식도 명단 끝 행 아래로 늘린다
        last = head_row + room
        preset = {c: _cell_text(table, last, c) for c in cols}  # 빈 행에 미리 적힌 글(가해관련□ …)은 새 행에도
        doc.tables.insert_rows(table, last, len(people) - room, side="above")  # 세로 병합 이름칸(관련학생)이 같이 늘게
        grid = table.cell_map
        for r in range(last, last + len(people) - room):
            for c, text in preset.items():
                if text.strip() and grid[r][c].is_anchor:
                    grid[r][c].cell.text = text
    grid = table.cell_map
    filled = 0
    for i, person in enumerate(people):
        r = head_row + 1 + i
        for h, c in zip(header, cols):
            value = person.get(h, person.get(_norm(h), ""))
            pos = grid[r][c]
            if pos.is_anchor and str(value).strip():
                pos.cell.text = str(value)
        filled += 1
    return {"ok": True, "사람": filled, "늘린행": max(0, len(people) - room)}


def rows(
    document: str | Path, kit_dir: str | Path, name: str | None = None, *,
    preserve_whitespace: bool = False, preserve_blank_rows: bool = False,
) -> dict[str, Any]:
    """다 쓴 문서에서 킷 서식의 명단 표와 칸을 읽어 낸다 — 읽기만 한다.

    preserve_whitespace는 앞뒤 공백을, preserve_blank_rows는 비어 있는 행도 보존한다.
    저장 후 원본 값과 실제 행 위치를 대조할 때 쓴다.
    지난 회의 조치대장(선생님이 한/글에서 '조치 결과'를 손으로 적은 파일)이나 지난 회의록의 '후속 조치' 칸을 다음
    회의록으로 이어 쓸 때처럼, 채운 값을 다시 돌려받는 데 쓴다. 기본적으로 칸이 모두 빈 행은 건너뛴다. 칸은 이름표 한 걸음
    (`이름표 > right|down`)으로 된 것만 읽고, 이름표가 문서에 하나뿐일 때만 돌려준다.
    """
    def displayed(value: str) -> str:
        return value if preserve_whitespace else value.strip()

    kit_dir = Path(kit_dir)
    forms = {n: v for n, v in load_kit(kit_dir).get("서식", {}).items() if v.get("명단") or v.get("칸")}
    name = name or (next(iter(forms)) if len(forms) == 1 else None)
    if name not in forms:
        return {"ok": False, "까닭": "서식 이름을 모름", "서식": name, "있는서식": list(forms)}
    with open_form(document) as doc:
        fields: dict[str, str] = {}
        for key, path in forms[name].get("칸", {}).items():
            m = re.fullmatch(r"(.+?) > (right|down)", path, flags=re.S)
            if m and not re.search(r"\[\d+\]$", m.group(1)):
                hit = find_cell_by_label(doc, m.group(1), m.group(2))
                if hit["count"] == 1:
                    fields[key] = displayed(hit["matches"][0]["target_cell"]["text"])
        found: dict[str, list[dict[str, str]]] = {}
        missing: list[str] = []
        for roster, rspec in forms[name].get("명단", {}).items():
            header = rspec["머리"]
            hit = _find_roster_table(doc, header)
            if hit is None:
                missing.append(roster)
                continue
            table, head_row, cols = hit
            people = []
            # 읽는 동안 표의 구조는 변하지 않는다. 각 칸마다 전체 격자를 다시 만들지 않는다.
            grid = table.cell_map
            for r in range(head_row + 1, table.row_count):
                row = {
                    h: displayed(grid[r][c].cell.text) if grid[r][c].is_anchor else ""
                    for h, c in zip(header, cols)
                }
                if preserve_blank_rows or any(row.values()):
                    people.append(row)
            found[roster] = people
    return {"ok": not missing, "서식": name, "명단": found, "칸": fields,
            **({"까닭": "머리 행을 찾지 못함", "못찾은명단": missing} if missing else {})}


def _cut_indices(data: Path | bytes) -> set[int]:
    """본문 표 순서는 행·열 편집으로 바뀌지 않는다. 복사본에서만 전체 수리를 시험한다."""
    with HwpxDocument.open(data) as probe:
        cut = [t.element for t in probe.tables.fix_page_overflow()]
        return {i for i, t in enumerate(probe.tables.all) if any(t.element is e for e in cut)}


def _flow_new_tables(doc: HwpxDocument, original: set[int] | None) -> tuple[int, bool]:
    """보정한 표 수와 구버전 저장 영수증에서 빠질 수 있는 기존 넘침 여부를 준다."""
    fix = doc.tables.fix_page_overflow
    if original is None:
        return len(fix(scope="edited")), False
    tables = doc.tables.all
    if not original:
        return len(fix()), False
    current = _cut_indices(doc.to_bytes())
    added = current - original
    for index in added:
        table = tables[index]
        if table.treat_as_char:
            table.treat_as_char = False
        if table.page_split != "CELL":
            table.page_split = "CELL"
    return len(added), bool(current & original)


def _is_gray(color: str | None) -> bool:
    """옅은 회색 글자인가 — 서식이 쓰는 법을 적는 안내 글 색이다. 검정에 가까운 회색과 빨강·파랑은 서식의 뜻으로 보고 둔다."""
    m = re.fullmatch(r"#([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})", color or "")
    if m is None:
        return False
    rgb = [int(x, 16) for x in m.groups()]
    return max(rgb) - min(rgb) <= 0x10 and min(rgb) >= 0x60


def _blacken(doc: HwpxDocument, cell: Any) -> None:
    """채운 칸의 옅은 회색 글을 검정으로 — 값은 그 칸 첫 글 조각의 모양을 물려받는데, 그 조각이 회색 안내 글이나 빈칸이면
    선생님이 쓴 값까지 회색으로 찍힌다. 색만 바꾸고 글꼴·크기는 그대로 둔다."""
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            style = doc.styles.char_property(run.char_pr_id_ref) if run.text.strip() else None
            if style is not None and _is_gray(style.attributes.get("textColor")):
                run.char_pr_id_ref = doc.styles.ensure_run(base_char_pr_id_ref=run.char_pr_id_ref, color="#000000")


def fill(data: dict[str, Any], kit_dir: str | Path, output: str | Path) -> dict[str, Any]:
    """채울 값(data)으로 킷의 서식 하나를 채워 output(.hwpx)에 쓴다.

    data = {"서식": "사안접수보고서", "값": {"사안번호": "...", "성명 > right": "..."}, "명단": {"관련학생": [{...}]}}
    값의 열쇠는 킷의 표준 칸 이름, 이름표 길(' > ' 포함), {{자리표시}} 이름 중 하나다. 빈 값은 쓰지 않고 빈칸으로 보고한다.
    """
    kit_dir = Path(kit_dir)
    kit = load_kit(kit_dir)
    forms = kit.get("서식", {})
    name = data.get("서식") or (next(iter(forms)) if len(forms) == 1 else None)
    if name not in forms:
        return {"ok": False, "까닭": "서식 이름을 모름", "서식": name, "있는서식": list(forms)}
    spec = forms[name]
    if not spec.get("파일"):
        return need_form(kit_dir, name)
    doc = open_form(kit_dir / spec["파일"])
    values: dict[str, Any] = {k: ("" if v is None else str(v)) for k, v in (data.get("값") or {}).items()}
    fields: dict[str, str] = spec.get("칸", {})
    holders = set(inspect_mail_merge_placeholders(doc)["keys"])
    rules: list[dict[str, Any]] = kit.get("따라채움", [])
    takes = set(inputs(rules))  # 따라 채우기가 읽는 값(학교급·학교명) — 이 서식에 그 자리가 없어도 받는다

    paths: dict[str, str] = {}
    path_names: dict[str, str] = {}
    filled: list[str] = []
    blank: list[str] = []
    failed: list[dict[str, Any]] = []
    for key, value in values.items():
        if key in holders:
            continue
        path = fields.get(key) or (key if ">" in key else None)
        if path is None and key in takes:
            continue
        if path is None:
            failed.append({"칸": key, "까닭": "서식에 없는 칸"})
            continue
        if not value.strip():
            blank.append(key)
            continue
        paths[path] = value
        path_names[path] = key
    result = fill_by_path(doc, paths) if paths else {"applied": [], "failed": []}
    tables = doc.tables.with_nested if result["applied"] else ()  # 채우기 답의 table_index와 같은 차례
    for item in result["applied"]:
        _blacken(doc, tables[item["table_index"]].cell_map[item["row"]][item["col"]].cell)
        filled.append(path_names.get(item["path"], item["path"]))
    for item in result["failed"]:
        failed.append({"칸": path_names.get(item["path"], item["path"]), "까닭": item["reason"]})
    blank += [k for k in fields if k not in values]

    defaults: dict[str, str] = spec.get("기본값", {})  # 빈 값이면 서식에 원래 적힌 글(□, 'OO고등학교')을 되살린다
    made = derive(rules, values, defaults)  # 빈 자리를 학교명·학교급에 맞춰(학교장 → 가 나 초 등 학 교 장)
    derived: dict[str, str] = {}
    plain = doc.text.plain()
    for key in sorted(holders):
        value = _drop_repeat(values.get(key, ""), _line_above(plain, key))
        if not value.strip() and key in made:
            value = derived[key] = made[key]
        shown = value if value.strip() else defaults.get(key, value)
        doc.text.replace("{{" + key + "}}", shown, everywhere=True)
        done = value.strip() and not (key in derived and re.search(r"○|OO", value))  # ○○초등학교는 아직 빈칸
        (filled if done else blank).append(key)

    rosters: dict[str, Any] = {}
    for roster, people in (data.get("명단") or {}).items():
        rspec = spec.get("명단", {}).get(roster)
        if rspec is None:
            failed.append({"칸": roster, "까닭": "서식에 없는 명단"})
            continue
        people = list(people)
        known = {_norm(h) for h in rspec["머리"]}
        unknown = sorted({k for p in people for k in p if _norm(k) not in known})
        for key in unknown:  # 열 이름이 틀리면 조용히 버리지 않고 알린다
            failed.append({"칸": f"{roster}의 '{key}'", "까닭": f"명단에 없는 열(있는 열: {', '.join(rspec['머리'])})"})
        rosters[roster] = _fill_roster(doc, rspec["머리"], people)
        if not rosters[roster]["ok"]:
            failed.append({"칸": roster, "까닭": rosters[roster]["까닭"]})
    for roster in spec.get("명단", {}):
        if roster not in rosters:
            blank.append(roster)

    # 서식 표는 대개 '글자처럼 취급'이라 한/글이 쪽에서 나누지 않고 아래를 잘라 버린다(명단이 길면 뒷사람이 인쇄되지 않음).
    original = None
    if "scope" not in inspect.signature(doc.tables.fix_page_overflow).parameters:
        original = _cut_indices(kit_dir / spec["파일"]) if doc.tables.all else set()
    flowed, still_cut = _flow_new_tables(doc, original)
    notices = []
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    receipt = doc.save(out)
    if still_cut or any("table-taller-than-page" in note for note in receipt.notices):
        notices.append("원래부터 쪽을 넘는 표의 배치를 유지했습니다. 마지막 행을 확인해 주세요.")
    return {"ok": not failed, **({"경고": notices} if notices else {}), "서식": name, "output": str(out), "채움": filled, "빈칸": blank,
            "실패": failed, "따라채움": derived, "명단": rosters, "쪽넘김표": flowed, "visualComplete": None}


from .merge import merge as merge  # noqa: E402 — 명단 일괄(상장·임명장): 한 사람 한 장
