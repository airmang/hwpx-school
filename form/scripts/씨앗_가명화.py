"""합성 견본 — 학생 개인정보 가명화(form_kit pseudonymize)가 무엇을 바꾸는지 보여 주는 '실명이 든 사안 기록'을 새로 만든다.

    cd form && uv run python scripts/씨앗_가명화.py kits/가명화

실제 학교·학생을 쓰지 않는다. 학교는 '가상중학교', 사람은 홍길동·김철수·이영희·박보호 같은 본보기 이름,
주민등록번호·전화·주소는 가짜 값이다. 표(명단 열·이름표 칸)와 본문, 머리말에 일부러 흩어 넣었다 — 테스트가 그 수를 센다.
다시 돌려도 같은 바이트가 나오게 seed·시각을 고정한다.
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

_고정_시각 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
FILE = "견본_가명화할문서.hwpx"


def 견본(out: Path) -> Path:
    doc = HwpxDocument.new(seed=0, now=_고정_시각)
    doc.add_paragraph("가상중학교 학교폭력 사안 기록(합성 견본)")
    doc.add_paragraph("")
    t = doc.add_table(3, 4)
    for r, row in enumerate([["작성자", "최담임", "작성일", "2027. 4. 2."],
                             ["성명", "홍길동", "주민등록번호", "140101-3000000"],
                             ["주소", "가상시 가상구 가상로 12", "연락처", "010-0000-0001"]]):
        for c, v in enumerate(row):
            t.set_cell_text(r, c, v)
    doc.add_paragraph("")
    doc.add_paragraph("관련학생")
    s = doc.add_table(4, 4)
    for r, row in enumerate([["구분", "학년반", "성명", "보호자 연락처"],
                             ["피해학생", "1-3", "홍길동", "010-0000-0002"],
                             ["가해학생", "1-5", "김철수", "010-0000-0003"],
                             ["목격학생", "1-3", "이○○", ""]]):
        for c, v in enumerate(row):
            s.set_cell_text(r, c, v)
    doc.add_paragraph("")
    for line in [
        "1. 사안 개요: 2027. 4. 1. 점심시간에 가해학생 김철수가 피해학생 홍길동의 가방을 던졌다고 함.",
        "2. 목격학생 이영희는 상담실에서 진술함. 길동이는 많이 놀란 상태임.",
        "3. 보호자 박보호(010-0000-0004)에게 전화로 알림. 담당: 최담임 교사(gildong@example.com).",
        "4. 학생 운영위원회와 무관함.",
    ]:
        doc.add_paragraph(line)
    doc.save(out)
    return out


def main(out_dir: str) -> None:
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    견본(d / FILE)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "kits/가명화")
