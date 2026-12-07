"""브라우저(Pyodide)에서 도는 hwpx-school 입구.

Gemini 스킬이 답 끝에 붙이는 JSON 한 덩어리를 받아 form_kit으로 서식을 채운다.

    {"hwpx-school": 1, "킷": "가정통신문", "서식": "가정통신문", "파일이름": "체험학습 안내",
     "값": {"제목": "...", "발행일": "2026. 12. 7."}, "명단": {...}}

여러 문서는 {"hwpx-school": 1, "문서": [{...}, {...}]}. 결과와 오류는 선생님 말로 돌려준다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

KITS = Path("/hwpx-school/kits")
OUT = Path("/hwpx-school/out")
SCHOOL = Path("/hwpx-school/school")  # 선생님이 등록한 우리 학교 양식(브라우저에 저장했다가 켤 때 다시 넣는다)
WEB_FILE = "web.json"  # 표준 명단 열 이름 → 우리 학교 표의 머리 이름
MARK = "hwpx-school"


_CACHE: dict[str, dict[str, Any]] = {}


def catalog(kits: Path = KITS) -> dict[str, dict[str, Any]]:
    """킷 → 서식 → 칸·명단 머리. Gemini 스킬 목록과 확장의 점검에 쓴다."""
    key = str(kits)
    if key not in _CACHE:
        _CACHE[key] = _catalog(Path(kits))
    return _CACHE[key]


def _catalog(kits: Path) -> dict[str, dict[str, Any]]:
    from form_kit import load_kit, slots

    out: dict[str, dict[str, Any]] = {}
    for kit_dir in sorted(p for p in kits.iterdir() if p.is_dir() and (p / "kit.json").exists()):
        kit = load_kit(kit_dir)
        forms = {}
        for name, spec in kit.get("서식", {}).items():
            if "일괄" in spec:  # 명단 일괄(상장·이름표)은 아직 브라우저에서 하지 않는다
                continue
            # 견본 없는 킷(학교마다 양식이 다름)은 칸 이름만 알리고, 파일은 학교 양식을 등록해야 만든다
            holders = slots(kit_dir / spec["파일"]).get("자리표시", []) if spec.get("파일") else []
            forms[name] = {"칸": list(spec.get("칸", {})), "자리표시": holders, "견본없음": not spec.get("파일"),
                           "명단": {m: r["머리"] for m, r in spec.get("명단", {}).items()}}
        if forms:
            out[kit_dir.name] = {"이름": kit.get("이름", kit_dir.name), "서식": forms,
                                 "견본없음": all(f["견본없음"] for f in forms.values())}
    return out


def _docs(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    if isinstance(data, dict) and isinstance(data.get("문서"), list):
        return [d for d in data["문서"] if isinstance(d, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _find_kit(doc: dict[str, Any], cat: dict[str, Any]) -> tuple[str | None, str | None]:
    kit, form = doc.get("킷"), doc.get("서식")
    if kit in cat and form in cat[kit]["서식"]:
        return kit, None
    if kit in cat and not form and len(cat[kit]["서식"]) == 1:
        return kit, None
    hits = [k for k, v in cat.items() if form in v["서식"]]
    if len(hits) == 1:
        return hits[0], None
    if hits:
        return None, f"'{form}' 서식이 여러 묶음({', '.join(hits)})에 있습니다. 어느 것인지 '킷'을 적어 주세요."
    return None, f"'{form or '(이름 없음)'}' 서식을 찾지 못했습니다."


def _safe_name(text: str) -> str:
    text = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", text).strip().strip(".")
    return (text or "문서")[:60]


def make(text: str, kits: Path = KITS, out: Path = OUT, school: Path = SCHOOL) -> str:
    """JSON 글 → 채운 .hwpx. 돌려주는 값(JSON 글): {"ok", "파일": [{"이름", "경로", "알림"}], "말"}."""
    from form_kit import fill

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return json.dumps({"ok": False, "말": "Gemini 답에서 문서 내용을 읽지 못했습니다. Gemini에게 '한/글 파일용 내용을 다시 줘'라고 해 주세요."},
                          ensure_ascii=False)
    kits, out, school = Path(kits), Path(out), Path(school)
    cat = catalog(kits)
    out.mkdir(parents=True, exist_ok=True)
    files, problems = [], []
    for i, doc in enumerate(_docs(data), 1):
        kit, why = _find_kit(doc, cat)
        if not kit:
            problems.append(why)
            continue
        form = doc.get("서식") or next(iter(cat[kit]["서식"]))
        name = _safe_name(str(doc.get("파일이름") or form))
        path = out / f"{i:02d}_{name}.hwpx"
        kit_dir, people, ours = kits / kit, doc.get("명단") or {}, _school_form(school, kit, form)
        if ours:
            kit_dir, people = school / kit, _translate_rosters(people, ours)
        elif cat[kit]["서식"][form]["견본없음"]:
            problems.append(f"{form}: 학교마다 양식이 달라 견본이 없습니다. 아래 '우리 학교 양식으로 받기'에서 "
                            "학교 빈 양식을 한 번 등록하면 그 양식으로 만들어 드립니다.")
            continue
        res = fill({"서식": form, "값": doc.get("값") or {}, "명단": people}, kit_dir, path)
        if not path.exists():
            problems.append(f"{form}: 만들지 못했습니다({res.get('까닭', '까닭 모름')}).")
            continue
        notes = ["우리 학교 양식으로 만들었습니다."] if ours else []
        if res.get("빈칸"):
            notes.append("비워 둔 칸: " + ", ".join(res["빈칸"]))
        if res.get("실패"):
            notes.append("서식에 없어 넣지 못한 칸: " + ", ".join(f["칸"] for f in res["실패"]))
        files.append({"이름": f"{name}.hwpx", "경로": str(path), "알림": notes})
    if not files and not problems:
        problems.append("만들 문서가 없습니다.")
    said = [f"한/글 파일 {len(files)}개를 만들었습니다."] if files else []
    return json.dumps({"ok": bool(files), "파일": files, "말": " ".join(said + problems)}, ensure_ascii=False)


# ---------------------------------------------------------------- 우리 학교 양식 등록
# 선생님이 빈 양식을 올리면: 표준 칸 이름마다 그 양식의 어느 칸인지 짐작(제안)하고, 선생님이 고르면 저장한다.
# Gemini는 계속 표준 칸 이름으로 쓰고, 파일을 만들 때 우리 학교 양식이 있으면 그것으로 채운다.


def _school_form(school: Path, kit: str, form: str) -> dict[str, Any] | None:
    from form_kit import load_kit

    kit_dir = Path(school) / kit
    if not (kit_dir / "kit.json").exists():
        return None
    spec = load_kit(kit_dir).get("서식", {}).get(form)
    if not spec or not (kit_dir / spec.get("파일", "")).exists():
        return None
    web = kit_dir / WEB_FILE
    extra = json.loads(web.read_text(encoding="utf-8")).get(form, {}) if web.exists() else {}
    return {**spec, "열짝": extra.get("열짝", {})}


def _translate_rosters(people: dict[str, Any], ours: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for roster, rows in people.items():
        pairs = ours.get("열짝", {}).get(roster)
        if not pairs or not isinstance(rows, list):
            out[roster] = rows
            continue
        out[roster] = [{pairs[k]: v for k, v in row.items() if k in pairs} for row in rows if isinstance(row, dict)]
    return out


def _bare(text: str) -> str:
    from form_kit import _norm

    return _norm(re.sub(r"[(（][^)）]*[)）]", "", text or "")).replace("/", "").replace("·", "")


def _score(want: list[str], label: str) -> int:
    from form_kit import _norm

    got, bare = _norm(label), _bare(label)
    best = 0
    for w in want:
        if not w:
            continue
        if _norm(w) == got:
            best = max(best, 3)
        elif _bare(w) == bare:
            best = max(best, 2)
        elif len(_bare(w)) >= 2 and len(bare) >= 2 and (_bare(w) in bare or bare in _bare(w)):
            best = max(best, 1)
    return best


def _aliases() -> dict[str, list[str]]:
    f = Path(__file__).with_name("다른이름.json")
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _label_of_path(path: str) -> str:
    return re.split(r"(?<!\\)>", path, maxsplit=1)[0].strip()


def place_words(path: str) -> str:
    """'접수 일시 > right' → "'접수 일시' 오른쪽 칸" — 선생님께 보이는 말."""
    parts = [p.strip() for p in re.split(r"(?<!\\)>", path)]
    label = re.sub(r"\[(\d+)\]$", lambda m: f" ({int(m.group(1)) + 1}번째)", parts[0])
    dirs = {"right": "오른쪽", "down": "아래", "left": "왼쪽", "up": "위"}
    where = " ".join(dirs.get(p, p) for p in parts[1:])
    return f"'{label}' {where} 칸".replace("  ", " ")


def _roster_rows(doc) -> list[list[str]]:
    rows = []
    for table in doc.tables.with_nested:
        for row in table.cell_map:
            texts = [pos.cell.text.strip() for pos in row if pos.is_anchor]
            if sum(1 for t in texts if t) >= 2:
                rows.append(texts)
    return rows


def _match_roster(heads: list[str], rows: list[list[str]], alias: dict[str, list[str]] | None = None) -> dict[str, str]:
    """표준 머리 이름마다 우리 학교 표의 머리 칸 — 가장 많이 맞는 행 하나에서."""
    best: dict[str, str] = {}
    for row in rows:
        pairs: dict[str, str] = {}
        used: set[str] = set()
        for h in heads:
            scored = sorted(((_score([h, *(alias or {}).get(h, [])], t), t) for t in row if t and t not in used), reverse=True)
            if scored and scored[0][0] > 0:
                pairs[h] = scored[0][1]
                used.add(scored[0][1])
        if len(pairs) > len(best):
            best = pairs
    return best if len(best) >= max(2, (len(heads) + 1) // 2) else {}


def register_school(src: str, kit: str, form: str, kits: Path = KITS, school: Path = SCHOOL) -> str:
    """빈 양식(.hwp/.hwpx)을 우리 학교 양식으로 넣고, 표준 칸마다 짐작한 자리를 돌려준다(아직 짝짓기는 저장하지 않음)."""
    from form_kit import load_kit, open_form, register, slots

    kits, school = Path(kits), Path(school)
    std_kit = load_kit(kits / kit) if (kits / kit / "kit.json").exists() else {}
    std = std_kit.get("서식", {}).get(form)
    if std is None:
        return json.dumps({"ok": False, "말": "어떤 문서의 양식인지 고르지 않았습니다."}, ensure_ascii=False)
    try:
        reg = register(src, school / kit, form)
    except Exception:  # 한/글 파일이 아니거나 망가진 파일
        return json.dumps({"ok": False, "말": "이 파일을 한/글 양식으로 읽지 못했습니다. 한/글(.hwp, .hwpx) 빈 양식 파일인지 확인해 주세요."},
                          ensure_ascii=False)
    doc = open_form(reg["파일"])
    found = slots(doc)
    rows = _roster_rows(doc)
    rosters = {}
    head_labels: set[str] = set()
    alias = _aliases()
    for roster, rspec in std.get("명단", {}).items():
        pairs = _match_roster(rspec["머리"], rows, alias)
        head_labels |= set(pairs.values())
        rosters[roster] = {"짝": pairs, "못찾은열": [h for h in rspec["머리"] if h not in pairs]}
    from form_kit import _norm

    heads_norm = {_norm(h) for h in head_labels}
    options = [{"길": b["길"], "말": place_words(b["길"])} for b in found["빈칸"] if _norm(b["이름표"]) not in heads_norm]
    holders = set(found["자리표시"])
    fields = []
    taken: set[str] = set()
    std_fields: dict[str, str] = std.get("칸", {})
    std_holders = [h for h in (slots(kits / kit / std["파일"])["자리표시"] if std.get("파일") else [])
                   if h not in std_fields]
    for name in [*std_fields, *std_holders]:
        if name in holders:
            fields.append({"이름": name, "제안": "{{" + name + "}}", "자리표시": True})
            continue
        want = [name, _label_of_path(std_fields.get(name, "")), *alias.get(name, [])]
        scored = [(_score(want, _label_of_path(o["길"])), o["길"]) for o in options if o["길"] not in taken]
        top = max((sc for sc, _ in scored), default=0)
        pick = next(p for sc, p in scored if sc == top) if top > 0 else None  # 같은 점수면 앞(위쪽) 칸
        if pick:
            taken.add(pick)
        fields.append({"이름": name, "제안": pick})
    return json.dumps({"ok": True, "킷": kit, "서식": form, "칸": fields, "선택지": options, "명단": rosters,
                       "말": f"양식을 읽었습니다. 칸 {sum(1 for f in fields if f['제안'])}/{len(fields)}개의 자리를 짐작했습니다."},
                      ensure_ascii=False)


def save_school(kit: str, form: str, choice_text: str, kits: Path = KITS, school: Path = SCHOOL,
                sample: Path | None = None) -> str:
    """선생님이 고른 짝짓기를 저장하고, 칸마다 [칸 이름]을 넣은 확인용 파일을 만든다.

    choice_text = {"칸": {표준 이름: 길 또는 ""}, "명단": {명단: {표준 열: 우리 표 머리}}}
    """
    from form_kit import fill, load_kit, _save_kit

    kits, school = Path(kits), Path(school)
    choice = json.loads(choice_text)
    kit_dir = school / kit
    mine = load_kit(kit_dir)
    spec = mine.get("서식", {}).get(form)
    std = load_kit(kits / kit)["서식"][form]
    if spec is None:
        return json.dumps({"ok": False, "말": "먼저 양식 파일을 올려 주세요."}, ensure_ascii=False)
    spec["칸"] = {k: v for k, v in (choice.get("칸") or {}).items() if v and not v.startswith("{{")}
    pairs_all = {}
    spec["명단"] = {}
    for roster, pairs in (choice.get("명단") or {}).items():
        pairs = {k: v for k, v in pairs.items() if v and k in std.get("명단", {}).get(roster, {}).get("머리", [])}
        if pairs:
            spec["명단"][roster] = {"머리": list(pairs.values())}
            pairs_all[roster] = pairs
    _save_kit(kit_dir, mine)
    web = kit_dir / WEB_FILE
    extra = json.loads(web.read_text(encoding="utf-8")) if web.exists() else {}
    extra[form] = {"열짝": pairs_all}
    web.write_text(json.dumps(extra, ensure_ascii=False, indent=2), encoding="utf-8")
    sample = Path(sample or OUT / f"확인용_{_safe_name(form)}.hwpx")
    values = {k: f"[{k}]" for k in (choice.get("칸") or {}) if (choice["칸"][k] or "")}
    people = {r: [{h: f"[{h}]" for h in p}] for r, p in pairs_all.items()}
    sample.parent.mkdir(parents=True, exist_ok=True)
    res = fill({"서식": form, "값": values, "명단": _translate_rosters(people, {"열짝": pairs_all})}, kit_dir, sample)
    return json.dumps({"ok": sample.exists(), "확인용": str(sample), "실패": res.get("실패", []),
                       "말": "저장했습니다. 확인용 파일을 한/글로 열어 [칸 이름]이 제자리에 들어갔는지 봐 주세요."},
                      ensure_ascii=False)


def remove_school(kit: str, form: str, school: Path = SCHOOL) -> str:
    from form_kit import load_kit, _save_kit

    kit_dir = Path(school) / kit
    if (kit_dir / "kit.json").exists():
        mine = load_kit(kit_dir)
        spec = mine.get("서식", {}).pop(form, None)
        _save_kit(kit_dir, mine)
        for f in [spec and spec.get("파일"), f"{form}.빈칸.json"]:
            if f and (kit_dir / f).exists():
                (kit_dir / f).unlink()
    return json.dumps({"ok": True}, ensure_ascii=False)


def school_list(school: Path = SCHOOL) -> str:
    from form_kit import load_kit

    out = []
    for kit_dir in sorted(p for p in Path(school).glob("*") if (p / "kit.json").exists()):
        for form, spec in load_kit(kit_dir).get("서식", {}).items():
            if spec.get("칸") or spec.get("명단"):
                out.append({"킷": kit_dir.name, "서식": form})
    return json.dumps(out, ensure_ascii=False)
