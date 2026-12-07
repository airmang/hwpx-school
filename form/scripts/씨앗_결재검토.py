"""합성 견본 — 결재 전 검토(form_kit review)가 무엇을 잡는지 보여 주는 '틀린 곳이 있는 받은 공문'을 새로 만든다.

    cd form && uv run python scripts/씨앗_결재검토.py kits/결재검토

실제 공문·기관·학생을 쓰지 않는다. 기관은 '가상교육지원청', 사람은 홍길동·김철수 같은 본보기 이름, 전화·주민번호는
가짜 값이다. 틀린 곳(요일·번호 차례·끝 표시·날짜 꼴·금액 쉼표·합계·개인정보·맞춤법과 공문 표기)은 일부러 넣었다 — 테스트가 그 수를 센다.
다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
FILE = "견본_검토할공문.hwpx"


def 견본(out: Path) -> Path:
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    for line in [
        "가상교육지원청",
        "수신  수신자 참조",
        "(경유)",
        "제목  2027학년도 학부모 상담 주간 운영 안내",
        "",
        "1. 관련: 가상교육지원청 학생지원과-1234(2027. 2. 15.)",
        "2. 2027학년도 학부모 상담 주간을 다음과 같이 운영하오니 각 학교에서는 협조하여 주시기 바랍니다.",
        "  가. 기간: 2027. 3. 22.(화) ~ 3. 26.(목)",          # 22일은 월요일, 26일은 금요일
        "  다. 방법: 대면 또는 전화 상담",                      # 나. 를 건너뜀
        "  라. 결과 제출: 2027-04-01까지 업무포털 제출",         # 날짜 꼴
        "  마. 기록: 상담 내용에대한 기록은 일일히 남기고, 상담은 오후 4시 30분까지 진행되어집니다.",  # 표기 4곳
        "3. 소요 예산: 학교당 150000원(학교운영비)",             # 금액 쉼표
        "4. 문의: 담당 장학사 홍길동(010-1234-5678)",           # 개인 휴대전화
        "5. 상기 일정은 학교 사정에 따라 변경될수 있음.",          # 표기 2곳(쉬운 말·띄어쓰기)
        "",
    ]:
        doc.add_paragraph(line)
    t = doc.add_table(5, 4)
    for r, row in enumerate([["학년", "1학기", "2학기", "계"],
                             ["1학년", "120", "115", "235"],
                             ["2학년", "130", "128", "268"],   # 130 + 128 = 258 — 일부러 틀림
                             ["3학년", "110", "106", "216"],
                             ["계", "360", "349", "709"]]):
        for c, v in enumerate(row):
            t.set_cell_text(r, c, v)
    doc.add_paragraph("")
    doc.add_paragraph("붙임  상담 신청 명단")                   # 부수·마침표 없음
    s = doc.add_table(3, 4)
    for r, row in enumerate([["번호", "성명", "주민등록번호", "연락처"],
                             ["1", "김철수", "010101-3000000", "010-0000-0000"],
                             ["2", "이○○", "", ""]]):
        for c, v in enumerate(row):
            s.set_cell_text(r, c, v)
    doc.add_paragraph("")
    doc.add_paragraph("가상교육지원청교육장")                    # 끝. 없음
    doc.add_paragraph("시행  학생지원과-2000 (2027. 3. 2.)  공개")
    doc.save(out)
    return out


def main(out_dir: str) -> None:
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    견본(d / FILE)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "kits/결재검토")
