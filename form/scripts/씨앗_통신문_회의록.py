"""가정통신문·회의록 견본 — 실제 학교 한/글 서식(MIT)에 채울 자리만 표시해 킷을 만든다.

    cd form && uv run python scripts/씨앗_통신문_회의록.py <서식 폴더> kits

<서식 폴더>에는 `가정통신문.hwpx`, `회의록.hwpx`가 있어야 한다(출처·커밋은 kits/가정통신문/출처.md, kits/회의록/출처.md).
서식 모양(머리 표·테두리·글꼴)은 원본 그대로 두고 보기 글만 {{자리표시}}로 바꾼다. 값을 주지 않으면 원래 보기 글이
남도록 kit.json "기본값"에 원래 글을 적는다.

- 가정통신문: 원본 아래쪽의 설문 문항(보기·5단 척도 표)은 지운다 — 안내문에는 없는 부분이다.
- 가정통신문_회신서: 같은 통신문 아래 빈 줄에 자르는 선과 회신란을 넣는다(학교 통신문이 흔히 쓰는 꼴).
- 회의록: 항목 표의 보기 글(○○○○)을 지워 빈 칸으로 두고, 칸 이름(회 의 명 > right …)으로 채운다.
- 조치대장: 실제 서식이 없어 견본을 두지 않는다. 학교 조치대장이 있으면 등록해 쓴다(명단 열은 그대로).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _replace(doc: HwpxDocument, find: str, key: str, defaults: dict[str, str], keep: bool = True) -> None:
    """keep=False — 쓰는 법 안내("인사말을 씁니다")나 꾸밈 글은 값이 없으면 지운다(남기면 그대로 인쇄된다)."""
    n = doc.text.replace(find, "{{" + key + "}}", everywhere=True)
    if not n:
        raise SystemExit(f"'{find}'를 찾지 못함")
    defaults[key] = find if keep else ""


def _unlink(paragraph) -> None:
    """누리집 주소의 하이퍼링크를 풀어 보통 글로 둔다 — 링크 대상이 견본 주소(example.kr)로 남지 않게."""
    for ctrl in list(paragraph.element.iter(f"{HP}ctrl")):
        if ctrl.find(f"{HP}fieldBegin") is not None or ctrl.find(f"{HP}fieldEnd") is not None:
            ctrl.getparent().remove(ctrl)


CUT = "- - - - - - - - - - - - - - - - ✂ 자 르 는 선 - - - - - - - - - - - - - - - -"
REPLY = [  # (글, 가운데?)
    (CUT, True),
    ("", False),
    ("{{회신제목}}", True),
    ("", False),
    ("{{회신내용}}", False),
    ("", False),
    ("(      )학년 (      )반 (      )번   학생 성명 : (                )", False),
    ("보호자 성명 : (                ) (서명)", False),
    ("", False),
    ("{{회신안내}}", False),
    ("{{학교명}}장 귀하", True),
    ("", False),  # 틀 아랫선과 띄운다
]


FIT = 72000  # 바깥 표 전체 높이(HWPUNIT) — 쪽 본문 높이(84188 - 위·아래·머리말 여백 9069 = 75119)보다 낮게
TINY, SMALL = "54", "10"  # 원본의 1pt, 9pt 글자 모양
BOX_PAD = 566  # 본문 상자의 위아래 안쪽 여백 2mm(원본은 0.5mm라 글이 선에 붙는다)
END_H = 5800  # 날짜·학교장 두 줄(5222)에 맞춘 끝 칸 높이(원본 7559)
REPLY_H = 22000  # 회신서: 마지막 칸에 더하는 회신란 12줄 높이(그만큼 본문 칸이 줄어 표 전체는 FIT)


def _fit_page(table, total: int) -> None:
    """원본은 본문 칸이 높이 고정(59222)이라 바깥 표가 쪽보다 길어 날짜·학교장 줄이 2쪽으로 밀린다(한/글 2024 렌더 확인).
    본문 상자 아래 빈 줄을 덜어 내고 본문 칸 높이를 표 전체가 total(회신서는 회신란 자리를 남김)이 되게 줄인다."""
    body = table.cell(3, 0)
    for p in body.paragraphs[9:]:
        if not p.text.strip():
            p.remove()
    others = sum(table.cell(r, 0).height for r in range(table.row_count) if r != 3)
    body.set_size(height=total - others)
    table.element.find(f"{HP}sz").set("height", str(total))


def _flow_frame(table) -> None:
    """원본은 바깥 틀 표가 글 뒤(BEHIND_TEXT)에 떠 있어, 틀 밖에 더한 글이 첫 줄부터 큰 제목과 겹쳐 찍힌다.
    자리 차지(TOP_AND_BOTTOM)로 바꿔 틀 밖 글이 틀 아래로 이어지게 한다(한/글 2024 렌더 확인)."""
    table.set_position(text_wrap="TOP_AND_BOTTOM")


def _flow_body(frame) -> None:
    """원본은 본문 상자가 '글자처럼 취급'이고 쪽에서 나뉘지 않아, 글이 길면 통째로 2쪽으로 밀리고 종이 밖으로 나간 줄은
    인쇄되지 않는다(한/글 2024에서 45줄부터). 상자가 쪽마다 닫힌 테두리로 나뉘게 한다."""
    (box,) = frame.cell(3, 0).paragraphs[-1].tables
    assert box.cell(0, 0).text == "{{본문}}"
    box.page_split = "CELL"
    box.set_position(treat_as_char=False, horizontal_alignment="CENTER")


def _spare_room(frame, reply: bool) -> None:
    """글이 조금 길어도 끝의 날짜·학교장이 2쪽으로 밀리지 않게, 글이 없는 자리를 줄여 여유를 둔다. 본문 상자의 글이 위아래
    선에 붙지 않게 안쪽 여백은 넓힌다."""
    body, last = frame.cell(3, 0), frame.cell(4, 0)
    tiny = next(p for p in body.paragraphs if not p.text and not p.tables and p.runs[0].char_pr_id_ref == TINY)
    tiny.remove()  # 상자 바로 앞의 1pt 빈 줄 — 앱 미리보기는 이것도 한 줄로 그린다
    (box,) = body.paragraphs[-1].tables
    box.cell(0, 0).set_margins(left=141, right=141, top=BOX_PAD, bottom=BOX_PAD)
    if reply:
        for p in last.paragraphs[2:]:
            if not p.text.strip():
                p.char_pr_id_ref = SMALL
    last.set_size(height=END_H + (REPLY_H if reply else 0))


def _flow_items(table) -> None:
    """원본은 항목 표가 '글자처럼 취급'이라 길어지면 통째로 다음 쪽으로 밀려 첫 쪽에 제목만 남는다. 끄고 쪽 경계에서
    칸을 나누게 한다. 표를 담은 문단이 가운데 정렬이었으므로 표 자리도 가운데로 둔다."""
    table.page_split = "CELL"
    table.set_position(treat_as_char=False, horizontal_alignment="CENTER")


def _letter(src: Path, out: Path, reply: bool) -> dict:
    doc = HwpxDocument.open(str(src))
    defaults: dict[str, str] = {}
    table = doc.sections[0].paragraphs[0].tables[0]

    # 머리 — 학교명·영문명·담당부서·전화·주소·누리집, 쪽 머리의 교육 목표
    _replace(doc, "○○ Middle School", "학교영문명", defaults, keep=False)
    _replace(doc, "○○중학교", "학교명", defaults)
    _replace(doc, "학교 교육 목표 또는 슬로건", "교육목표", defaults, keep=False)
    _replace(doc, "○○부", "담당부서", defaults)
    _replace(doc, "00-0000-0000", "전화", defaults)
    addr = table.cell(2, 0).paragraphs[0]
    _unlink(addr)
    _replace(doc, "○○시 ○○구 ○○로 00(우00000)", "주소", defaults)
    _replace(doc, "https://school.example.kr", "누리집", defaults, keep=False)

    # 본문 칸 — 제목·인사말·핵심 안내 상자·본문 상자. 설문 문항(원본 9~25번 문단)은 지운다.
    body = table.cell(3, 0).paragraphs
    survey = body[9:26]
    assert survey[1].text.startswith("1. 문항") and survey[-1].text.strip() == "응답해 주셔서 감사합니다."
    for p in survey:
        p.remove()
    _replace(doc, "20○○년 ○○○○ 안내", "제목", defaults)
    _replace(doc, "인사말과 안내 취지를 1~2문장으로 씁니다.", "인사말", defaults, keep=False)
    _replace(doc, "핵심 안내 제목 - 기간 ○. ○.(○)~○. ○.(○)", "핵심안내", defaults, keep=False)
    _replace(doc, "  안내 본문 또는 조사 설명을 씁니다. 학부모가 무엇을, 언제까지, 어떻게 하면 되는지 분명히 적습니다.",
             "본문", defaults, keep=False)

    if reply:  # 회신란은 바깥 틀 표의 마지막 칸, 날짜·학교장 아래에 — 표 밖 문단은 틀 아래로 나간다(_flow_frame).
        last = table.cell(4, 0)
        center = last.paragraphs[1].para_pr_id_ref  # 학교장 줄의 가운데 정렬
        left = body[3].para_pr_id_ref  # ' 학부모님 안녕하십니까?'의 왼쪽 정렬
        for text, mid in [("", False), *REPLY]:
            last.add_paragraph(text, para_pr_id_ref=center if mid else left, char_pr_id_ref=38)
        defaults.update({"회신제목": "회 신 서", "회신내용": "", "회신안내": ""})
    _spare_room(table, reply)
    _fit_page(table, FIT)
    _flow_frame(table)
    _flow_body(table)

    # 끝 — 날짜·학교장
    _replace(doc, "20○○. ○. ○.", "작성일", defaults)
    _replace(doc, "○ ○ 중 학 교 장", "학교장", defaults)
    doc.save(out)
    return {"파일": out.name, "기본값": dict(sorted(defaults.items()))}


ITEMS = {  # 칸 이름 → 회의록 항목 표의 이름표(원본 글자 그대로, 사이 띄움 포함)
    "회의명": "회 의 명", "일시": "일　　시", "장소": "장　　소", "참석": "참 석 자",
    "불참": "불 참 자", "안건": "안　　건", "협의내용": "협의 내용", "결정사항": "결정 사항", "후속조치": "후속 조치",
}


def _minutes(src: Path, out: Path) -> dict:
    doc = HwpxDocument.open(str(src))
    defaults: dict[str, str] = {}
    _replace(doc, "20○○학년도 제○차 ○○위원회 회의록", "제목", defaults)
    _replace(doc, "○○중학교 ○○부", "부서", defaults)
    _replace(doc, "20○○.   .   .", "작성일", defaults)
    n = doc.text.replace(r"^(작 성 자:  )○○○", r"\1{{작성자}}", regex=True, everywhere=True)
    n += doc.text.replace(r"^(확 인 자:  )○○○", r"\1{{확인자}}", regex=True, everywhere=True)
    assert n == 2
    defaults.update({"작성자": "○○○", "확인자": "○○○"})
    # 항목 표 — 오른쪽 보기 글을 지워 빈 칸으로 둔다(칸 채우기가 빈 칸에 쓴다).
    table = next(t for t in doc.tables.with_nested if t.cell_map[0][0].cell.text == ITEMS["회의명"])
    for r, row in enumerate(table.cell_map):
        assert row[0].cell.text == list(ITEMS.values())[r]
        cell = row[1].cell
        for p in cell.paragraphs[1:]:
            p.remove()
        cell.paragraphs[0].text = ""
    _flow_items(table)
    doc.save(out)
    return {"파일": out.name, "칸": {k: f"{v} > right" for k, v in ITEMS.items()},
            "기본값": dict(sorted(defaults.items()))}


ACTION = ["번호", "조치 사항", "담당", "기한", "조치 결과"]
SOURCE = "출처.md"
# 따라 채우기(form_kit/derive.py) — 견본 보기 글이 중학교를 박아 두어(○ ○ 중 학 교 장, ○○중학교 ○○부) 초등·고등학교 값만 주면
# 중학교 글이 남는다. 비어 있는 자리를 학교급·학교명에 맞춰 만든다.
LETTER_RULES = [{"자리": "학교명", "틀": "○○{학교급|학교급}"},
                {"자리": "학교장", "틀": "{학교명}장", "띄움": True}]
MINUTES_RULES = [{"자리": "학교명", "틀": "○○{학교급|학교급}"},
                 {"자리": "부서", "틀": "{학교명} {담당부서}", "보기": {"학교명": "○○학교", "담당부서": "○○부"}}]


def main(src: str, root: str = "kits") -> None:
    src_dir, root_dir = Path(src), Path(root)
    letter = root_dir / "가정통신문"
    letter.mkdir(parents=True, exist_ok=True)
    kit = {"이름": "가정통신문(학교 서식 견본)",
           "설명": "실제 학교 가정통신문 서식에 채울 자리만 표시한 견본. 학교 서식이 있으면 등록해 같은 칸 이름에 짝지어 쓴다.",
           "출처": SOURCE,
           "따라채움": LETTER_RULES,
           "서식": {"가정통신문": _letter(src_dir / "가정통신문.hwpx", letter / "가정통신문.hwpx", reply=False),
                  "가정통신문_회신서": _letter(src_dir / "가정통신문.hwpx", letter / "가정통신문_회신서.hwpx", reply=True)}}
    (letter / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    minutes = root_dir / "회의록"
    minutes.mkdir(parents=True, exist_ok=True)
    kit = {"이름": "회의록(학교 서식 견본)",
           "설명": "실제 학교 회의록 서식에 채울 자리만 표시한 견본. 학교 서식이 있으면 등록해 같은 칸 이름에 짝지어 쓴다.",
           "출처": SOURCE,
           "따라채움": MINUTES_RULES,
           "서식": {"회의록": _minutes(src_dir / "회의록.hwpx", minutes / "회의록.hwpx"),
                  "조치대장": {"명단": {"조치": {"머리": ACTION}}}}}
    (minutes / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:3])
