"""씨앗 견본 — kits/standard/견본.hwpx 를 python-hwpx 기본 템플릿에서 새로 만든다.

    uv run python scripts/씨앗_견본.py

어느 기관·학교의 문서도 가공하지 않는다. 기본 템플릿에 보고서 꼴(제목, 날짜, 장 제목 띠,
□·ㅇ·-·※ 위계)을 자리표시와 함께 얹는다. 실제 학교 서식은 이 파일이 아니라 사용자가
한/글에서 자리표시를 적은 자기 견본으로 등록한다(스킬 `skills/report` 참고).

만든 뒤 `uv run python -m report_kit register kits/standard/견본.hwpx kits/standard` 로
킷을 다시 수확한다.
"""

from __future__ import annotations

import sys
from pathlib import Path

from hwpx import HwpxDocument

_고정_시각 = __import__("datetime").datetime(2026, 1, 1, tzinfo=__import__("datetime").timezone.utc)

킷 = Path(__file__).resolve().parents[1] / "kits" / "standard"

DOTUM, BATANG = "0", "1"  # 기본 템플릿 글꼴 id
띠색 = "#2E4A7D"  # 합성 씨앗의 남색 — 실제 색은 각 견본이 정한다
선색 = "#2E4A7D"

# 글자 크기(pt) — 학교 내부 운영·추진 계획서 기준(본문 ㅇ 12pt). 결재용 대외 보고서처럼 더 큰 글씨가
# 필요하면 이 값을 키우거나 자기 학교 견본을 등록한다. 내어쓰기는 아래 _내어()가 크기에 맞춰 다시 잰다.
크기 = {"표제": 18, "날짜": 13, "띠": 14, "1단계": 13, "2단계": 12, "3단계": 11, "참고": 10, "표": 10}

# 행이 늘어나는 표 — 머리 행 + 자리표시 행(계획의 rows 하나당 한 줄로 복제된다) [+ 합계 행].
# 열 이름·폭 비율. 실제 학교 표는 각 견본이 정한다.
표들 = {
    "일정표": [("시기", "시기", 3), ("추진 내용", "내용", 10), ("담당", "담당", 3)],
    "예산표": [("항목", "항목", 4), ("산출 근거", "산출근거", 8), ("금액(원)", "금액", 4), ("비고", "비고", 3)],
    "실적표": [("구분", "구분", 4), ("계획", "계획", 5), ("실적", "실적", 5), ("비고", "비고", 3)],
}
머리색 = "#E7EBF3"  # 합성 씨앗의 옅은 남색 머리 행
사진틀색 = "#F2F2F2"  # 사진을 받지 않은 자리는 옅은 회색 틀로 남는다(한/글에서 넣으시게)


def _mm(값: float) -> int:
    return round(값 * 7200 / 25.4)


def _png(가로: int, 세로: int, 색: tuple[int, int, int]) -> bytes:
    """한 색 PNG(합성 예시 사진) — 외부 라이브러리 없이, 다시 만들어도 같은 바이트."""
    import struct
    import zlib

    def 조각(종류: bytes, 내용: bytes) -> bytes:
        return struct.pack(">I", len(내용)) + 종류 + 내용 + struct.pack(">I", zlib.crc32(종류 + 내용) & 0xFFFFFFFF)

    줄 = b"\0" + bytes(색) * 가로
    return (b"\x89PNG\r\n\x1a\n" + 조각(b"IHDR", struct.pack(">IIBBBBB", 가로, 세로, 8, 2, 0, 0, 0))
            + 조각(b"IDAT", zlib.compress(줄 * 세로, 9)) + 조각(b"IEND", b""))


def _예시그림(폴더: Path) -> None:
    """예시 계획이 쓰는 합성 그림 — 가로 사진·세로 사진·로고. 실제 사진은 저장소에 넣지 않는다."""
    폴더.mkdir(parents=True, exist_ok=True)
    (폴더 / "활동1.png").write_bytes(_png(400, 300, (0x9F, 0xB8, 0xD9)))
    (폴더 / "활동2.png").write_bytes(_png(300, 400, (0xB9, 0xD9, 0xA8)))
    (폴더 / "활동3.png").write_bytes(_png(400, 300, (0xE8, 0xC8, 0x9C)))
    (폴더 / "로고.png").write_bytes(_png(200, 200, (0x2E, 0x4A, 0x7D)))

