"""학교폭력 사안처리 견본 — 실제 교육청 서식(충청북도교육청 기준 빈 양식, MIT)에 채울 자리만 표시해 킷을 만든다.

    cd form && uv run python scripts/씨앗_학교폭력.py <빈양식 폴더> kits/학교폭력

<빈양식 폴더>에는 아래 `원본` 파일 다섯 개가 있어야 한다(출처·커밋은 kits/학교폭력/출처.md). 서식 모양(표·병합·결재·
문구)은 원본 그대로 두고, 칸이 아닌 글 속 자리(사안번호·날짜·학교명·□ 표시)만 {{자리표시}}로 바꾼다. 빈 값이면 원래 글이
남도록 kit.json "기본값"에 원래 글을 적는다. 칸(이름표 옆·아래 빈 칸)은 kit.json "칸"의 길로 채운다.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from hwpx.document import HwpxDocument

# 서식 이름 → (원본 파일, [(찾을 글, 바꿀 글, 정규식?, 한 번만?, 빈 값일 때 남길 원래 글)])
원본 = {
    "사안접수보고서": ("사안접수_빈양식.hwpx", [
        ("OO고-2026- ", "{{사안번호}}", False, False, "OO고-2026- "),
        ("OO고등학교", "{{학교명}}", False, False, "OO고등학교"),
        ("조사관 배정 요청 □", "조사관 배정 요청 {{조사관배정요청}}", False, False, "□"),
        ("학교 자체 조사 □", "학교 자체 조사 {{학교자체조사}}", False, False, "□"),
        (r"^시행$", "{{즉시분리시행}}시행", True, False, None),
        (r"^미시행\(", "{{즉시분리미시행}}미시행(", True, False, None),
        ("(         )일", "({{분리기간}})일", False, False, "         "),
        ("반대의사 표명[    ]", "반대의사 표명[{{미시행사유_반대의사}}]", False, False, "    "),
        ("교육활동 중이 아님[    ]", "교육활동 중이 아님[{{미시행사유_교육활동아님}}]", False, False, "    "),
        ("이미 분리됨[    ]", "이미 분리됨[{{미시행사유_긴급선도}}]", False, False, "    "),
        ("재학 중임 등 [     ]", "재학 중임 등 [{{미시행사유_타학교}}]", False, False, "     "),
        ("않은 경우 [     ]", "않은 경우 [{{미시행사유_교외체험}}]", False, False, "     "),
        *[(f"□{t}", f"{{{{유형_{t}}}}}{t}", False, False, "□")
          for t in ("폭행", "언어폭력", "따돌림", "강요", "사이버폭력", "금품갈취", "기타", "아동학대", "성폭력")],
    ]),
    "전담기구심의결과보고서": ("전담기구심의_빈양식.hwpx", [
        ("OO고-2026- 호", "{{사안번호}}", False, False, "OO고-2026- 호"),
        ("OO고-2026-  호", "{{사안번호}}", False, False, "OO고-2026-  호"),
        ("2026년   월   일 (  요일)", "{{심의일시}}", False, False, "2026년   월   일 (  요일)"),
        ("장    소 : ", "장    소 : {{장소}}", False, False, None),
        ("참 석 자 : ", "참 석 자 : {{참석자}}", False, False, None),
        (r"^    • $", "    • {{조사내용}}", True, True, None),
        (r"^    • $", "    • {{결정사항}}", True, True, None),
    ]),
    "자체해결결과보고서": ("자체해결종결_빈양식.hwpx", [
        ("OO고-2026-  호", "{{사안번호}}", False, False, "OO고-2026-  호"),
        ("2026년  월   일", "{{보고일}}", False, False, "2026년  월   일"),
        ("OO고등학교", "{{학교명}}", False, False, "OO고등학교"),
    ]),
    "자체해결동의서": ("자체해결동의서_빈양식.hwpx", [
        ("OO고-2026-OO", "{{사안번호}}", False, False, "OO고-2026-OO"),
        ("2026년   월   일", "{{작성일}}", False, False, "2026년   월   일"),
        ("OO고등학교", "{{학교명}}", False, False, "OO고등학교"),
    ]),
    "종결동의서": ("종결동의서_빈양식.hwpx", [
        ("OO고-20○○-○○", "{{사안번호}}", False, False, "OO고-20○○-○○"),
        ("2026년   월   일", "{{작성일}}", False, False, "2026년   월   일"),
        ("OO학교", "{{학교명}}", False, False, "OO학교"),
    ]),
}

_관련학생 = {f"관련학생{i}_{k}": f"{lab}[{i}] > down"
          for i in range(1, 5) for k, lab in (("소속학교", "소속학교"), ("학년반번호", "학년/반/번호"),
                                              ("성명", "학생이름"), ("보호자", "보호자이름"))}
_동의학생 = lambda n: {f"관련학생{i}_{k}": f"{lab}[{i}] > down"  # noqa: E731
                    for i in range(1, n + 1) for k, lab in (("소속학교", "소속학교"), ("학년반", "학년/반"), ("성명", "학생성명"))}

칸 = {
    "사안접수보고서": {
        "교감성명": "성명[1] > right", "교감휴대전화": "휴대전화[1] > right",
        "담당자성명": "성명[2] > right", "담당자휴대전화": "휴대전화[2] > right",
        "접수일시": "접수일시 > right", "신고자": "신고자\n(성명, 신분) > right", "접수경로": "접수·인지 경로 > right",
        "접수자": "접수자·인지자\n(성명, 신분) > right", "가해학생제2호조치": "가해학생 제2호 조치 시행 > right",
        "사실확인_관련학생": "관련학생[1] > right", "사실확인_일시": "일시 > right", "사실확인_장소": "장소 > right",
        "사실확인_내용": "내용 > right", "기타사항": "기타 사항 > right",
        "타학교명": "관련학교명 > right", "타학교통보": "통보여부 > right",
        "면담가능시간_피해": "피해 관련 > right", "면담가능시간_가해": "가해 관련 > right",
    },
    "전담기구심의결과보고서": {
        "요건_진단서": "1. 2주 이상의 신체적·정신적 치료를 요하는 진단서를 발급받지 않은 경우 > right",
        "요건_재산피해": "2. 재산상 피해가 없거나 즉각 복구된 경우(추후 재산상 피해를 복구해 줄 것을 확인한 경우) > right",
        "요건_지속성": "3. 학교폭력이 지속적이지 않은 경우 > right",
        "요건_보복": "4. 학교폭력에 대한 신고, 진술, 자료제공 등에 대한 보복행위가 아닌 경우 > right",
        "동의서제출": "※ 학교장 자체 해결 동의서 제출 여부 > right",
    },
    "자체해결결과보고서": {
        **_관련학생,
        "사안조사내용": "사안 조사 내용 > right",
        "아닌사안_오인신고": "1. 제3자가 신고한 사안에 대한 조사결과, 학교폭력이 아니었던 경우 (오인신고) > right",
        "아닌사안_의심사안": "2. 학교폭력 의심사안(담임교사 관찰로 인한 학교폭력 징후 발견 등)에 대한 조사 결과, 학교폭력이 아니었던 경우 > right",
        "아닌사안_스스로인정": "3. 피해학생(보호자)이 신고한 사안에서 피해학생(보호자)이 오인신고였음을 스스로 인정하고, 조사 결과 학교폭력이 아니었던 경우 > right",
        "종결처리사안": "학교장 종결처리 사안 ( ) > right",
        "관계회복프로그램": "관계회복 프로그램 운영 > right",
    },
    "자체해결동의서": {**_동의학생(2), "사안조사내용": "사안 조사 내용 > right"},
    "종결동의서": {**_동의학생(3), "사안조사내용": "사안 조사 내용 > right"},
}

# 원본 빈 양식이 쪽보다 조금 길어 끝의 날짜·학교장 상자만 2쪽으로 넘어가는 서식(한/글 2024 렌더 확인) — 빈 글 칸 높이를 줄인다.
# 서식 이름 → (이름표, 줄일 높이 HWPUNIT). 칸은 글이 차면 한/글이 다시 늘린다.
줄임 = {"자체해결결과보고서": ("사안 조사 내용", 6400)}


def _shrink_row(doc: HwpxDocument, label: str, by: int) -> None:
    table = next(t for t in doc.tables.with_nested
                 if any(p.is_anchor and p.cell.text == label for row in t.cell_map for p in row))
    row = next(r for r, cells in enumerate(table.cell_map) if any(p.is_anchor and p.cell.text == label for p in cells))
    for pos in table.cell_map[row]:
        if pos.is_anchor and pos.row == row:
            pos.cell.set_size(height=pos.cell.height - by)
    sz = table.element.find("{http://www.hancom.co.kr/hwpml/2011/paragraph}sz")
    sz.set("height", str(int(sz.get("height")) - by))


# 사안접수 보고서는 22행 큰 표가 두 쪽에 걸친다. 값을 넣으면 1쪽 끝에 둘째 쪽 '관련학생' 표 머리 윗줄만 걸리고 아랫줄은
# 2쪽으로 넘어간다(두 줄 병합 머리라 칸 단위 나눔이 행을 가름 — 한/글 2024 렌더 확인). '사실 확인 내용' 블록 뒤에서 표를 둘로
# 나누고 뒤 표를 새 쪽에서 시작한다. 서식 이름 → 나눌 첫 행의 이름표.
나눔 = {"사안접수보고서": "관련학생"}
P = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


def _split_table(doc: HwpxDocument, label: str) -> None:
    import copy

    para = next(p for p in doc.sections[0].paragraphs
                if p.tables and any(pos.is_anchor and pos.cell.text == label and pos.column == 0
                                    for row in p.tables[0].cell_map for pos in row))
    table = para.tables[0]
    cut = next(r for r, row in enumerate(table.cell_map) if row[0].is_anchor and row[0].cell.text == label)
    tbl = table.element
    head = copy.deepcopy(para.element)  # 앞 표만 담은 새 문단을 앞에 둔다 — 뒤 문단의 [참고] 상자 등은 그대로
    for run in head.findall(f"{P}run"):
        if run.find(f"{P}tbl") is None:
            head.remove(run)
        else:
            for child in list(run):
                if child.tag != f"{P}tbl":
                    run.remove(child)
    for seg in head.findall(f"{P}linesegarray"):
        head.remove(seg)
    head_tbl = head.find(f"{P}run/{P}tbl")
    head_tbl.set("id", str(int(tbl.get("id")) + 1))

    def keep(t, rows):
        trs = t.findall(f"{P}tr")
        height = 0
        for i, tr in enumerate(trs):
            if i not in rows:
                t.remove(tr)
                continue
            for addr in tr.iter(f"{P}cellAddr"):
                if addr.getparent().getparent() is tr:
                    addr.set("rowAddr", str(int(addr.get("rowAddr")) - rows.start))
            height += min(int(tc.find(f"{P}cellSz").get("height")) for tc in tr.findall(f"{P}tc")
                          if tc.find(f"{P}cellSpan").get("rowSpan") == "1")
        t.set("rowCnt", str(len(rows)))
        t.find(f"{P}sz").set("height", str(height))

    n = int(tbl.get("rowCnt"))
    keep(head_tbl, range(0, cut))
    keep(tbl, range(cut, n))
    para.element.addprevious(head)
    para.element.set("pageBreak", "1")


명단 = {"사안접수보고서": {"관련학생": {"머리": ["학교명", "학번", "성명", "성별", "보호자 통보여부", "비고"]}}}

# 따라 채우기(form_kit/derive.py) — 보기 글이 고등학교를 박아 두어(OO고등학교, OO고-2026-) 학교급·학교명만 주면 맞춘다.
따라채움 = [{"자리": "학교명", "틀": "OO{학교급|학교급}"},
        {"자리": "사안번호", "바꿈": {"OO고": "{학교명|약칭}"}}]


def make(src_dir: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    kit = {"이름": "학교폭력 사안처리(충청북도교육청 서식 기준)",
           "설명": "실제 교육청 빈 양식에 채울 자리만 표시한 견본. 다른 시·도는 자기 교육청 서식을 등록해 같은 칸 이름에 짝지어 쓴다.",
           "출처": "출처.md", "따라채움": 따라채움, "서식": {}}
    for name, (file, pairs) in 원본.items():
        doc = HwpxDocument.open(str(src_dir / file))
        defaults: dict[str, str] = {}
        for find, put, regex, once, default in pairs:
            n = doc.text.replace(find, put, regex=regex, everywhere=True, limit=1 if once else None)
            if not n:
                raise SystemExit(f"{name}: '{find}'를 찾지 못함")
            if default is not None:
                defaults[re.search(r"\{\{(.+?)\}\}", put).group(1)] = default
        if name in 나눔:
            _split_table(doc, 나눔[name])
        if name in 줄임:
            _shrink_row(doc, *줄임[name])
        doc.save(out_dir / f"{name}.hwpx")
        spec = {"파일": f"{name}.hwpx", "칸": 칸[name]}
        if name in 명단:
            spec["명단"] = 명단[name]
        if defaults:
            spec["기본값"] = dict(sorted(defaults.items()))
        kit["서식"][name] = spec
    (out_dir / "kit.json").write_text(json.dumps(kit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return kit


def main(src: str, out: str = "kits/학교폭력") -> None:
    make(Path(src), Path(out))


if __name__ == "__main__":
    main(*sys.argv[1:3])
