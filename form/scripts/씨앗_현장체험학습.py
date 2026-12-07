"""합성 씨앗 킷 — 현장체험학습 서류 6종을 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_현장체험학습.py kits/현장체험학습

학교 단체 체험학습(운영 계획서·가정통신문과 참가 동의서·안전 점검표·결과 보고서)과
학생 개인 교외체험학습(신청서·결과 보고서)을 다룬다. 교육청·학교 서식을 가공하지 않는다 — 칸 이름은 체험학습 서류에
늘 나오는 항목으로만 짓고, 모양(표 배치·글꼴)은 이 생성기가 정한 것이다. 학교는 자기 서식을 `form_kit register`로 넣어
같은 칸 이름에 짝지어 쓴다(skills/field-trip/SKILL.md). 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.

안전 점검 항목은 어느 체험학습에나 쓰는 일반 점검 항목이다. 법정 기준·기한·숫자는 넣지 않는다.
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
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    face = doc.styles.fonts("HANGUL")[DOTUM].face
    title = doc.styles.ensure_run(base_char_pr_id_ref="0", size=16, font=face, bold=True)
    center = str(doc.styles.ensure_paragraph_format(base_para_pr_id_ref="0", alignment="CENTER"))
    return doc, title, center


def _caption(doc, text):
    """표 위 이름 줄 — 다음 문단(표)과 같은 쪽에 붙어 다니게 한다(쪽 끝에 이름만 남지 않게)."""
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


def _roster(doc, header: list[str], blank_rows: int = 3):
    t = doc.add_table(blank_rows + 1, len(header))
    for c, h in enumerate(header):
        t.set_cell_text(0, c, h)
    return t


def _box(doc, label: str, height: int = 12000):
    """이름표 한 행 + 그 아래 넓은 빈칸 한 행(길: '이름표 > down')."""
    t = doc.add_table(2, 1)
    t.set_cell_text(0, 0, label)
    t.set_row_heights([1800, height])
    return t


def _right(fields: dict[str, str]) -> dict[str, str]:
    return {k: f"{label} > right" for k, label in fields.items()}


def _down(fields: dict[str, str]) -> dict[str, str]:
    return {k: f"{label} > down" for k, label in fields.items()}


일정 = ["일자", "시간", "활동 내용", "활동 장소", "비고"]
예산 = ["예산 항목", "산출 근거", "금액"]
집행 = ["집행 항목", "예산액", "집행액", "집행 비고"]

# 표준 칸 이름 → 서식의 이름표. 표준 이름은 모든 서식에서 같은 뜻으로 쓴다.
계획_위 = {"체험학습명": "체험학습명", "목적": "목적", "일시": "일시", "장소": "장소", "대상": "대상 및 인원",
         "인솔교사": "인솔 교사", "교통편": "교통편", "학생부담경비": "학생 부담 경비"}
계획_아래 = {"우천시대책": "우천 시 대책", "사전답사": "사전 답사", "비상연락": "비상 연락 체계", "작성자": "작성자"}

통신문_안내 = {"일시": "일시", "장소": "장소", "대상": "대상", "학생부담경비": "학생 부담 경비", "준비물": "준비물"}

점검 = {
    "점검_사전답사": "사전 답사를 하였다",
    "점검_이동경로": "이동 경로와 걸리는 시간을 확인하였다",
    "점검_차량": "차량과 운전자의 자격·보험을 확인하였다",
    "점검_시설": "체험 시설의 안전 설비와 안전 요원을 확인하였다",
    "점검_숙박": "숙박 시설의 안전을 확인하였다(해당할 때)",
    "점검_식당": "식당의 위생 상태를 확인하였다",
    "점검_병원": "가까운 병원과 응급 연락처를 확인하였다",
    "점검_보험": "학생 보험 가입을 확인하였다",
    "점검_건강": "건강 특이 학생(알레르기·지병)을 파악하였다",
    "점검_동의서": "보호자 동의서를 모두 받았다",
    "점검_안전교육": "학생 사전 안전 교육을 하였다",
    "점검_연락망": "비상 연락망을 만들어 나누었다",
    "점검_기상": "날씨가 나쁠 때의 대책을 세웠다",
}
점검_위 = {"체험학습명": "체험학습명", "점검일": "점검 일자", "점검자": "점검자"}

결과_위 = {"체험학습명": "체험학습명", "일시": "일시", "장소": "장소", "참가인원": "참가 인원", "인솔교사": "인솔 교사"}
결과_글 = {"활동내용": "활동 내용", "성과": "성과 및 학생 반응", "안전사고": "안전사고 및 특이 사항", "개선점": "다음에 고칠 점"}

개인_위 = {"학년반번호": "학년 반 번호", "학생성명칸": "학생 성명"}
신청_칸 = {"체험기간": "체험 기간", "체험일수": "체험 일수", "체험형태": "체험 형태", "목적지": "목적지",
         "체험목적": "체험 목적", "인솔자": "인솔자(관계)", "인솔자연락처": "인솔자 연락처"}
개인결과_칸 = {"체험기간": "체험 기간", "목적지": "목적지"}


def 운영계획서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "현장체험학습 운영 계획서")
    _pairs(doc, list(계획_위.values()))
    doc.add_paragraph("")
    _caption(doc, "세부 일정")
    _roster(doc, 일정, 4)
    doc.add_paragraph("")
    _box(doc, "안전 대책")
    doc.add_paragraph("")
    _pairs(doc, list(계획_아래.values()))
    doc.add_paragraph("")
    _caption(doc, "소요 예산")
    _roster(doc, 예산)
    doc.save(out)
    return {"파일": out.name,
            "칸": {**_right(계획_위), "안전대책": "안전 대책 > down", **_right(계획_아래)},
            "명단": {"세부일정": {"머리": 일정}, "소요예산": {"머리": 예산}}}


def 가정통신문및동의서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "{{통신문제목}}")
    doc.add_paragraph("{{인사말}}")
    _pairs(doc, list(통신문_안내.values()))
    doc.add_paragraph("{{안내본문}}")
    doc.add_paragraph("{{발행일}}", para_pr_id_ref=center)
    doc.add_paragraph("{{학교명}}장", para_pr_id_ref=center)
    doc.add_paragraph("- - - - - - - - - - - - (자르는 선) - - - - - - - - - - - -", para_pr_id_ref=center)
    doc.add_paragraph("{{동의서제목}}", char_pr_id_ref=title, para_pr_id_ref=center)
    form = _pairs(doc, ["학년 반 번호", "학생 성명", "참가 여부", "건강 특이 사항", "보호자 성명", "보호자 연락처"])
    form.set_cell_text(2, 1, "□ 참가함      □ 참가하지 않음")
    doc.add_paragraph("{{개인정보안내}}")
    agree = _pairs(doc, ["개인정보 수집·이용"])
    agree.set_cell_text(0, 1, "□ 동의함      □ 동의하지 않음")
    doc.add_paragraph("{{동의본문}}")
    doc.add_paragraph("년      월      일      보호자                    (서명)", para_pr_id_ref=center)
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    # 동의서 아래쪽(학생·보호자 칸)은 보호자가 손으로 쓴다 — 채울 칸으로 두지 않는다.
    return {"파일": out.name, "칸": _right(통신문_안내)}


def 안전점검표(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "현장체험학습 안전 점검표")
    _pairs(doc, list(점검_위.values()))
    doc.add_paragraph("")
    t = doc.add_table(len(점검) + 1, 3)
    t.set_column_widths([6, 1, 2])
    for c, h in enumerate(["점검 항목", "확인", "비고"]):
        t.set_cell_text(0, c, h)
    for r, label in enumerate(점검.values(), start=1):
        t.set_cell_text(r, 0, label)
    doc.add_paragraph("")
    _box(doc, "특이 사항", 6000)
    doc.add_paragraph("")
    doc.add_paragraph("위와 같이 점검하였습니다.", para_pr_id_ref=center)
    doc.add_paragraph("점검자                    (서명)", para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name,
            "칸": {**_right(점검_위), **_right(점검), **{f"{k}_비고": f"{v} > right > right" for k, v in 점검.items()},
                  "특이사항": "특이 사항 > down"}}


def 결과보고서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "현장체험학습 결과 보고서")
    _pairs(doc, list(결과_위.values()))
    for label in 결과_글.values():
        doc.add_paragraph("")
        _box(doc, label, 6000)  # 빈 서식이 한 쪽에 들게 — 글이 차면 한/글이 칸을 늘린다
    doc.add_paragraph("")
    _caption(doc, "경비 집행")
    _roster(doc, 집행)
    doc.add_paragraph("")
    _pairs(doc, ["작성자"])
    doc.save(out)
    return {"파일": out.name,
            "칸": {**_right(결과_위), **_down(결과_글), "작성자": "작성자 > right"},
            "명단": {"경비집행": {"머리": 집행}}}


def _personal_tail(doc, center, date_key: str):
    doc.add_paragraph("")
    doc.add_paragraph("{{" + date_key + "}}", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("학생 {{학생성명}} (서명)      보호자 {{보호자성명}} (서명)", para_pr_id_ref=center)
    doc.add_paragraph("")
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.add_paragraph("")
    _pairs(doc, ["담임 확인"])


def 교외체험학습신청서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "교외체험학습 신청서")
    _pairs(doc, [*개인_위.values(), *신청_칸.values()])
    doc.add_paragraph("")
    _box(doc, "체험 계획", 9000)
    doc.add_paragraph("")
    doc.add_paragraph("위와 같이 교외체험학습을 신청합니다.", para_pr_id_ref=center)
    _personal_tail(doc, center, "신청일")
    doc.save(out)
    return {"파일": out.name,
            "칸": {**_right(개인_위), **_right(신청_칸), "체험계획": "체험 계획 > down", "담임확인": "담임 확인 > right"}}


def 교외체험학습결과보고서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "교외체험학습 결과 보고서")
    _pairs(doc, [*개인_위.values(), *개인결과_칸.values()])
    doc.add_paragraph("")
    _box(doc, "체험 내용", 9000)
    doc.add_paragraph("")
    _box(doc, "느낀 점", 6000)
    doc.add_paragraph("")
    doc.add_paragraph("위와 같이 교외체험학습 결과를 보고합니다.", para_pr_id_ref=center)
    _personal_tail(doc, center, "제출일")
    doc.save(out)
    return {"파일": out.name,
            "칸": {**_right(개인_위), **_right(개인결과_칸), "체험내용": "체험 내용 > down", "느낀점": "느낀 점 > down",
                  "담임확인": "담임 확인 > right"}}


def main(kit_dir: str) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    makers = [운영계획서, 가정통신문및동의서, 안전점검표, 결과보고서, 교외체험학습신청서, 교외체험학습결과보고서]
    forms = {m.__name__: m(root / f"{m.__name__}.hwpx") for m in makers}
    kit = {"이름": "현장체험학습(표준 견본)",
           "설명": "합성 견본 서식 — 학교는 자기 학교·교육청 서식을 등록해 같은 칸 이름에 짝지어 쓴다.",
           "서식": forms}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/kits/현장체험학습")
