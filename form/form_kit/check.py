"""짝짓기 점검 — 등록한 교육청·학교 서식의 kit.json(칸 이름 → 길)이 서식과 맞는지 본다.

교육청마다 학교폭력 사안 서식의 이름표·칸 배치가 조금씩 다르다. 등록(`register`) 뒤 에이전트가 빈칸 목록을 보고
`kit.json`의 "칸"·"명단"을 쓰는데, 그 짝짓기가 맞는지 한 번에 본다:

- 시험 채움: 모든 칸에 `[칸 이름]`을 넣어 채워 본다 — 길이 칸에 닿지 않으면 `실패`.
  `견본폴더`를 주면 그 파일을 남겨 선생님이 열어 "칸마다 이름이 맞게 들어갔나요?" 하나만 확인한다.
- 안 짝지은 빈칸: 서식의 빈칸 중 어느 칸 이름에도, 어느 명단에도 안 걸린 것.
- 빈칸 목록 밖의 길: 이름표 옆 칸이 이미 글을 담고 있을 수 있다(예/아니오 칸이면 괜찮다) — 주의만.
- 표준 대조(`표준` 킷을 주면): 같은 이름의 서식끼리 표준 칸 이름 중 빠진 것·표준에 없는 이름, 그리고
  이름표가 같은(빈칸·쌍점 무시) 빈칸이 있으면 짝짓기 `제안`.

읽기만 한다 — 킷과 서식은 고치지 않는다. 판단(제안을 받아들일지)은 스킬이 한다(AGENTS.md 헌법 2).
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

from . import _norm, fill, load_kit, slots


def _label_of(path: str) -> str:
    """'접수 일시[2] > right > down' → '접수일시' (비교용)."""
    head = re.split(r"(?<!\\)>", path, maxsplit=1)[0]
    return _norm(re.sub(r"\[\d+\]\s*$", "", head.strip()).replace("\\>", ">"))


def _path_key(path: str) -> str:
    return re.sub(r"\s+", "", path)


def check_form(kit_dir: Path, name: str, spec: dict[str, Any], sample: Path,
               standard: dict[str, Any] | None) -> dict[str, Any]:
    form_file = kit_dir / spec.get("파일", "")
    if not form_file.exists():
        return {"서식": name, "ok": False, "실패": [{"칸": "(서식 파일)", "까닭": "서식 파일이 없음"}]}
    found = slots(form_file)
    fields: dict[str, str] = spec.get("칸", {})
    rosters: dict[str, Any] = spec.get("명단", {})
    holders: list[str] = found["자리표시"]

    values = {k: f"[{k}]" for k in [*fields, *holders]}
    people = {m: [{h: f"[{h}]" for h in r.get("머리", [])}] for m, r in rosters.items()}
    out = fill({"서식": name, "값": values, "명단": people}, kit_dir, sample)

    mapped = {_path_key(p) for p in fields.values()}
    roster_heads = {_norm(h) for r in rosters.values() for h in r.get("머리", [])}
    slot_paths = {_path_key(s["길"]) for s in found["빈칸"]}
    unmapped = [s for s in found["빈칸"]
                if _path_key(s["길"]) not in mapped and _norm(s["이름표"]) not in roster_heads]
    outside = [k for k, p in fields.items() if _path_key(p) not in slot_paths]

    result: dict[str, Any] = {
        "서식": name, "ok": out["ok"] and bool(fields or rosters or holders),
        "칸수": len(fields), "명단": list(rosters), "자리표시": holders,
        "실패": out["실패"],
        "안짝지은빈칸": [{"이름표": s["이름표"], "길": s["길"]} for s in unmapped],
        "빈칸목록밖": outside,
        "견본": str(sample),
    }
    if not (fields or rosters or holders):
        result["실패"] = [{"칸": "(전체)", "까닭": "아직 짝짓지 않음"}]

    std = (standard or {}).get("서식", {}).get(name)
    if std is not None:
        std_fields: dict[str, str] = std.get("칸", {})
        std_names = set(std_fields) | set(std.get("명단", {}))
        mine = set(fields) | set(rosters) | set(holders)
        missing = [k for k in [*std_fields, *std.get("명단", {})] if k not in mine]
        result["표준에서빠짐"] = missing
        result["표준에없는이름"] = [k for k in [*fields, *rosters] if k not in std_names]
        by_label: dict[str, list[str]] = {}
        for s in unmapped:
            by_label.setdefault(_norm(s["이름표"]), []).append(s["길"])
        proposals = {}
        for k in missing:
            if k not in std_fields:
                continue
            want = {_label_of(std_fields[k]), _norm(k)}
            hits = [p for lab in want for p in by_label.get(lab, [])]
            if len(hits) == 1:
                proposals[k] = hits[0]
        result["제안"] = proposals
    return result


def check(kit_dir: str | Path, standard: str | Path | None = None,
          sample_dir: str | Path | None = None) -> dict[str, Any]:
    """킷의 모든 서식을 점검한다. sample_dir를 주면 시험 채움 파일(<서식>.시험채움.hwpx)을 남긴다."""
    kit_dir = Path(kit_dir)
    kit = load_kit(kit_dir)
    std = load_kit(standard) if standard else None
    forms = kit.get("서식", {})
    if not forms:
        return {"ok": False, "까닭": "등록된 서식이 없음", "킷": str(kit_dir)}
    tmp = None
    if sample_dir is None:
        tmp = tempfile.TemporaryDirectory()
        sample_dir = tmp.name
    sample_dir = Path(sample_dir)
    sample_dir.mkdir(parents=True, exist_ok=True)
    try:
        report = [check_form(kit_dir, n, s, sample_dir / f"{n}.시험채움.hwpx", std) for n, s in forms.items()]
    finally:
        if tmp is not None:
            tmp.cleanup()
    if tmp is not None:
        for r in report:
            r.pop("견본", None)
    out: dict[str, Any] = {"ok": all(r["ok"] for r in report), "킷": str(kit_dir), "서식": report}
    if std is not None:
        out["표준에만있는서식"] = [n for n in std.get("서식", {}) if n not in forms]
    return out
