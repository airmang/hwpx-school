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
            holders = slots(kit_dir / spec["파일"]).get("자리표시", [])
            forms[name] = {"칸": list(spec.get("칸", {})), "자리표시": holders,
                           "명단": {m: r["머리"] for m, r in spec.get("명단", {}).items()}}
        if forms:
            out[kit_dir.name] = {"이름": kit.get("이름", kit_dir.name), "서식": forms}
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


def make(text: str, kits: Path = KITS, out: Path = OUT) -> str:
    """JSON 글 → 채운 .hwpx. 돌려주는 값(JSON 글): {"ok", "파일": [{"이름", "경로", "알림"}], "말"}."""
    from form_kit import fill

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return json.dumps({"ok": False, "말": "Gemini 답에서 문서 내용을 읽지 못했습니다. Gemini에게 '한/글 파일용 내용을 다시 줘'라고 해 주세요."},
                          ensure_ascii=False)
    kits, out = Path(kits), Path(out)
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
        res = fill({"서식": form, "값": doc.get("값") or {}, "명단": doc.get("명단") or {}}, kits / kit, path)
        if not res.get("ok"):
            problems.append(f"{form}: 만들지 못했습니다({res.get('까닭', '까닭 모름')}).")
            continue
        notes = []
        if res.get("빈칸"):
            notes.append("비워 둔 칸: " + ", ".join(res["빈칸"]))
        if res.get("실패"):
            notes.append("서식에 없어 넣지 못한 칸: " + ", ".join(f["칸"] for f in res["실패"]))
        files.append({"이름": f"{name}.hwpx", "경로": str(path), "알림": notes})
    if not files and not problems:
        problems.append("만들 문서가 없습니다.")
    said = [f"한/글 파일 {len(files)}개를 만들었습니다."] if files else []
    return json.dumps({"ok": bool(files), "파일": files, "말": " ".join(said + problems)}, ensure_ascii=False)
