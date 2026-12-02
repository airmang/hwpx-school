"""문항 지시 {배점=줄바꿈} — 배점을 발문 끝 대신 다음 줄 오른쪽 끝 문단에. 합성 킷만(학교 킷 없이 돈다).

학교 연수자료 '배점 표시는 … 한 줄이 넘어갈 경우 다음 줄 오른쪽에 배치한다'(11-29 첫 등록 학교 검토에서 배점만
다음 줄 왼쪽에 놓인 문항이 나왔다). 발문 글은 그대로 두고 교사가 지시로 고른다."""

from pathlib import Path

from exam_kit import q
from exam_kit.kit import load_kit
from exam_kit.reverse import reverse
from exam_kit.roundtrip import rebuild
from exam_kit.scan import scan_markdown

킷 = Path(__file__).resolve().parents[1] / "kits" / "synthetic"
서식 = 킷 / "synthetic_form.hwpx"

원고 = """---
양식: synthetic
학년도: 2026
학년: 1
학기: 1
차: 1
과목: 정보
시행: 4월 21일 (화) 1교시
출제교사: 김출제
만점: 4
---

## 1. [2.0점] {배점=줄바꿈}
가상 물음이다. 옳은 것은?

① 가
*② 나
③ 다
④ 라
⑤ 마

## 2. [2.0점]
가상 물음 둘이다. 옳은 것은?

① 가
② 나
*③ 다
④ 라
⑤ 마
"""


def test_지시를_읽는다():
    s = scan_markdown(원고, load_kit(킷).front_matter)
    assert s.errors == ()
    assert [x.points_line for x in s.questions] == [True, False]
    bad = scan_markdown(원고.replace("{배점=줄바꿈}", "{배점=오른쪽}"), load_kit(킷).front_matter)
    assert any("배점=오른쪽" in e.reason for e in bad.errors)


def test_배점은_발문_다음_오른쪽_문단(tmp_path):
    from hwpx.document import HwpxDocument

    out = rebuild(원고, load_kit(킷), 서식, 킷, tmp_path / "원안지.hwpx")
    doc = HwpxDocument.open(str(out))
    top = [("".join(p.itertext()), p) for p in doc.sections[0].element.findall(q("hp", "p"))]
    texts = [t for t, _ in top]
    i = texts.index("[2.0점]")
    assert texts[i - 1].endswith("가상 물음이다. 옳은 것은?")  # 1번 발문 끝엔 배점이 없다
    pp = next(x for x in doc.oxml.headers[0].element.iter(q("hh", "paraPr")) if x.get("id") == top[i][1].get("paraPrIDRef"))
    assert pp.find(q("hh", "align")).get("horizontal") == "RIGHT"
    assert any(t.endswith("가상 물음 둘이다. 옳은 것은? [2.0점]") for t in texts)  # 지시 없는 문항은 그대로


def test_역변환은_지시로_되돌린다(tmp_path):
    out = rebuild(원고, load_kit(킷), 서식, 킷, tmp_path / "원안지.hwpx")
    md = reverse(out, load_kit(킷), image_dir=tmp_path / "그림")
    assert "## 1. [2.0점] {배점=줄바꿈}\n가상 물음이다. 옳은 것은?\n" in md
    assert "## 2. [2.0점]\n" in md
    assert "\n[2.0점]" not in md
