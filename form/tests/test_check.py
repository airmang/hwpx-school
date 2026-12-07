"""짝짓기 점검 — 이름표가 견본과 다른 '다른 교육청' 합성 서식을 그 자리에서 만들어 등록·점검한다.

서식 파일은 저장소에 두지 않는다(테스트가 python-hwpx 기본 템플릿에서 tmp에 만든다).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from hwpx.document import HwpxDocument

from form_kit import register
from form_kit.__main__ import main
from form_kit.check import check

KIT = Path(__file__).resolve().parent / "fixtures" / "kits" / "학교폭력합성"  # 엔진 시험용 합성


def _다른교육청_접수보고서(path: Path) -> Path:
    """견본과 이름표가 다른 합성 서식 — 띄어쓰기·쌍점·다른 낱말·서식에만 있는 칸."""
    doc = HwpxDocument.new(seed=0, now=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc))
    doc.add_paragraph("학교폭력 사안 접수 보고")
    t = doc.add_table(5, 2)
    for r, label in enumerate(["사안 번호", "신고 접수 일시", "접수자:", "발생 장소", "학교장 확인"]):
        t.set_cell_text(r, 0, label)
    roster = doc.add_table(3, 3)
    for c, h in enumerate(["구분", "학년반", "성명"]):
        roster.set_cell_text(0, c, h)
    box = doc.add_table(2, 1)
    box.set_cell_text(0, 0, "사안 개요")
    doc.save(path)
    return path


def _registered(tmp_path: Path) -> Path:
    kit = tmp_path / "가상교육청-학교폭력"
    register(_다른교육청_접수보고서(tmp_path / "접수.hwpx"), kit, "사안접수보고서")
    return kit


def _write_fields(kit: Path, fields: dict, rosters: dict | None = None) -> None:
    data = json.loads((kit / "kit.json").read_text(encoding="utf-8"))
    data["서식"]["사안접수보고서"]["칸"] = fields
    if rosters is not None:
        data["서식"]["사안접수보고서"]["명단"] = rosters
    (kit / "kit.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_freshly_registered_kit_is_not_mapped_yet_and_gets_proposals(tmp_path):
    kit = _registered(tmp_path)
    out = check(kit, KIT)
    assert not out["ok"]
    form = out["서식"][0]
    assert form["실패"] == [{"칸": "(전체)", "까닭": "아직 짝짓지 않음"}]
    # 이름표가 빈칸·쌍점만 다르면 제안한다. 낱말이 다르면(신고 접수 일시) 스킬이 판단한다.
    assert form["제안"]["사안번호"] == "사안 번호 > right"
    assert form["제안"]["접수자"] == "접수자: > right"
    assert form["제안"]["사안개요"] == "사안 개요 > down"
    assert "접수일시" not in form["제안"]
    assert "전담기구심의결과보고서" in out["표준에만있는서식"]


def test_good_mapping_passes_and_leaves_sample(tmp_path):
    kit = _registered(tmp_path)
    _write_fields(kit, {"사안번호": "사안 번호 > right", "접수일시": "신고 접수 일시 > right",
                        "접수자": "접수자: > right", "발생장소": "발생 장소 > right",
                        "사안개요": "사안 개요 > down", "학교장확인": "학교장 확인 > right"},
                  {"관련학생": {"머리": ["구분", "학년반", "성명"]}})
    out = check(kit, KIT, tmp_path / "견본")
    form = out["서식"][0]
    assert out["ok"], form
    assert form["안짝지은빈칸"] == [] and form["빈칸목록밖"] == []
    assert form["표준에없는이름"] == ["학교장확인"]
    assert "보호자통보" in form["표준에서빠짐"]
    text = HwpxDocument.open(form["견본"]).text.plain()
    assert "[사안번호]" in text and "[성명]" in text


def test_wrong_path_fails_and_unmapped_blank_is_listed(tmp_path):
    kit = _registered(tmp_path)
    _write_fields(kit, {"사안번호": "사안번호 > right", "접수일시": "접수 일시 > right"})
    out = check(kit)
    form = out["서식"][0]
    assert not out["ok"]
    assert [f["칸"] for f in form["실패"]] == ["접수일시"]  # 사안번호는 빈칸 무시로 닿는다
    labels = {s["이름표"] for s in form["안짝지은빈칸"]}
    assert {"신고 접수 일시", "접수자:", "사안 개요", "구분"} <= labels
    assert "견본" not in form  # 견본 폴더를 안 주면 시험 채움 파일을 남기지 않는다


def test_cli_check(tmp_path, capsys):
    kit = _registered(tmp_path)
    assert main(["check", "--kit", str(kit), "--standard", str(KIT)]) == 1
    assert json.loads(capsys.readouterr().out)["서식"][0]["제안"]["사안번호"] == "사안 번호 > right"
    assert main(["check", "--kit", str(KIT)]) == 0
