"""계획 → hwpx. 스켈레톤(1단 머리 문단 + 2단 전환 문단) 위에 python-hwpx 로 쌓는다.
worksheet/backends/hwpx.py 의 `_셀` 순서 규칙(내용 먼저, 서식 나중)을 따른다."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from hwpx.document import HwpxDocument
from hwpx.experimental import estimate_layout

from assessment.blocks import InputError
from assessment.kit import Kit
from assessment.memo import add_answer_memo
from assessment.plan import CELL_ROLES, CellPlan, ColumnBreakPlan, ParaPlan, Plan, TablePlan, TitlePlan


#: 새로 생기는 문단·개체·메모 id 의 씨앗 — 같은 원고는 같은 id 로 만든다(python-hwpx `open(seed=)`).
_ID_SEED = 0


def _만든_시각() -> datetime | None:
    """메모 날짜. 재현 빌드(`SOURCE_DATE_EPOCH`)면 그 시각으로 고정하고, 아니면 None(지금 시각)."""
    값 = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    return datetime.fromtimestamp(int(값), timezone.utc) if 값.isdigit() else None



def _적는_순간() -> datetime:
    """산출물에 적는 순간 — `SOURCE_DATE_EPOCH`(재현 빌드·시험)가 있으면 그 시각, 없으면 지금(UTC)."""
    값 = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    return datetime.fromtimestamp(int(값), timezone.utc) if 값.isdigit() else datetime.now(timezone.utc)


class HwpxWriter:
    def __init__(self, kit: Kit) -> None:
        self.kit = kit
        self.doc = HwpxDocument.open(kit.skeleton, seed=_ID_SEED, now=_만든_시각())
        self.section = self.doc.sections[0]
        문단 = self.section.paragraphs
        assert len(문단) == 2, "스켈레톤은 문단 2개(1단 머리 + 2단 전환)여야 한다"
        # 제목·학번 줄은 1단 머리 문단과 2단 전환 문단 사이에 들어간다(_title).
        self._머리_문단, self._2단 = 문단
        self._단나눔_대기 = False
        self._메모_번호 = 0
        self._그림_캐시: dict[Path, str] = {}

    # --- 머리 ---------------------------------------------------------------
    def _title(self, plan: TitlePlan) -> None:
        k, 머리 = self.kit, self._머리_문단
        머리.para_pr_id_ref = k.para_pr["title"]
        # 제목(+부제)에 형광펜 하나 — 런을 넘으면 시작은 제목 런, 끝은 부제 런에 둔다(본체 #782 add_highlight start=·end=).
        # 형광펜 끝 뒤의 빈칸 하나는 마지막 런 글 끝에 붙는다(옛 꼴: markpenEnd 뒤 " ").
        시작 = len(머리.text)
        if plan.suffix:
            머리.add_run(plan.main, char_pr_id_ref=k.char_pr["title"])
            머리.add_run(plan.suffix + " ", char_pr_id_ref=k.char_pr["title_suffix"])
        else:
            머리.add_run(plan.main + " ", char_pr_id_ref=k.char_pr["title"])
        끝 = 시작 + len(plan.main) + len(plan.suffix or "")
        머리.add_highlight(color=k.furniture["titleMarkpen"], start=시작, end=끝)
        if plan.score:
            머리.add_run(plan.score, char_pr_id_ref=k.char_pr["score"])
        학번_줄 = self.doc.add_paragraph(k.furniture["idLine"], para_pr_id_ref=k.para_pr["id_line"], char_pr_id_ref=k.char_pr["note"])
        학번_줄.move_before(self._2단)

    # --- 본문 ---------------------------------------------------------------
    def _새_문단_표시(self, 전_개수: int) -> None:
        """이번 draw 로 생긴 첫 최상위 문단에 대기 중인 단 나눔을 건다."""
        if not self._단나눔_대기:
            return
        문단 = self.section.paragraphs
        if len(문단) > 전_개수:
            문단[전_개수].column_break = True
            self._단나눔_대기 = False

    def _para(self, plan: ParaPlan) -> None:
        k = self.kit
        첫 = plan.runs[0]
        p = self.doc.add_paragraph(첫.text, para_pr_id_ref=k.para_pr[plan.para], char_pr_id_ref=k.char_pr[첫.char])
        for r in plan.runs[1:]:
            앞_글 = p.text
            p.add_run(r.text, char_pr_id_ref=k.char_pr[r.char])
            if r.memo:
                if r.text and r.text in 앞_글:
                    raise InputError(f"정답 메모를 달 글 {r.text!r}이 문단 앞쪽에도 있다 — 메모 자리를 가를 수 없다")
                self._메모_번호 += 1
                add_answer_memo(self.doc, p, r.text, r.memo, kit=k)

    def _그림_id(self, path: Path) -> str:
        if path not in self._그림_캐시:
            self._그림_캐시[path] = self.doc.media.add_image(path.read_bytes(), "png").item_id
        return self._그림_캐시[path]

    def _셀(self, 표, r: int, c: int, 칸: CellPlan, 폭: int | None, 높이: int) -> None:
        k = self.kit
        보더, 파라, 캐릭, _ = CELL_ROLES[칸.role]
        if 칸.picture is not None:
            표.set_cell_text(r, c, "\n".join(["", *칸.lines]), split_paragraphs=True)
            표.cell(r, c).paragraphs[0].add_picture(self._그림_id(칸.picture.path), width=칸.picture.width, height=칸.picture.height)
        elif len(칸.lines) > 1:
            표.set_cell_text(r, c, "\n".join(칸.lines), split_paragraphs=True)
        else:
            # 밑줄 답칸의 밑줄은 칸 아래 테두리(borderFill underline)다 — 글자는 라벨뿐.
            표.set_cell_text(r, c, 칸.lines[0] if 칸.lines else "")
        표.set_cell_border_fill(r, c, k.border_fill[보더])
        표.cell(r, c).set_size(width=폭, height=높이)
        for i, 문단 in enumerate(표.cell(r, c).paragraphs):
            # 그림 문단(0번)은 role 대로 가운데, 캡션 문단(1번~)은 caption_para 가 있으면 그걸로.
            캡션_문단 = 칸.picture is not None and i > 0 and 칸.caption_para is not None
            문단.para_pr_id_ref = k.para_pr[칸.caption_para if 캡션_문단 else 파라]
            문단.char_pr_id_ref = k.char_pr[캐릭]

    def _table(self, plan: TablePlan) -> None:
        k = self.kit
        # 그림은 표보다 먼저, 위 행·왼쪽 칸부터 등록 — BinData 번호가 늘 같게.
        for 행 in plan.rows:
            for 칸 in 행:
                if 칸.picture is not None:
                    self._그림_id(칸.picture.path)
        표 = self.doc.add_table(
            len(plan.rows), len(plan.col_widths), width=plan.width,
            border_fill_id_ref=k.border_fill["box"], para_pr_id_ref=k.para_pr["body"],
        )
        # python-hwpx 는 표 바깥 여백을 0 으로 만든다 — 양식처럼 킷 값으로 사방을 채운다.
        바깥 = k.furniture["tableOutMargin"]
        표.set_out_margins(left=바깥, right=바깥, top=바깥, bottom=바깥)
        병합된: set[tuple[int, int]] = set()
        for r0, c0, r1, c1 in plan.merges:
            표.merge_cells(r0, c0, r1, c1)
            병합된 |= {(r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)} - {(r0, c0)}
        for r, 행 in enumerate(plan.rows):
            for c, 칸 in enumerate(행):
                if (r, c) in 병합된:
                    continue
                self._셀(표, r, c, 칸, *self._칸_크기(plan, r, c))

    def _행_높이(self, 칸: CellPlan) -> int:
        return self.kit.furniture["rowHeight"][CELL_ROLES[칸.role][3]]

    def _칸_크기(self, plan: TablePlan, r: int, c: int) -> tuple[int, int]:
        """(폭, 높이). 병합 칸은 가로로 덮은 열 폭의 합, 세로로 덮은 행 높이(병합 첫 열 칸의 역할대로)의 합."""
        for r0, c0, r1, c1 in plan.merges:
            if (r0, c0) == (r, c):
                폭 = sum(plan.col_widths[c0 : c1 + 1])
                return 폭, sum(self._행_높이(plan.rows[rr][c0]) for rr in range(r0, r1 + 1))
        return plan.col_widths[c], self._행_높이(plan.rows[r][c])

    def draw(self, plan: Plan) -> None:
        if isinstance(plan, TitlePlan):
            self._title(plan)
            return
        if isinstance(plan, ColumnBreakPlan):
            self._단나눔_대기 = True
            return
        전 = len(self.section.paragraphs)
        if isinstance(plan, ParaPlan):
            self._para(plan)
        elif isinstance(plan, TablePlan):
            self._table(plan)
        else:
            raise TypeError(f"그릴 수 없는 계획: {type(plan).__name__}")
        if plan.keep:
            self.section.paragraphs[-1].keep_with_next = True
        self._새_문단_표시(전)

    def _긴_표_나누기(self) -> None:
        """단 높이의 절반보다 긴 표는 단·쪽을 넘어 나뉘게 한다.

        '글자처럼 취급' 표는 한/글이 나누지 않는다 — 단보다 길면 종이 끝에서 잘려 뒷부분이 인쇄되지 않는다.
        상자 높이는 글이 몇 줄로 앉느냐에 달려 있어 조판 어림으로 잰다. 짧은 표는 그대로 한 덩어리다."""
        try:
            표들 = estimate_layout(self.doc).tables
        except Exception:  # 어림이 못 따라가는 문서는 전처럼 둔다
            return
        for 놓인 in 표들:
            if 놓인.table:
                continue  # 칸 안의 표
            구역 = self.doc.sections[놓인.section]
            쪽, 여백 = 구역.properties.page_size, 구역.properties.page_margins
            단_높이 = 쪽.height - (여백.top + 여백.bottom + 여백.header + 여백.footer)
            if sum((행.height or 0) for 행 in 놓인.rows if not 행.repeated) * 2 > 단_높이:
                문단 = 구역.paragraphs[놓인.paragraph]
                # 답칸까지 묶어 두면 한 단에 드는 상자는 문항째 다음 단으로 가고 앞 단이 빈다(한/글 2024 실측).
                문단.keep_with_next = False
                표 = 문단.tables[0]
                표.treat_as_char = False
                표.page_split = "CELL"

    def save(self, path: Path) -> None:
        if self._단나눔_대기:
            raise InputError(":::단나눔 뒤에 아무 내용이 없다 — 마지막 단나눔을 지운다")
        self._긴_표_나누기()
        # 만든 날짜 = 고친 날짜 = 지금(SOURCE_DATE_EPOCH가 있으면 그 시각) — 스켈레톤의 고정 날짜를 잇지 않는다
        # 양식(스켈레톤)에서 따라온 사람 이름은 걷고, 자유 꼴 날짜(date)도 만든 날짜와 같은 순간으로
        때 = _적는_순간()
        t = 때.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.doc.parts.clear_document_authors()
        self.doc.parts.set_document_metadata(created_date=t, modified_date=t, date=때)
        self.doc.save(path)
