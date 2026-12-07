"""합성 씨앗 킷 3종 — 교권 보호(교육활동 침해 사안·민원 대응 기록)·상담 기록(선택과목 상담 포함)·방과후학교(늘봄 포함) 서식을 python-hwpx 기본 템플릿에서 새로 만든다.

    cd form && uv run python scripts/씨앗_교권상담방과후.py tests/fixtures/kits

`kits/교권보호`, `kits/상담기록`, `kits/방과후` 세 폴더가 생긴다. 교육청·학교 서식을 가공하지 않는다. 칸 이름은
그 업무에 늘 나오는 항목(발생 일시·상담 주제·강좌명…)으로만 짓고, 모양(표 배치·글꼴)은 이 생성기가 정한 것이다.
학교는 자기 서식을 `form_kit register`로 넣어 같은 칸 이름에 짝지어 쓴다. 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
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


def _title(doc, title, center, text):
    doc.add_paragraph(text, char_pr_id_ref=title, para_pr_id_ref=center)
    doc.add_paragraph("")


def _pairs(doc, rows: list[str], weights=(1, 3)) -> dict[str, str]:
    """이름표 | 빈칸 두 열 표. 돌려주는 값은 칸 이름 → 길(이름표에서 빈칸만 뺀 것이 칸 이름)."""
    t = doc.add_table(len(rows), 2)
    t.set_column_widths(list(weights))
    for r, label in enumerate(rows):
        t.set_cell_text(r, 0, label)
    return {label.replace(" ", ""): f"{label} > right" for label in rows}


def _roster(doc, header: list[str], blank_rows: int = 3, weights: list[int] | None = None):
    t = doc.add_table(blank_rows + 1, len(header))
    if weights:
        t.set_column_widths(weights)
    for c, h in enumerate(header):
        t.set_cell_text(0, c, h)
    t.set_header_rows(1)  # 머리 행을 제목 행으로 — 명단이 쪽을 넘으면 다음 쪽에도 머리 행이 다시 나온다


def _box(doc, label: str, height: int = 14000) -> dict[str, str]:
    """이름표 한 행 + 그 아래 넓은 빈칸 한 행(길: '이름표 > down')."""
    t = doc.add_table(2, 1)
    t.set_cell_text(0, 0, label)
    t.set_row_heights([1800, height])
    return {label.replace(" ", ""): f"{label} > down"}


def _gap(doc, text: str = ""):
    doc.add_paragraph(text)


# ── 교권 보호(교육활동 침해 사안) ─────────────────────────────────────────────

관련자 = ["구분", "학년반·관계", "성명", "비고"]


def 사안보고서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "교육활동 침해 사안 보고서")
    칸 = _pairs(doc, ["사안번호", "발생 일시", "발생 장소", "인지 일시", "인지 경위", "침해 유형"])
    _gap(doc)
    칸 |= _pairs(doc, ["피해교원 성명", "피해교원 담당", "피해교원 의사"])
    _gap(doc, "관련자")
    _roster(doc, 관련자, weights=[1, 1, 1, 2])
    _gap(doc)
    칸 |= _box(doc, "사안 개요")
    _gap(doc)
    칸 |= _box(doc, "학교의 초기 대응", height=7000)
    _gap(doc)
    칸 |= _pairs(doc, ["교육(지원)청 보고", "작성자"])
    칸["교육청보고"] = 칸.pop("교육(지원)청보고")
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"관련자": {"머리": 관련자}}}


def 사실확인서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "사실 확인서")
    칸 = _pairs(doc, ["사안번호", "작성자 성명", "작성자 학년반·소속", "작성자 구분", "확인 대상 일시", "확인 대상 장소"])
    _gap(doc)
    칸 |= _box(doc, "보고 들은 사실")
    _gap(doc)
    doc.add_paragraph("위 내용은 사실과 다름없음을 확인합니다.", para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("작성자 {{서명자}} (서명)", para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name, "칸": 칸}


보호조치 = ["조치", "일자·기간", "담당", "비고"]


def 보호조치기록(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "피해교원 보호 조치 기록")
    칸 = _pairs(doc, ["사안번호", "피해교원 성명", "기록자"])
    _gap(doc, "보호 조치")
    _roster(doc, 보호조치, weights=[2, 2, 1, 2])
    _gap(doc)
    칸 |= _box(doc, "피해교원 요청 사항", height=7000)
    _gap(doc)
    칸 |= _box(doc, "향후 계획", height=7000)
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"보호조치": {"머리": 보호조치}}}


민원경과 = ["일시", "방법", "내용", "담당"]


def 민원대응기록(out: Path) -> dict:
    """민원 한 건의 접수·처리 기록 — 개인 교사가 아니라 학교(민원대응팀)가 맡은 일을 남긴다."""
    doc, title, center = _new()
    _title(doc, title, center, "민원 접수·처리 기록")
    칸 = _pairs(doc, ["접수 번호", "접수 일시", "접수 경로", "민원인 구분", "관련 학년반", "담당 부서", "접수자"])
    _gap(doc)
    칸 |= _box(doc, "민원 요지", height=7000)
    _gap(doc, "처리 경과")
    _roster(doc, 민원경과, blank_rows=4, weights=[2, 1, 5, 1])
    _gap(doc)
    칸 |= _box(doc, "처리 결과", height=5000)
    _gap(doc)
    칸 |= _pairs(doc, ["교원 보호 조치", "기록자"])
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"처리경과": {"머리": 민원경과}}}


# ── 상담 기록 ─────────────────────────────────────────────────────────────

def 상담일지(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "상담 일지")
    칸 = _pairs(doc, ["상담 일자", "상담 시간", "상담 장소", "상담자", "학생 학년반", "학생 성명",
                     "상담 대상", "상담 방법", "상담 경위", "상담 주제"])
    _gap(doc)
    칸 |= _box(doc, "상담 내용")
    _gap(doc)
    칸 |= _box(doc, "조치 및 향후 계획", height=7000)
    _gap(doc)
    칸 |= _pairs(doc, ["다음 상담 예정", "비고"])
    doc.save(out)
    return {"파일": out.name, "칸": 칸}


누가기록 = ["회차", "상담일", "대상", "방법", "주제", "요지", "상담자"]


def 상담누가기록(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "학생 상담 누가 기록")
    칸 = _pairs(doc, ["학년도", "학년반", "학생 성명", "담임"])
    _gap(doc, "상담 기록")
    _roster(doc, 누가기록, blank_rows=6, weights=[1, 2, 2, 2, 3, 5, 2])
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"상담기록": {"머리": 누가기록}}}


def 상담신청서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "{{학년도}} {{상담명}} 신청서")
    doc.add_paragraph("{{안내문}}")
    _gap(doc)
    칸 = _pairs(doc, ["학생 학년반", "학생 성명", "보호자 성명", "희망 일시", "상담 방법"])
    _gap(doc)
    칸 |= _box(doc, "상담하고 싶은 내용", height=7000)
    _gap(doc)
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("보호자 {{보호자서명}} (서명)", para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name, "칸": 칸}


희망과목 = ["학년·학기", "교과(군)", "과목", "구분", "선택 이유"]


def 선택과목상담(out: Path) -> dict:
    """고교학점제 과목 선택 상담 — 진로와 희망 과목을 한 장에."""
    doc, title, center = _new()
    _title(doc, title, center, "과목 선택 상담 기록")
    칸 = _pairs(doc, ["상담 일자", "상담자", "학생 학년반", "학생 성명", "상담 대상", "진로 희망"])
    _gap(doc, "희망 과목")
    _roster(doc, 희망과목, blank_rows=6, weights=[2, 2, 3, 2, 5])
    _gap(doc)
    칸 |= _box(doc, "상담 내용", height=8000)
    _gap(doc)
    칸 |= _box(doc, "안내 사항", height=4000)
    _gap(doc)
    칸 |= _pairs(doc, ["보호자 의견", "다음 상담 예정"])
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"희망과목": {"머리": 희망과목}}}


# ── 방과후학교 ────────────────────────────────────────────────────────────

신청강좌 = ["순위", "강좌명", "요일·시간", "대상", "수강료", "비고"]


def 수강신청서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "{{학년도}} {{운영기간}} 방과후학교 수강 신청서")
    doc.add_paragraph("{{안내문}}")
    _gap(doc)
    칸 = _pairs(doc, ["학생 학년반", "학생 성명", "보호자 성명", "보호자 연락처"])
    _gap(doc, "신청 강좌")
    _roster(doc, 신청강좌, weights=[1, 3, 2, 2, 2, 2])
    _gap(doc)
    칸 |= _pairs(doc, ["자유수강권 대상", "귀가 방법"])
    _gap(doc)
    doc.add_paragraph("위와 같이 방과후학교 수강을 신청합니다.", para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("보호자 {{보호자서명}} (서명)", para_pr_id_ref=center)
    _gap(doc)
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"신청강좌": {"머리": 신청강좌}}}


출석 = ["번호", "학년반", "성명", "1회", "2회", "3회", "4회", "5회", "6회", "7회", "8회", "비고"]


def 출석부(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "방과후학교 출석부")
    칸 = _pairs(doc, ["강좌명", "강사", "운영 기간", "요일·시간", "장소", "회차별 일자"])
    _gap(doc)
    _roster(doc, 출석, blank_rows=10, weights=[1, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 2])
    _gap(doc)
    doc.add_paragraph("출석 ○, 결석 ×, 지각 △, 조퇴 ◁")
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"수강생": {"머리": 출석}}}


def 운영일지(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "방과후학교 강좌 운영 일지")
    칸 = _pairs(doc, ["강좌명", "강사", "일자", "차시", "수업 시간", "출석 인원"])
    _gap(doc)
    칸 |= _box(doc, "수업 내용")
    _gap(doc)
    칸 |= _box(doc, "특이 사항", height=5000)
    _gap(doc)
    칸 |= _pairs(doc, ["확인자"])
    doc.save(out)
    return {"파일": out.name, "칸": 칸}


# ── 늘봄학교 ──────────────────────────────────────────────────────────────

늘봄프로그램 = ["순위", "프로그램명", "요일·시간", "대상", "비고"]


def 늘봄신청서(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "{{학년도}} 늘봄학교 참여 신청서")
    doc.add_paragraph("{{안내문}}")
    _gap(doc)
    칸 = _pairs(doc, ["학생 학년반", "학생 성명", "보호자 성명", "보호자 연락처", "비상 연락처"])
    _gap(doc, "희망 프로그램")
    _roster(doc, 늘봄프로그램, blank_rows=3, weights=[1, 3, 2, 2, 2])
    _gap(doc)
    칸 |= _pairs(doc, ["이용 시간", "귀가 방법", "귀가 동행인", "건강 유의 사항"])
    _gap(doc)
    doc.add_paragraph("위와 같이 늘봄학교 참여를 신청합니다.", para_pr_id_ref=center)
    doc.add_paragraph("{{작성일}}", para_pr_id_ref=center)
    doc.add_paragraph("보호자 {{보호자서명}} (서명)", para_pr_id_ref=center)
    doc.add_paragraph("{{학교명}}장 귀하", para_pr_id_ref=center)
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"희망프로그램": {"머리": 늘봄프로그램}}}


귀가 = ["번호", "학년반", "성명", "출석", "귀가 시간", "귀가 방법", "인계자", "확인"]


def 늘봄귀가기록(out: Path) -> dict:
    doc, title, center = _new()
    _title(doc, title, center, "늘봄학교 출석·귀가 확인 기록")
    칸 = _pairs(doc, ["일자", "교실·프로그램", "담당자"])
    _gap(doc)
    _roster(doc, 귀가, blank_rows=15, weights=[1, 2, 2, 1, 2, 2, 2, 1])
    _gap(doc)
    doc.add_paragraph("귀가 방법: 보호자 동행, 혼자 귀가(동의서 있음), 지정 동행인")
    _gap(doc)
    칸 |= _pairs(doc, ["특이 사항"])
    doc.save(out)
    return {"파일": out.name, "칸": 칸, "명단": {"귀가": {"머리": 귀가}}}


KITS = {
    "교권보호": ("교육활동 침해 사안(표준 견본)", {"사안보고서": 사안보고서, "사실확인서": 사실확인서, "보호조치기록": 보호조치기록,
                                            "민원대응기록": 민원대응기록}),
    "상담기록": ("학생·학부모 상담 기록(표준 견본)", {"상담일지": 상담일지, "상담누가기록": 상담누가기록, "상담신청서": 상담신청서,
                                        "선택과목상담": 선택과목상담}),
    "방과후": ("방과후학교 서식(표준 견본)", {"수강신청서": 수강신청서, "출석부": 출석부, "운영일지": 운영일지,
                                 "늘봄신청서": 늘봄신청서, "늘봄귀가기록": 늘봄귀가기록}),
}


def make_kit(name: str, kit_dir: str | Path) -> None:
    root = Path(kit_dir)
    root.mkdir(parents=True, exist_ok=True)
    title, makers = KITS[name]
    forms = {form: make(root / f"{form}.hwpx") for form, make in makers.items()}
    kit = {"이름": title,
           "설명": "합성 견본 서식 — 학교는 자기 교육청·학교 서식을 등록해 같은 칸 이름에 짝지어 쓴다.",
           "서식": forms}
    (root / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(kits_root: str) -> None:
    for name in KITS:
        make_kit(name, Path(kits_root) / name)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/kits")
