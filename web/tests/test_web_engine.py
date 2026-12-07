"""브라우저 엔진 입구(hwpx_school_web)를 PC 파이썬으로 시험한다 — 브라우저에서도 같은 코드가 돈다.

    cd form && uv run pytest -q ../web/tests
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web" / "src" / "engine"))

import hwpx_school_web as web  # noqa: E402

KITS = ROOT / "form" / "kits"
CAT = web.catalog(KITS)
FORMS = [(k, f) for k, v in CAT.items() for f in v["서식"]]


def _make(payload, tmp_path):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return json.loads(web.make(text, KITS, tmp_path))


def _texts(path: str) -> str:
    return "\n".join(HwpxDocument.open(path).text.plain().splitlines())


@pytest.mark.parametrize(("kit", "form"), FORMS, ids=[f"{k}-{f}" for k, f in FORMS])
def test_every_form_fills_in_browser_entry(kit, form, tmp_path):
    spec = CAT[kit]["서식"][form]
    values = {k: f"시험값{i}" for i, k in enumerate(spec["칸"] + spec["자리표시"])}
    people = {m: [{c: f"{c}{n}" for c in head} for n in (1, 2)] for m, head in spec["명단"].items()}
    res = _make({"hwpx-school": 1, "킷": kit, "서식": form, "값": values, "명단": people}, tmp_path)
    assert res["ok"], res
    [f] = res["파일"]
    text = _texts(f["경로"])
    for v in list(values.values())[:3]:
        assert v in text
    for rows in people.values():
        assert rows[1][next(iter(rows[1]))] in text


def test_several_documents_and_unknown_form(tmp_path):
    res = _make({"hwpx-school": 1, "문서": [
        {"킷": "학교폭력", "서식": "동의서", "파일이름": "자체해결 동의서", "값": {"동의서제목": "학교장 자체해결 동의서"}},
        {"서식": "없는서식"},
    ]}, tmp_path)
    assert res["ok"] and len(res["파일"]) == 1
    assert res["파일"][0]["이름"] == "자체해결 동의서.hwpx"
    assert "없는서식" in res["말"]


def test_kit_can_be_omitted_when_form_name_is_unique(tmp_path):
    res = _make({"hwpx-school": 1, "서식": "출장복명서", "값": {}}, tmp_path)
    assert res["ok"] and res["파일"][0]["알림"]  # 빈 칸은 알린다


def test_ambiguous_form_asks_for_kit(tmp_path):
    dup = [f for f in {f for _, f in FORMS} if sum(1 for _, g in FORMS if g == f) > 1]
    assert dup, "견본에 같은 이름 서식이 없으면 이 시험은 필요 없다"
    res = _make({"hwpx-school": 1, "서식": dup[0], "값": {}}, tmp_path)
    assert not res["ok"] and "킷" in res["말"]


def test_bad_text_gives_teacher_words(tmp_path):
    res = _make("이건 JSON이 아님", tmp_path)
    assert not res["ok"] and "Gemini" in res["말"]


def test_file_names_are_safe(tmp_path):
    res = _make({"hwpx-school": 1, "킷": "가정통신문", "서식": "가정통신문", "파일이름": '../a/b:c*?"<>|'}, tmp_path)
    p = Path(res["파일"][0]["경로"])
    assert p.parent == tmp_path and "/" not in res["파일"][0]["이름"]


def test_gemini_form_list_is_up_to_date():
    r = subprocess.run([sys.executable, str(ROOT / "web" / "gemini_skill.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


# ---------------------------------------------------------------- 우리 학교 양식 등록

def _school_form(tmp_path) -> Path:
    """견본 사안접수보고서의 이름표를 조금 바꿔 '우리 학교 양식'처럼 만든다(띄어쓰기·괄호·빗금이 다름)."""
    doc = HwpxDocument.open(KITS / "학교폭력" / "사안접수보고서.hwpx")
    for a, b in [("접수 일시", "접수일시"), ("신고자(관계)", "신고자"), ("학년반", "학년/반"), ("사안 유형", "사안유형(해당란)")]:
        doc.text.replace(a, b, everywhere=True)
    out = tmp_path / "우리학교_사안접수.hwpx"
    doc.save(out)
    return out


def test_register_school_form_guesses_places_and_fills_with_it(tmp_path):
    school, out = tmp_path / "school", tmp_path / "out"
    res = json.loads(web.register_school(str(_school_form(tmp_path)), "학교폭력", "사안접수보고서", KITS, school))
    assert res["ok"], res
    guess = {f["이름"]: f["제안"] for f in res["칸"]}
    assert guess["접수일시"] == "접수일시 > right"
    assert guess["신고자"] == "신고자 > right"
    assert guess["사안유형"] == "사안유형(해당란) > right"
    assert res["명단"]["관련학생"]["짝"]["학년반"] == "학년/반"
    assert all("칸" in o["말"] for o in res["선택지"])

    saved = json.loads(web.save_school("학교폭력", "사안접수보고서", json.dumps(
        {"칸": guess, "명단": {"관련학생": res["명단"]["관련학생"]["짝"]}}, ensure_ascii=False),
        KITS, school, tmp_path / "확인.hwpx"))
    assert saved["ok"] and not saved["실패"], saved
    assert "[접수일시]" in _texts(saved["확인용"])
    assert json.loads(web.school_list(school)) == [{"킷": "학교폭력", "서식": "사안접수보고서"}]

    made = json.loads(web.make(json.dumps({"hwpx-school": 1, "서식": "사안접수보고서", "값": {"접수일시": "2026. 12. 5. 12:40"},
                                           "명단": {"관련학생": [{"학년반": "2-1", "성명": "학생A"}]}}, ensure_ascii=False),
                               KITS, out, school))
    f = made["파일"][0]
    text = _texts(f["경로"])
    assert "학년/반" in text and "2026. 12. 5. 12:40" in text and "2-1" in text
    assert "우리 학교 양식" in f["알림"][0]

    web.remove_school("학교폭력", "사안접수보고서", school)
    assert json.loads(web.school_list(school)) == []


def test_register_rejects_non_hangul_file(tmp_path):
    bad = tmp_path / "x.hwpx"
    bad.write_bytes(b"not a zip")
    res = json.loads(web.register_school(str(bad), "학교폭력", "사안접수보고서", KITS, tmp_path / "s"))
    assert not res["ok"] and "한/글" in res["말"]


def test_place_words():
    assert web.place_words("접수 일시 > right") == "'접수 일시' 오른쪽 칸"
    assert web.place_words("성명[1] > down") == "'성명 (2번째)' 아래 칸"