# 부호+빈칸 폭(HWPUNIT, 실렌더로 맞춘 값)과 그때의 글자 크기 — 크기를 바꾸면 비례해 줄인다.
_내어기준 = {"2단계": (2000, 14), "3단계": (1100, 13), "참고": (1600, 12)}


def _내어(역할: str) -> int:
    폭, 기준 = _내어기준[역할]
    return round(폭 * 크기[역할] / 기준)


def _문단모양(doc: HwpxDocument, 왼쪽: int, 내어: int, 줄: int, 위: int = 0, 정렬: str = "JUSTIFY",
            다음과함께: bool = False) -> str:
    """기본 문단 모양(0번)에서 정렬·왼쪽 여백·내어쓰기·줄간격·문단 위 간격을 바꾼 모양 (HWPUNIT).
    다음과함께 = 한/글 '다음 문단과 함께'(제목이 쪽 끝에 혼자 남지 않게)."""

    return doc.styles.ensure_paragraph_format(
        base_para_pr_id_ref=0, alignment=정렬, margins={"left": 왼쪽, "intent": 내어, "prev": 위}, line_spacing=줄,
        break_setting={"keep_with_next": True} if 다음과함께 else None,
    )


def _문단(doc: HwpxDocument, 글: str, 글자: str, 문단: str | None = None):
    return doc.add_paragraph(글, char_pr_id_ref=글자, para_pr_id_ref=문단, inherit_style=False)


# 표 칸 위아래 여백(HWPUNIT) — 기본 141(0.5mm)은 글이 선에 닿아 보인다. 줄 표는 1mm, 제목을 담은 한 칸 상자는 1.5mm.
칸여백, 상자여백 = 283, 425


def _위아래여백(table, 값: int) -> None:
    """표의 칸 안쪽 여백에서 위아래만 바꾼다(좌우는 그대로)."""
    table.set_in_margins(top=값, bottom=값)


def _칸(table, 행: int, 열: int, 글: str, 글자: str, 문단: str | None = None) -> None:
    table.cell(행, 열).text = 글
    for p in table.cell(행, 열).paragraphs:
        if 문단 is not None:
            p.para_pr_id_ref = 문단
        for run in p.runs:
            run.char_pr_id_ref = 글자


