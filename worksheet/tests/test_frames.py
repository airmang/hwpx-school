"""생각틀 — 데이터(생각틀.json)가 정한 표 모양이 그대로 계획·조판되는가."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hwpx import HwpxDocument

from worksheet.blocks import fence_problems, plan_node
from worksheet.compose import compose
from worksheet.frames import FRAMES, load_frames
from worksheet.kit import load_kit
from worksheet.md import Fence

표준 = Path(__file__).resolve().parents[1] / "kits" / "standard"
문서 = Path(__file__).resolve().parents[2]


def _계획(속성: dict, 본문: str = ""):
    return plan_node(load_kit(표준), Fence("생각틀", 속성, 본문), base_dir=Path("."))


@pytest.mark.parametrize("이름", list(FRAMES))
def test_모든_틀이_본문_폭을_꽉_채우고_행_높이_합이_표_높이다(이름):
    kit, 틀, 표 = load_kit(표준), FRAMES[이름], _계획({"frame": 이름})
    assert all(sum(칸.width for 칸 in 행) == kit.body_width for 행 in 표.rows)
    assert len({len(행) for 행 in 표.rows}) == 1
    몸 = 표.rows[1:] if 틀.head else 표.rows
    머리높이 = kit.furniture["rowHeight"]["label"] if 틀.head else 0
    assert 표.height == 머리높이 + sum(행[0].height for 행 in 몸)
    assert all(len({칸.height for 칸 in 행}) == 1 for 행 in 몸)
    빈칸 = [칸 for 행 in 몸 for 칸 in 행 if 칸.role == "cell"]
    assert 빈칸 and all(칸.text == "" for 칸 in 빈칸)  # 틀의 글이 학생 칸에 새지 않는다


def test_행이_있는_틀은_행마다_정한_높이를_쓰고_본문이_차례로_앉는다():
    한줄 = load_kit(표준).furniture["rowHeight"]["answer"]
    표 = _계획({"frame": "주장근거"}, "창가 식물이 더 잘 자란다\n")
    assert [[칸.text for 칸 in 행] for 행 in 표.rows] == [
        ["나의 주장", "창가 식물이 더 잘 자란다"], ["근거 자료", ""], ["이 자료가 근거인 까닭", ""]]
    assert [행[0].height // 한줄 for 행 in 표.rows] == [1, 3, 3]
    assert {행[0].height // 한줄 for 행 in _계획({"frame": "주장근거", "lines": "2"}).rows} == {2}


def test_머리만_있는_틀은_빈_행_수를_바꿀_수_있고_본문이_많으면_늘어난다():
    assert len(_계획({"frame": "관찰"}).rows) == 3
    assert len(_계획({"frame": "관찰", "rows": "4"}).rows) == 5
    표 = _계획({"frame": "자기점검"}, "\n".join(f"할 일 {i}" for i in range(5)))
    assert [행[0].text for 행 in 표.rows[1:]] == [f"할 일 {i}" for i in range(5)]


def test_머리와_행이_다_있으면_왼쪽_위가_빈다():
    표 = _계획({"frame": "관점"}, "찬성|시간이 절약된다")
    assert [칸.text for 칸 in 표.rows[0]] == ["", "생각", "그렇게 생각한 까닭"]
    assert [칸.text for 칸 in 표.rows[1]] == ["나", "찬성", "시간이 절약된다"]


@pytest.mark.parametrize("속성, 본문, 조각", [
    ({}, "", "생각틀 블록에 frame= 가 없다"),
    ({"frame": "없는틀"}, "", "생각틀에 없는 틀: 없는틀 — 쓸 수 있는 틀: 관찰"),
    ({"frame": "개념", "rows": "2"}, "", "행이 정해져 있어"),
    ({"frame": "관찰", "rows": "0"}, "", "1 이상이어야 한다"),
    ({"frame": "관찰", "lines": "두"}, "", "정수여야 한다"),
    ({"frame": "관찰", "rows": "1"}, "가\n나", "본문이 표보다 크다: 2줄 > 관찰 1줄"),
    ({"frame": "관찰"}, "1|2|3|4", "1번째 줄이 표보다 넓다: 4칸 > 관찰 3칸"),
    ({"frame": "관찰"}, "![](a.png)", "그림을 넣을 수 없다"),
    ({"frame": "관찰", "cols": "가"}, "", "모르는 속성: cols"),
])
def test_틀에_맞지_않으면_조판_전에_말해_준다(속성, 본문, 조각):
    문제 = fence_problems(Fence("생각틀", 속성, 본문))
    assert len(문제) == 1 and 조각 in 문제[0]


@pytest.mark.parametrize("확장자", ["hwpx", "docx"])
def test_두_형식으로_조판된다(tmp_path, 확장자):
    md = tmp_path / "활동.md"
    md.write_text("---\nkit: standard\ntitle: 활동\n---\n\n## 생각하기\n\n:::생각틀 frame=개념\n:::\n", encoding="utf-8")
    out = tmp_path / f"활동.{확장자}"
    compose(md, 표준, out)
    if 확장자 == "hwpx":
        with HwpxDocument.open(out) as doc:
            글 = [칸.text for 표 in doc.tables for 행 in 표.rows for 칸 in 행.cells]
    else:
        from docx import Document
        글 = [칸.text for 표 in Document(out).tables for 행 in 표.rows for 칸 in 행.cells]
    assert {"내 말로 쓴 뜻", "특징", "예", "예가 아닌 것"} <= set(글)


@pytest.mark.parametrize("값", [
    {"머리": ["가"]}, {"쓰임": "설명"}, {"쓰임": "설명", "머리": ["가"], "너비": [1, 2]},
    {"쓰임": "설명", "행": ["가", "나"], "줄": [1]}, {"쓰임": "설명", "머리": ["가"], "줄": 0}, {"쓰임": "설명", "머리": ["가"], "색": 1},
])
def test_잘못된_틀_데이터는_읽을_때_거부한다(tmp_path, 값):
    파일 = tmp_path / "틀.json"
    파일.write_text(json.dumps({"틀": {"새틀": 값}}, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="새틀"):
        load_frames(파일)


def test_안내_문서에_모든_틀이_있고_없는_틀은_없다():
    import re

    문법 = (문서 / "worksheet/references/블록-문법.md").read_text(encoding="utf-8")
    안내 = (문서 / "skills/worksheet/references/활동지-짜기.md").read_text(encoding="utf-8")
    assert all(f"| `{이름}` |" in 문법 for 이름 in FRAMES)
    assert set(re.findall(r"frame=\"?([가-힣]+)", 안내)) <= set(FRAMES)
