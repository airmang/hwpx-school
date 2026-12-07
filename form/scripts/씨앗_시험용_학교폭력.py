"""엔진 시험용 합성 서식 — 학교폭력 붙임 서식 4종을 python-hwpx 기본 템플릿에서 새로 만든다(선생님께 내놓는 견본이 아님).

    cd form && uv run python scripts/씨앗_시험용_학교폭력.py tests/fixtures/kits/학교폭력합성

교육청 서식을 가공하지 않는다. 칸 이름은 사안처리에 늘 나오는 항목(사안번호·접수 일시·관련학생…)으로만 짓고,
모양(표 배치·글꼴)은 이 생성기가 정한 것이다. 학교는 자기 교육청 서식을 `form_kit register`로 넣어 쓴다
(skills/school-violence/SKILL.md "우리 교육청 서식 등록"). 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
DOTUM = "0"


def _new():
    doc = HwpxDocument.new(seed=0, now=_고정_시각, inherit_style=False)  # 문단마다 바탕글에서 — 앞 문단(가운데 제목)을 물려받지 않는다
    face = doc.styles.fonts("HANGUL")[DOTUM].face
    title = doc.styles.ensure_run(base_char_pr_id_ref="0", size=16, font=face, bold=True)
    bold = doc.styles.ensure_run(base_char_pr_id_ref="0", size=10, font=face, bold=True)
    center = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="CENTER"))
    return doc, title, bold, center


def _title(doc, title, center, text):
    doc.add_paragraph(text, char_pr_id_ref=title, para_pr_id_ref=center)
    doc.add_paragraph("")


def _caption(doc, text: str):
    """표 바로 위 이름 줄 — 다음 문단(표)과 같은 쪽에 둔다(표가 다음 쪽으로 넘어가면 같이 넘어간다)."""
    keep = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", break_setting={"keep_with_next": True}))
    doc.add_paragraph(text, para_pr_id_ref=keep)


def _pairs(doc, bold, rows: list[str], weights=(1, 3)):
    """이름표 | 빈칸 두 열 표."""
    t = doc.add_table(len(rows), 2)
    t.set_column_widths(list(weights))
    for r, label in enumerate(rows):
        t.set_cell_text(r, 0, label)
    return t


def _roster(doc, header: list[str], blank_rows: int = 3):
    t = doc.add_table(blank_rows + 1, len(header))
    for c, h in enumerate(header):
        t.set_cell_text(0, c, h)
    t.set_header_rows(1)  # 명단이 다음 쪽으로 넘어가면 머리 행을 쪽마다 되풀이한다
    return t


def _box(doc, label: str, height: int = 14000):
    """이름표 한 행 + 그 아래 넓은 빈칸 한 행(길: '이름표 > down'). 칸은 글이 넘치면 한/글이 늘린다."""
    t = doc.add_table(2, 1)
    t.set_cell_text(0, 0, label)
    t.set_row_heights([1800, height])
    return t


ROSTER = ["구분", "학년반", "성명", "성별", "비고"]


def 사안접수보고서(out: Path) -> dict:
    doc, title, bold, center = _new()
    _title(doc, title, center, "학교폭력 사안 접수 보고서")
    _pairs(doc, bold, ["사안번호", "접수 일시", "접수자", "신고자(관계)", "신고 방법", "발생 일시", "발생 장소", "사안 유형"])
    doc.add_paragraph("")
    _caption(doc, "관련학생")
    _roster(doc, ROSTER)
    doc.add_paragraph("")
    _box(doc, "사안 개요")
    doc.add_paragraph("")
    _pairs(doc, bold, ["즉시 분리", "보호자 통보", "교육(지원)청 보고", "작성자"])
    doc.save(out)
    return {
        "파일": out.name,
        "칸": {"사안번호": "사안번호 > right", "접수일시": "접수 일시 > right", "접수자": "접수자 > right",
              "신고자": "신고자(관계) > right", "신고방법": "신고 방법 > right", "발생일시": "발생 일시 > right",
              "발생장소": "발생 장소 > right", "사안유형": "사안 유형 > right", "사안개요": "사안 개요 > down",
              "즉시분리": "즉시 분리 > right", "보호자통보": "보호자 통보 > right",
              "교육청보고": "교육(지원)청 보고 > right", "작성자": "작성자 > right"},
        "명단": {"관련학생": {"머리": ROSTER}},
    }


def 전담기구심의결과보고서(out: Path) -> dict:
    doc, title, bold, center = _new()
    _title(doc, title, center, "학교폭력 전담기구 심의 결과 보고서")
    _pairs(doc, bold, ["사안번호", "심의 일시", "심의 장소", "참석 위원"])
    doc.add_paragraph("")
    _caption(doc, "관련학생")
    _roster(doc, ROSTER)
    doc.add_paragraph("")
    _box(doc, "사안 조사 결과")
    doc.add_paragraph("")
    _caption(doc, "학교장 자체해결 요건 확인")
    req = doc.add_table(5, 2)
    req.set_column_widths([4, 1])
    for r, label in enumerate(["요건", "2주 이상의 신체적·정신적 치료를 요하는 진단서를 발급받지 않음",
                               "재산상 피해가 없거나 즉각 복구됨", "학교폭력이 지속적이지 않음",
                               "신고·진술·자료 제공 등에 대한 보복행위가 아님"]):
        req.set_cell_text(r, 0, label)
    req.set_cell_text(0, 1, "충족 여부")
    doc.add_paragraph("")
    _pairs(doc, bold, ["피해학생 측 의사", "심의 결과", "작성자"])
    doc.save(out)
    return {
        "파일": out.name,
        "칸": {"사안번호": "사안번호 > right", "심의일시": "심의 일시 > right", "심의장소": "심의 장소 > right",
              "참석위원": "참석 위원 > right", "사안조사결과": "사안 조사 결과 > down",
              "요건_진단서": "2주 이상의 신체적·정신적 치료를 요하는 진단서를 발급받지 않음 > right",
              "요건_재산피해": "재산상 피해가 없거나 즉각 복구됨 > right",
              "요건_지속성": "학교폭력이 지속적이지 않음 > right",
              "요건_보복": "신고·진술·자료 제공 등에 대한 보복행위가 아님 > right",
              "피해학생측의사": "피해학생 측 의사 > right", "심의결과": "심의 결과 > right", "작성자": "작성자 > right"},
        "명단": {"관련학생": {"머리": ROSTER}},
    }


def 결과보고서(out: Path) -> dict:
    doc, title, bold, center = _new()
    _title(doc, title, center, "학교폭력 사안 처리 결과 보고서")
    _pairs(doc, bold, ["사안번호", "처리 구분", "처리 일자"])
    doc.add_paragraph("")
    _caption(doc, "관련학생")
    _roster(doc, ROSTER)
    doc.add_paragraph("")
    _box(doc, "처리 내용")
    doc.add_paragraph("")
    _box(doc, "관계 회복 및 사후 지도 계획")
    doc.add_paragraph("")
    _pairs(doc, bold, ["작성자"])
    doc.save(out)
    return {
        "파일": out.name,
        "칸": {"사안번호": "사안번호 > right", "처리구분": "처리 구분 > right", "처리일자": "처리 일자 > right",
              "처리내용": "처리 내용 > down", "사후지도계획": "관계 회복 및 사후 지도 계획 > down", "작성자": "작성자 > right"},
        "명단": {"관련학생": {"머리": ROSTER}},
    }


def 동의서(out: Path) -> dict:
    doc, title, bold, center = _new()
    _title(doc, title, center, "{{동의서제목}}")
    _pairs(doc, bold, ["사안번호", "학생 학년반", "학생 성명", "보호자 성명"])
    doc.add_paragraph("")
    doc.add_paragraph("{{동의본문}}")
    doc.add_paragraph("")
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("학생 {{학생성명}} (서명)      보호자 {{보호자성명}} (서명)", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    return {
        "파일": out.name,
        "칸": {"사안번호": "사안번호 > right", "학생학년반": "학생 학년반 > right",
              "학생성명칸": "학생 성명 > right", "보호자성명칸": "보호자 성명 > right"},
    }


def main(kit_dir: str) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    forms = {
        "사안접수보고서": 사안접수보고서(root / "사안접수보고서.hwpx"),
        "전담기구심의결과보고서": 전담기구심의결과보고서(root / "전담기구심의결과보고서.hwpx"),
        "결과보고서": 결과보고서(root / "결과보고서.hwpx"),
        "동의서": 동의서(root / "동의서.hwpx"),
    }
    kit = {"이름": "학교폭력 사안처리(표준 견본)",
           "설명": "합성 견본 서식 — 학교는 자기 교육청 서식을 등록해 같은 칸 이름에 짝지어 쓴다.",
           "서식": forms}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/kits/학교폭력합성")