def main(out_dir: str | Path | None = None) -> None:
    out = Path(out_dir) if out_dir else 킷
    doc = HwpxDocument.new(seed=0, now=_고정_시각)  # 다시 돌려도 같은 견본(바이트)
    글자 = {
        "표제": doc.styles.ensure_run(bold=True, size=크기["표제"], font="함초롬돋움"),
        "날짜": doc.styles.ensure_run(bold=True, size=크기["날짜"], font="함초롬바탕"),
        "띠번호": doc.styles.ensure_run(bold=True, size=크기["띠"], color="#FFFFFF", font="함초롬돋움"),
        "띠제목": doc.styles.ensure_run(bold=True, size=크기["띠"], font="함초롬돋움"),
        "1단계": doc.styles.ensure_run(bold=True, size=크기["1단계"], font="함초롬돋움"),
        "2단계": doc.styles.ensure_run(size=크기["2단계"], font="함초롬바탕"),
        "3단계": doc.styles.ensure_run(size=크기["3단계"], font="함초롬바탕"),
        "참고": doc.styles.ensure_run(size=크기["참고"], font="함초롬바탕"),
        "간격": doc.styles.ensure_run(size=6),
        "띠간격": doc.styles.ensure_run(size=10),
        "표머리": doc.styles.ensure_run(bold=True, size=크기["표"], font="함초롬돋움"),
        "표": doc.styles.ensure_run(size=크기["표"], font="함초롬바탕"),
        "조직위": doc.styles.ensure_run(bold=True, size=크기["표"], color="#FFFFFF", font="함초롬돋움"),
    }
    문단 = {
        "가운데": _문단모양(doc, 0, 0, 160, 0, "CENTER"),
        "1단계": _문단모양(doc, 0, 0, 160, 400, 다음과함께=True),
        "붙임": _문단모양(doc, 0, 0, 160, 0, 다음과함께=True),  # 띠·□ 위 빈 줄, 띠 문단
        # 한/글은 첫 줄을 left에서, 둘째 줄부터 left+|내어쓰기|에서 시작한다(실렌더 확인).
        # 내어쓰기 = 부호와 뒤 빈칸 폭 → 둘째 줄이 내용 첫 글자에 맞는다. -·※ 는 ㅇ 내용 아래에서 시작.
        "2단계": _문단모양(doc, 700, -_내어("2단계"), 160, 200),
        "3단계": _문단모양(doc, 700 + _내어("2단계"), -_내어("3단계"), 160, 100),
        "참고": _문단모양(doc, 700 + _내어("2단계"), -_내어("참고"), 150, 0),
    }
    띠채움 = doc.styles.ensure_border_fill(border_color=띠색, fill_color=띠색)
    띠선 = doc.styles.ensure_border_fill(border_color=선색, active_borders=("top", "bottom"))
    표제선 = doc.styles.ensure_border_fill(border_color=선색, border_width_mm=0.7, active_borders=("top", "bottom"))
    빈칸 = doc.styles.ensure_border_fill(border_color="#FFFFFF", active_borders=())
    표선 = doc.styles.ensure_border_fill(border_color="#000000")
    머리칸 = doc.styles.ensure_border_fill(border_color="#000000", fill_color=머리색)
    사진틀 = doc.styles.ensure_border_fill(border_color="#000000", fill_color=사진틀색)

    # 제목표 — 위아래 굵은 선 사이에 두 줄 제목
    표제 = doc.add_table(1, 1)
    표제.set_cell_border_fill(0, 0, 표제선)
    _위아래여백(표제, 상자여백)
    셀 = 표제.cell(0, 0)
    셀.text = "{{표제.위}}"
    셀.add_paragraph("{{표제.아래}}")
    for p in 셀.paragraphs:
        p.para_pr_id_ref = 문단["가운데"]
        for run in p.runs:
            run.char_pr_id_ref = 글자["표제"]
    _문단(doc, "", 글자["간격"])
    _문단(doc, "{{날짜}}", 글자["날짜"], 문단["가운데"])

    # 쪽 나눔 — 표지 다음. 글이 없는 문단이 쪽을 넘긴다.
    _문단(doc, "", 글자["간격"])
    나눔 = _문단(doc, "{{쪽나눔}}", 글자["간격"])
    나눔.page_break = True

    # 장 제목 띠 — 색 채운 번호 칸 | 좁은 틈 | 아래위 선만 있는 제목 칸. 위 빈 줄이 앞 장과 띄운다.
    _문단(doc, "", 글자["띠간격"], 문단["붙임"])
    띠 = doc.add_table(1, 3, para_pr_id_ref=문단["붙임"])
    띠.set_column_widths([2, 0.3, 17])
    _위아래여백(띠, 칸여백)
    _칸(띠, 0, 0, "{{띠.번호}}", 글자["띠번호"], 문단["가운데"])
    _칸(띠, 0, 2, " {{띠.제목}}", 글자["띠제목"])
    띠.set_cell_border_fill(0, 0, 띠채움)
    띠.set_cell_border_fill(0, 1, 빈칸)
    띠.set_cell_border_fill(0, 2, 띠선)

    _문단(doc, "", 글자["간격"], 문단["붙임"])
    _문단(doc, "□ {{1단계}}", 글자["1단계"], 문단["1단계"])
    _문단(doc, "ㅇ {{2단계}}", 글자["2단계"], 문단["2단계"])
    _문단(doc, "- {{3단계}}", 글자["3단계"], 문단["3단계"])
    _문단(doc, "※ {{참고}}", 글자["참고"], 문단["참고"])

    # 행이 늘어나는 표 셋. 위 빈 줄이 앞 항목과 띄운다.
    for 이름, 열들 in 표들.items():
        _문단(doc, "", 글자["간격"])
        합계 = 이름 == "예산표"
        표 = doc.add_table(3 if 합계 else 2, len(열들), border_fill_id_ref=표선)
        표.set_column_widths([폭 for _, _, 폭 in 열들])
        _위아래여백(표, 칸여백)
        for 열, (머리, 칸, _) in enumerate(열들):
            _칸(표, 0, 열, 머리, 글자["표머리"], 문단["가운데"])
            표.set_cell_border_fill(0, 열, 머리칸)
            _칸(표, 1, 열, "{{" + f"{이름}.{칸}" + "}}", 글자["표"], 문단["가운데"])
            if 합계:
                표.set_cell_border_fill(2, 열, 머리칸)
        if 합계:
            금액열 = [칸 for _, 칸, _ in 열들].index("금액")
            for 열 in range(len(열들)):
                _칸(표, 2, 열, "", 글자["표머리"], 문단["가운데"])
            _칸(표, 2, 금액열, "{{예산표.합계}}", 글자["표머리"], 문단["가운데"])
            _칸(표, 2, 0, "합계", 글자["표머리"], 문단["가운데"])
            표.merge_cells(2, 0, 2, 금액열 - 1)
        표.set_header_rows(1)

    # 사진 틀 — 사진 두 장 나란히(칸 높이 60mm) + 아래 설명 줄. 사진은 만들 때 칸 안에 비율을 지켜 들어간다.
    # 사진이 셋 이상이면 이 표가 두 장씩 이어지고, 홀수 마지막 한 장은 오른쪽 열을 지워 가운데 크게 놓인다.
    _문단(doc, "", 글자["간격"])
    사진 = doc.add_table(2, 2, border_fill_id_ref=표선)
    for 열 in range(2):
        _칸(사진, 0, 열, "{{" + f"사진.그림{열 + 1}" + "}}", 글자["표"], 문단["가운데"])
        사진.set_cell_border_fill(0, 열, 사진틀)
        사진.cell(0, 열).vertical_alignment = "CENTER"
        _칸(사진, 1, 열, "{{" + f"사진.설명{열 + 1}" + "}}", 글자["표"], 문단["가운데"])
    사진.set_row_height(0, _mm(60))
    사진.set_row_height(1, _mm(7))

    # 로고 — 테두리 없는 한 칸 틀(가로 40mm·세로 20mm, 가운데). 로고 그림이 이 안에 비율을 지켜 들어간다.
    _문단(doc, "", 글자["간격"])
    로고 = doc.add_table(1, 1, border_fill_id_ref=빈칸, para_pr_id_ref=문단["가운데"])
    로고.set_width(_mm(40))
    로고.set_row_height(0, _mm(20))
    _칸(로고, 0, 0, "{{로고.그림}}", 글자["표"], 문단["가운데"])

    # 조직도 — 맨 위(위원장)·가운데(부위원장) 칸은 아래 부서 열 전체에 걸치고, 부서 열은 계획의 columns 수만큼
    # 늘어난다. 가운데를 주지 않으면 그 행이 지워진다. 사람은 줄바꿈마다 한 줄.
    _문단(doc, "", 글자["간격"])
    조직 = doc.add_table(4, 1, border_fill_id_ref=표선)
    _위아래여백(조직, 칸여백)
    _칸(조직, 0, 0, "{{조직도.위}}", 글자["조직위"], 문단["가운데"])
    조직.set_cell_border_fill(0, 0, 띠채움)
    _칸(조직, 1, 0, "{{조직도.가운데}}", 글자["표머리"], 문단["가운데"])
    조직.set_cell_border_fill(1, 0, 머리칸)
    _칸(조직, 2, 0, "{{조직도.부서}}", 글자["표머리"], 문단["가운데"])
    조직.set_cell_border_fill(2, 0, 머리칸)
    _칸(조직, 3, 0, "{{조직도.사람}}", 글자["표"], 문단["가운데"])
    for 행, 높이 in enumerate((9, 8, 8, 12)):
        조직.set_row_height(행, _mm(높이))
    for 행 in range(4):
        조직.cell(행, 0).vertical_alignment = "CENTER"

    out.mkdir(parents=True, exist_ok=True)
    doc.save(str(out / "견본.hwpx"))
    _예시그림(out / "예시그림")
    doc.close()
    print(out / "견본.hwpx")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
