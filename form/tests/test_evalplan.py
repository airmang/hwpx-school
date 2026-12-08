"""평가 계획서 잇기 — 엔진(python-hwpx-automation evalplan)은 바꿔 끼우고, 이 모듈이 하는 일만 본다:
글 칸의 **굵게** 걷기, 못 채운 곳 모으기, 계획 글을 못 읽으면 멈추기. 실제 양식 채움은 학교 양식이 있는 선생님 PC에서 확인한다."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from form_kit import evalplan
from form_kit.__main__ import main

PLAN = """# 2027학년도 1학기 2학년 「정보」 교수학습운영 및 평가계획 (검토용)

> **담당교사: 김교사**

## Ⅰ. 교수학습 운영 계획

| 월 | 주 | 단원 | 성취기준 | 수업 | 평가 |
|---|---|---|---|---|---|
| 3 | 1 | 자료 | [9정01-01] | 강의 | 관찰 |

## Ⅱ. 평가 계획

### 1. 평가의 목적
가. 학생이 **스스로** 배우도록 돕는다.

### 4. 성취기준과 성취수준
**가. 성취기준**

| 성취기준 | A | B | C |
|---|---|---|---|
| [9정01-01] 자료를 모은다 | 잘 | 보통 | 조금 |
"""


@pytest.fixture
def fake_engine(monkeypatch, tmp_path):
    seen = {}

    def fill(blank, content, *, output=None, phase="structural"):
        seen["content"], seen["phase"] = content, phase
        Path(output).write_bytes(b"PK-filled")
        return {"ok": True, "content_report": {
            "schedule": {"rows": 1, "skipped": []}, "achievement": {"n": 1, "skipped": ["r3: 칸 없음"]},
            "rubrics": {"filled": 0, "skipped": []}, "ratio": {"rows_filled": 0, "skipped": []},
            "sections": {"filled": 1, "skipped": [], "deferred": ["analysis(§11)"]}}}

    def finalize(data, content):
        return data + b"-final", {"deleted": 4, "skipped": [], "placeholders_left": ["AI를 활용하여 (**)하는 행위"]}

    monkeypatch.setattr(evalplan, "fill_evalplan", fill)
    monkeypatch.setattr(evalplan, "finalize_evalplan", finalize)
    blank = tmp_path / "빈양식.hwpx"
    blank.write_bytes(b"PK")
    plan = tmp_path / "계획.md"
    plan.write_text(PLAN, encoding="utf-8")
    return seen, blank, plan


def test_build_fills_and_lists_what_to_look_at(fake_engine, tmp_path):
    seen, blank, plan = fake_engine
    out = evalplan.build(blank, plan, tmp_path / "만든문서" / "평가계획.hwpx")
    assert out["ok"] and Path(out["파일"]).read_bytes() == b"PK-filled-final"
    assert seen["phase"] == "all"
    assert out["제목"].startswith("2027학년도 1학기") and out["담당교사"] == "김교사"
    assert "**" not in seen["content"].purposes and "스스로" in seen["content"].purposes
    assert "성취기준: r3: 칸 없음" in out["확인할곳"]
    assert any("11." in x for x in out["확인할곳"]) and any("(**)" in x for x in out["확인할곳"])
    assert not list((tmp_path / "만든문서").glob("*채우는중*"))


def test_unreadable_plan_stops(fake_engine, tmp_path):
    _, blank, plan = fake_engine
    plan.write_text("# 메모\n그냥 글", encoding="utf-8")
    out = evalplan.build(blank, plan, tmp_path / "x.hwpx")
    assert out == {"ok": False, "까닭": "계획 글을 읽지 못함", "기술": out["기술"]}
    assert not (tmp_path / "x.hwpx").exists()


def test_cli(fake_engine, tmp_path, capsys):
    _, blank, plan = fake_engine
    assert main(["evalplan", str(blank), str(plan), "-o", str(tmp_path / "o.hwpx")]) == 0
    assert json.loads(capsys.readouterr().out)["채운것"]["지운_안내글"] == 4
    assert main(["evalplan", str(tmp_path / "없음.hwpx"), str(plan), "-o", str(tmp_path / "o.hwpx")]) == 1
