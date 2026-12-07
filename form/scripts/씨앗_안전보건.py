"""합성 씨앗 킷 — 학교 안전·중대재해 예방 서식 5종을 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_안전보건.py kits/안전보건

교육청·노동부 서식을 가공하지 않는다. 칸 이름은 안전점검·위험성평가·도급 안전관리에 늘 나오는 항목
(점검 일시·유해·위험 요인·감소 대책…)으로만 짓고, 모양(표 배치·글꼴)은 이 생성기가 정한 것이다.
학교는 자기 교육청 서식을 `form_kit register`로 넣어 쓴다(skills/school-safety/SKILL.md "우리 교육청 서식으로").
흐름의 착안(계약 하나에 필요한 서식을 고르고, 점검 회차마다 한 장씩)은 kimjonghyeok62/safety-form에서 얻었고,
그 저장소의 코드·서식·글은 가져오지 않았다(라이선스 없음). 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
DOTUM = "0"


def _new(landscape: bool = False):
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    if landscape:  # 열이 많은 표(위험성평가표)는 가로 쪽 — 세로 A4에선 칸이 좁아 글이 한 글자씩 꺾인다
        doc.page.set_size(orientation="LANDSCAPE")
    face = doc.styles.fonts("HANGUL")[DOTUM].face
    title = doc.styles.ensure_run(base_char_pr_id_ref="0", size=16, font=face, bold=True)
    center = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="CENTER"))
    return doc, title, center


def _caption(doc, text: str):
    """표 제목 문단 — '다음 문단과 함께'를 걸어 제목만 앞쪽에 남지 않게 한다."""
    keep = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", break_setting={"keep_with_next": True}))
    doc.add_paragraph(text, para_pr_id_ref=keep)


def _title(doc, title, center, text):
    doc.add_paragraph(text, char_pr_id_ref=title, para_pr_id_ref=center)
    doc.add_paragraph("")


def _pairs(doc, rows: list[str], weights=(1, 3)):
    """이름표 | 빈칸 두 열 표."""
    t = doc.add_table(len(rows), 2)
    t.set_column_widths(list(weights))
    for r, label in enumerate(rows):
        t.set_cell_text(r, 0, label)
    return t


def _roster(doc, header: list[str], blank_rows: int = 3, weights: list[int] | None = None):
    t = doc.add_table(blank_rows + 1, len(header))
    if weights:
        t.set_column_widths(weights)
    for c, h in enumerate(header):
        t.set_cell_text(0, c, h)
    return t


def _box(doc, label: str, height: int = 8000):
    """이름표 한 행 + 그 아래 넓은 빈칸 한 행(길: '이름표 > down')."""
    t = doc.add_table(2, 1)
    t.set_cell_text(0, 0, label)
    t.set_row_heights([1800, height])
    return t


def _right(labels: dict[str, str]) -> dict[str, str]:
    return {k: f"{v} > right" for k, v in labels.items()}


CHECK = ["번호", "점검 항목", "점검 결과", "조치 사항"]
RISK = ["작업 내용", "유해·위험 요인", "현재 안전조치", "가능성", "중대성", "위험성", "감소 대책", "개선 예정일", "조치 담당"]
# 가로 A4 본문 폭(67178)에 맞춘 열 너비 — 점수 칸은 '가능성'·'6(보통)'이 한 줄에 들도록, 글 칸은 넉넉히.
RISK_WIDTHS = [9000, 11000, 10000, 4300, 4300, 6200, 11000, 6200, 5178]
SIGN = ["소속", "직위", "성명", "서명"]
VICTIM = ["소속(업체)", "성명", "직종", "다친 정도"]


def 안전점검표(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "안전 점검표")
    head = {"점검구분": "점검 구분", "점검일시": "점검 일시", "점검장소": "점검 장소",
            "계약명": "계약명(작업명)", "업체명": "수급업체", "점검자": "점검자"}
    _pairs(doc, list(head.values()))
    doc.add_paragraph("")
    _caption(doc, "점검 내용 (점검 결과: 양호 / 불량 / 해당 없음)")
    _roster(doc, CHECK, blank_rows=10, weights=[1, 6, 2, 4])
    doc.add_paragraph("")
    _box(doc, "종합 의견 및 후속 조치")
    doc.add_paragraph("")
    sign = {"확인자": "확인자(관리감독자)", "확인일": "확인 일자"}
    _pairs(doc, list(sign.values()))
    doc.save(out)
    return {"파일": out.name, "칸": {**_right(head), "종합의견": "종합 의견 및 후속 조치 > down", **_right(sign)},
            "명단": {"점검내용": {"머리": CHECK}}}


def 위험성평가표(out: Path) -> dict:
    doc, title, center = _new(landscape=True)
    _title(doc, title, center, "위험성평가표")
    head = {"평가대상": "평가 대상(작업·장소)", "평가일자": "평가 일자", "평가구분": "평가 구분",
            "평가방법": "평가 방법(척도)", "평가자": "평가자", "참여자": "참여 근로자"}
    _pairs(doc, list(head.values()))
    doc.add_paragraph("")
    _caption(doc, "유해·위험 요인별 평가")
    _roster(doc, RISK, blank_rows=6, weights=RISK_WIDTHS)
    doc.add_paragraph("")
    _box(doc, "종합 의견", height=5000)
    doc.add_paragraph("")
    sign = {"검토자": "검토자", "승인자": "승인자"}
    _pairs(doc, list(sign.values()))
    doc.save(out)
    return {"파일": out.name, "칸": {**_right(head), "종합의견": "종합 의견 > down", **_right(sign)},
            "명단": {"평가": {"머리": RISK}}}


def 협의체회의록(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "안전보건 협의체 회의록")
    head = {"회의일시": "회의 일시", "회의장소": "회의 장소", "계약명": "계약명(작업명)",
            "업체명": "수급업체", "회차": "회차"}
    _pairs(doc, list(head.values()))
    doc.add_paragraph("")
    _box(doc, "협의 안건", height=5000)
    doc.add_paragraph("")
    _box(doc, "협의 결과 및 조치 사항", height=7000)
    doc.add_paragraph("")
    _caption(doc, "참석자")
    _roster(doc, SIGN, blank_rows=4, weights=[3, 2, 2, 2])
    doc.add_paragraph("")
    sign = {"작성자": "작성자"}
    _pairs(doc, list(sign.values()))
    doc.save(out)
    return {"파일": out.name, "칸": {**_right(head), "협의안건": "협의 안건 > down",
                                    "협의결과": "협의 결과 및 조치 사항 > down", **_right(sign)},
            "명단": {"참석자": {"머리": SIGN}}}


def 재해발생보고서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "재해(사고) 발생 보고서")
    head = {"발생일시": "발생 일시", "발생장소": "발생 장소", "계약명": "계약명(작업명)",
            "업체명": "수급업체", "재해유형": "재해 유형"}
    _pairs(doc, list(head.values()))
    doc.add_paragraph("")
    _caption(doc, "재해자")
    _roster(doc, VICTIM, blank_rows=2, weights=[3, 2, 2, 3])
    doc.add_paragraph("")
    _box(doc, "발생 경위", height=6000)
    doc.add_paragraph("")
    _box(doc, "응급 조치 및 보고 사항", height=4000)
    doc.add_paragraph("")
    _box(doc, "원인 및 재발 방지 대책", height=5000)
    doc.add_paragraph("")
    sign = {"보고일시": "보고 일시", "보고자": "보고자"}
    _pairs(doc, list(sign.values()))
    doc.save(out)
    return {"파일": out.name, "칸": {**_right(head), "발생경위": "발생 경위 > down",
                                    "응급조치": "응급 조치 및 보고 사항 > down",
                                    "재발방지대책": "원인 및 재발 방지 대책 > down", **_right(sign)},
            "명단": {"재해자": {"머리": VICTIM}}}


def 이행서약서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "안전보건 관리 이행 서약서")
    head = {"계약명": "계약명", "계약기간": "계약 기간", "업체명": "업체명", "대표자": "대표자"}
    _pairs(doc, list(head.values()))
    doc.add_paragraph("")
    doc.add_paragraph("{{서약본문}}")
    doc.add_paragraph("")
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("서약자  {{업체명}}  대표  {{대표자}}  (인)", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("{{기관명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name, "칸": {"계약명칸": "계약명 > right", "계약기간": "계약 기간 > right",
                                    "업체명칸": "업체명 > right", "대표자칸": "대표자 > right"}}


def main(kit_dir: str) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    forms = {
        "안전점검표": 안전점검표(root / "안전점검표.hwpx"),
        "위험성평가표": 위험성평가표(root / "위험성평가표.hwpx"),
        "협의체회의록": 협의체회의록(root / "협의체회의록.hwpx"),
        "재해발생보고서": 재해발생보고서(root / "재해발생보고서.hwpx"),
        "이행서약서": 이행서약서(root / "이행서약서.hwpx"),
    }
    kit = {"이름": "학교 안전·중대재해 예방(표준 견본)",
           "설명": "합성 견본 서식 — 학교는 자기 교육청 서식을 등록해 같은 칸 이름에 짝지어 쓴다.",
           "서식": forms}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "kits/안전보건")
