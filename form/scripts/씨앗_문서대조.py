"""합성 견본 — 두 문서 맞춰 보기(form_kit compare)와 공문 읽기(form_kit gist)가 무엇을 잡는지 보여 주는 문서 세 개.

    cd form && uv run python scripts/씨앗_문서대조.py kits/문서대조

실제 학교·기관·학생을 쓰지 않는다. 학교는 '가상중학교', 기관은 '가상교육지원청', 사람은 본보기 이름이다.
계획서와 결과보고서 사이에 일부러 어긋난 곳(끝나는 날·참가 인원·집행액·재료비·명단 이름 한 글자)을 넣었다 —
테스트가 그 수를 센다. 다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
PLAN, RESULT, LETTER = "견본_계획서.hwpx", "견본_결과보고서.hwpx", "견본_공문.hwpx"


def _table(doc: HwpxDocument, rows: list[list[str]]) -> None:
    t = doc.add_table(len(rows), len(rows[0]))
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            t.set_cell_text(r, c, v)


def _doc(lines: list[str]) -> HwpxDocument:
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    for line in lines:
        doc.add_paragraph(line)
    return doc


def 계획서(out: Path) -> Path:
    doc = _doc([
        "2027학년도 여름 과학 체험 캠프 운영 계획",
        "",
        "1. 목적: 탐구 활동으로 과학에 대한 흥미를 기른다.",
        "2. 기간: 2027. 7. 22.(목) ~ 7. 23.(금)",
        "3. 장소: 가상중학교 과학실",
        "4. 대상: 2학년 희망 학생 30명, 인솔 교사 2명",
        "5. 담당: 홍길동 교사",
        "6. 소요 예산: 1,500,000원(학교운영비)",
        "",
    ])
    _table(doc, [["항목", "산출 근거", "금액"],
                 ["강사료", "외부 강사 수당", "600,000원"],
                 ["재료비", "실험 재료 구입", "500,000원"],
                 ["간식비", "학생·교사 간식", "400,000원"],
                 ["계", "", "1,500,000원"]])
    doc.add_paragraph("")
    doc.add_paragraph("붙임  참가 학생 명단")
    _table(doc, [["번호", "성명", "학년"], ["1", "김가나", "2"], ["2", "이다라", "2"], ["3", "박마바", "2"]])
    doc.save(out)
    return out


def 결과보고서(out: Path) -> Path:
    doc = _doc([
        "2027학년도 여름 과학 체험 캠프 결과 보고",
        "",
        "1. 운영 기간: 2027. 7. 22.(목) ~ 7. 24.(토)",       # 계획은 7. 23.까지
        "2. 장소: 가상중학교 과학실",
        "3. 참가 인원: 2학년 학생 28명, 인솔 교사 2명",       # 계획은 30명
        "4. 담당: 홍길동 교사",
        "5. 집행액: 1,450,000원",                            # 계획은 1,500,000원
        "",
    ])
    _table(doc, [["항목", "예산", "집행액"],
                 ["강사료", "600,000원", "600,000원"],
                 ["재료비", "500,000원", "450,000원"],
                 ["간식비", "400,000원", "400,000원"],
                 ["계", "1,500,000원", "1,450,000원"]])
    doc.add_paragraph("")
    doc.add_paragraph("붙임  참가 학생 명단")
    _table(doc, [["번호", "성명", "학년"], ["1", "김가나", "2"], ["2", "이다라", "2"], ["3", "박마버", "2"]])  # 한 글자 다름
    doc.add_paragraph("")
    doc.add_paragraph("작성일: 2027. 7. 30.")
    doc.save(out)
    return out


def 공문(out: Path) -> Path:
    doc = _doc([
        "가상교육지원청",
        "수신  관내 중학교장",
        "(경유)",
        "제목  2027학년도 학생 독서 동아리 운영 계획 제출 안내",
        "",
        "1. 관련: 가상교육지원청 교육과-1001(2027. 2. 10.)",
        "2. 2027학년도 학생 독서 동아리 지원 사업을 다음과 같이 안내하오니, 운영을 희망하는 학교는 계획서를 제출하여 주시기 바랍니다.",
        "  가. 지원 대상: 관내 중학교 독서 동아리(학교당 1개, 동아리당 15명 이내)",
        "  나. 지원 금액: 동아리당 500,000원",
        "  다. 제출 기한: 2027. 3. 19.(금)까지",
        "  라. 제출 방법: 업무관리시스템 공문 제출(붙임 1 서식 사용)",
        "  마. 결과 보고: 2027. 12. 10.(금)까지 붙임 2 서식으로 제출",
        "3. 문의: 교육과 장학사 홍길동(000-000-0000)",
        "",
        "붙임  1. 독서 동아리 운영 계획서 1부.",
        "      2. 결과 보고서 서식 1부.  끝.",
        "",
        "가상교육지원청교육장",
        "시행  교육과-1200 (2027. 3. 2.)  공개",
    ])
    doc.save(out)
    return out


def main(out_dir: str) -> None:
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    계획서(d / PLAN)
    결과보고서(d / RESULT)
    공문(d / LETTER)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "kits/문서대조")
