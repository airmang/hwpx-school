"""따라 채우기 — 견본 보기 글이 박아 둔 학교급(○ ○ 중 학 교 장, OO고-2026-)이 다른 학교 값과 어긋나지 않게 한다."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hwpx.document import HwpxDocument

from form_kit import fill
from form_kit.__main__ import main
from form_kit.derive import derive, inputs, school_level, short_name

KITS = Path(__file__).resolve().parents[1] / "kits"


def _text(path: Path) -> str:
    return HwpxDocument.open(str(path)).text.plain()


@pytest.mark.parametrize(("given", "want"), [("초", "초등학교"), ("초등", "초등학교"), (" 중 ", "중학교"),
                                             ("고등학교", "고등학교"), ("특수학교", "특수학교")])
def test_school_level(given, want):
    assert school_level(given) == want


@pytest.mark.parametrize(("given", "want"), [("가나초등학교", "가나초"), ("가나중학교", "가나중"),
                                             ("가나고등학교", "가나고"), ("가나특수학교", "가나특수"), ("가나", "가나")])
def test_short_name(given, want):
    assert short_name(given) == want


def test_rules_run_in_order_and_keep_given_values():
    rules = [{"자리": "학교명", "틀": "○○{학교급|학교급}"}, {"자리": "학교장", "틀": "{학교명}장", "띄움": True}]
    assert inputs(rules) == ["학교급", "학교명"]
    assert derive(rules, {"학교급": "초"}, {}) == {"학교명": "○○초등학교", "학교장": "○ ○ 초 등 학 교 장"}
    assert derive(rules, {"학교명": "가나 초등학교"}, {}) == {"학교장": "가 나 초 등 학 교 장"}
    assert derive(rules, {"학교명": "가나초등학교", "학교장": "가나초등학교장"}, {}) == {}  # 준 값은 그대로
    assert derive(rules, {"학교명": " "}, {"학교명": "○○중학교"}) == {}  # 아무 값도 없으면 견본 글이 남는다


def test_letter_principal_follows_school_name(tmp_path):
    """초등학교 이름만 주어도 끝의 학교장 줄이 '중학교장'으로 남지 않는다 — 회신란 '귀하'도 같은 학교."""
    out = fill({"서식": "가정통신문_회신서", "값": {"학교명": "가나초등학교", "제목": "현장체험학습 안내"}},
               KITS / "가정통신문", tmp_path / "o.hwpx")
    assert out["ok"] and out["따라채움"] == {"학교장": "가 나 초 등 학 교 장"} and "학교장" in out["채움"]
    text = _text(tmp_path / "o.hwpx")
    assert "가 나 초 등 학 교 장" in text and "가나초등학교장 귀하" in text and "중 학 교" not in text


def test_letter_level_only_keeps_blank_but_right_level(tmp_path):
    """학교급만 알면 ○○초등학교·○ ○ 초 등 학 교 장으로 두고 여전히 빈칸으로 알린다."""
    out = fill({"서식": "가정통신문", "값": {"학교급": "초"}}, KITS / "가정통신문", tmp_path / "o.hwpx")
    assert out["ok"] and {"학교명", "학교장"} <= set(out["빈칸"])
    text = _text(tmp_path / "o.hwpx")
    assert "○○초등학교" in text and "○ ○ 초 등 학 교 장" in text and "중학교" not in text


def test_letter_explicit_principal_wins_and_old_calls_unchanged(tmp_path):
    """하위 호환 — 학교장을 직접 주면 그대로, 아무것도 안 주면 예전처럼 견본 글이 남는다."""
    kit = KITS / "가정통신문"
    fill({"서식": "가정통신문", "값": {"학교명": "가나고등학교", "학교장": "가나고등학교장"}}, kit, tmp_path / "a.hwpx")
    assert "가나고등학교장" in _text(tmp_path / "a.hwpx") and "가 나 고" not in _text(tmp_path / "a.hwpx")
    out = fill({"서식": "가정통신문", "값": {}}, kit, tmp_path / "b.hwpx")
    assert out["따라채움"] == {} and "○ ○ 중 학 교 장" in _text(tmp_path / "b.hwpx")


def test_minutes_department_line_follows_school(tmp_path):
    """회의록 위 '○○중학교 ○○부' 줄 — 학교명·담당부서를 주면 맞추고, 하나만 주면 나머지는 ○○로 남긴다."""
    kit = KITS / "회의록"
    out = fill({"서식": "회의록", "값": {"학교명": "가나초등학교", "담당부서": "교무부"}}, kit, tmp_path / "a.hwpx")
    assert out["ok"] and out["따라채움"] == {"부서": "가나초등학교 교무부"}
    assert "가나초등학교 교무부" in _text(tmp_path / "a.hwpx")
    out = fill({"서식": "회의록", "값": {"담당부서": "교무부"}}, kit, tmp_path / "b.hwpx")
    assert out["ok"] and out["따라채움"] == {"부서": "○○학교 교무부"} and "부서" in out["빈칸"]
    out = fill({"서식": "회의록", "값": {"학교급": "고"}}, kit, tmp_path / "c.hwpx")
    assert "○○고등학교 ○○부" in _text(tmp_path / "c.hwpx")


@pytest.mark.parametrize("form", ["사안접수보고서", "전담기구심의결과보고서", "자체해결결과보고서", "자체해결동의서", "종결동의서"])
def test_violence_case_number_prefix_follows_school(form, tmp_path):
    """학교폭력 서류의 사안번호 앞머리(OO고-)·학교명(OO고등학교)이 초·중학교에서 고등학교로 남지 않는다."""
    out = fill({"서식": form, "값": {"학교명": "가나중학교"}}, KITS / "학교폭력", tmp_path / "o.hwpx")
    assert out["ok"], out["실패"]
    text = _text(tmp_path / "o.hwpx")
    assert "OO고" not in text and "가나중-20" in text


def test_kit_info_lists_derive_inputs(capsys):
    """칸 이름 안내에 따라 채우기가 읽는 이름(학교급)이 나온다 — AI가 학교급을 넘길 수 있게."""
    assert main(["kit", "--kit", str(KITS / "가정통신문")]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["따라채움이름"] == ["학교급", "학교명"]
