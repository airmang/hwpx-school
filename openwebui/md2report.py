"""마크다운 원고 → hwpx-school 보고서·계획서 블록(plan JSON).

로컬 모델은 마크다운을 가장 안정적으로 쓴다. 이 변환기가 그 원고를 hwpx-school report 킷의
블록(표제·날짜·쪽나눔·띠·1~3단계·참고·일정표·예산표·실적표)으로 옮긴다. 서식은 엔진(report_kit)이 만든다.

원고 약속(모델에게 알려 주는 것)
  # 큰 제목 / 작은 제목        → 표제(위/아래). '/' 없으면 끝의 '계획'·'보고' 말을 작은 제목으로 떼어 본다.
  날짜: 2027. 3.               → 날짜 (없으면 이번 달)
  ## 추진 개요                  → 띠(번호 Ⅰ·Ⅱ… 자동)
  ### 추진 목적                 → 1단계(□)
  - 내용                        → 2단계(○)
    - 세부 내용(두 칸 들여쓰기) → 3단계(-)
  ※ 참고 내용 (또는 > 참고)     → 참고(※)
  표: 머리줄이 시기|내용|담당 → 일정표, 항목|산출근거|금액|비고 → 예산표, 구분|계획|실적|비고 → 실적표
"""
from __future__ import annotations

import datetime as _dt
import re

ROMAN = ['Ⅰ', 'Ⅱ', 'Ⅲ', 'Ⅳ', 'Ⅴ', 'Ⅵ', 'Ⅶ', 'Ⅷ', 'Ⅸ', 'Ⅹ', 'Ⅺ', 'Ⅻ']
LEAD_NUM = re.compile(r'^\s*(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ]+|[IVX]+|\d+|[가-하]|[①-⑳]|[□○◦•●▪■\-–·※])\s*[.)．]?\s+')
# 2027. 3. / 2027. 3. 2. / 모르면 2027. ○. (○ 자리도 날짜로 받는다 — 본문 줄로 새지 않게)
DATE_LINE = re.compile(r'^\s*(?:날짜\s*[:：]\s*)?(\d{4}\s*\.\s*(?:\d{1,2}|○+)\s*\.(?:\s*(?:\d{1,2}|○+)\s*\.)?)\s*$')
TITLE_TAIL = re.compile(r'\s*((?:세부\s*)?(?:운영|추진|실행|시행|사업|활동|기본)?\s*(?:계획(?:서|\(안\))?|결과\s*보고(?:서)?|보고서))\s*$')
SPLIT_ROW = re.compile(r'(?<!\\)\|')


def _clean(text: str) -> str:
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'\1', text)
    text = text.replace('`', '').replace('\\|', '|')
    return re.sub(r'\s+', ' ', text).strip()


def _strip_lead(text: str) -> str:
    prev = None
    while prev != text:  # '1. 가. 내용' 같이 겹친 번호도 뗀다
        prev, text = text, LEAD_NUM.sub('', text, count=1)
    return text.strip()


def _norm(h: str) -> str:
    return re.sub(r'[\s()（）원]', '', h)


def _row_cells(line: str) -> list[str]:
    return [_clean(c) for c in SPLIT_ROW.split(line.strip().strip('|'))]


def _parse_table(lines: list[str]) -> tuple[list[str], list[list[str]]]:
    rows = [_row_cells(ln) for ln in lines]
    rows = [r for r in rows if not all(re.fullmatch(r':?-{2,}:?', c) for c in r if c)]
    if not rows:
        return [], []
    head, body = rows[0], rows[1:]
    width = len(head)
    body = [(r + [''] * width)[:width] if len(r) <= width else r[:width - 1] + [' '.join(r[width - 1:])]
            for r in body]
    return head, body


def _find(head: list[str], *keys: str) -> int | None:
    for i, h in enumerate(head):
        n = _norm(h)
        if any(k in n for k in keys):
            return i
    return None


def _is_total(cell: str) -> bool:
    return _norm(cell) in ('합계', '계', '총계', '합', '총액', '소계합계')


def _table_block(head, body, warnings):
    """머리줄로 표 종류를 정한다. 맞는 종류가 없으면 None(→ 목록으로)."""
    h_amount = _find(head, '금액', '예산', '소요액', '액수')
    h_plan, h_done = _find(head, '계획', '목표'), _find(head, '실적', '결과')
    h_when = _find(head, '시기', '일정', '기간', '일시', '날짜', '월', '추진시기')
    if h_amount is not None:
        h_item = _find(head, '항목', '사업명', '세목', '구분', '내역', '품목')
        h_basis = _find(head, '산출', '근거', '내역', '단가', '수량')
        h_note = _find(head, '비고', '참고')
        h_item = 0 if h_item is None else h_item
        rows, total = [], ''
        for r in body:
            if _is_total(r[h_item]) or (h_item != 0 and _is_total(r[0])):
                total = r[h_amount]
                continue
            basis = r[h_basis] if h_basis is not None and h_basis not in (h_item, h_amount) else ''
            extra = [r[i] for i in range(len(head)) if i not in (h_item, h_amount, h_basis, h_note) and r[i]]
            if extra:
                basis = ', '.join([basis] + extra if basis else extra)
            rows.append({'항목': r[h_item], '산출근거': basis, '금액': r[h_amount],
                         '비고': r[h_note] if h_note is not None else ''})
        block = {'role': '예산표', 'rows': rows}
        if total:
            block['values'] = {'합계': total}
        return block
    if h_plan is not None and h_done is not None:
        h_kind = _find(head, '구분', '항목', '영역', '사업')
        h_kind = 0 if h_kind is None else h_kind
        h_note = _find(head, '비고', '참고')
        return {'role': '실적표', 'rows': [{'구분': r[h_kind], '계획': r[h_plan], '실적': r[h_done],
                                            '비고': r[h_note] if h_note is not None else ''} for r in body]}
    if h_when is not None:
        h_who = _find(head, '담당', '주관', '책임', '부서')
        others = [i for i in range(len(head)) if i not in (h_when, h_who)]
        rows = []
        for r in body:
            parts = [r[i] for i in others if r[i]]
            content = parts[0] if len(parts) == 1 else (f'{parts[0]}: {", ".join(parts[1:])}' if parts else '')
            rows.append({'시기': r[h_when], '내용': content, '담당': r[h_who] if h_who is not None else ''})
        return {'role': '일정표', 'rows': rows}
    return None


def _title_values(text: str) -> dict:
    text = _clean(text)
    if '/' in text:
        top, bottom = [t.strip() for t in text.split('/', 1)]
    else:
        m = TITLE_TAIL.search(text)
        if m and m.start() > 0:
            top, bottom = text[:m.start()].strip(), m.group(1).strip()
        else:
            top, bottom = text, ''
    top = top.strip('｢｣「」 ')
    return {'위': f'｢{top}｣' if bottom else top, '아래': bottom}


# 본문 3쪽쯤 되는 줄 수. 이보다 짧으면 본문을 제목 바로 아래에서 시작한다.
COVER_LINES = 70


def _body_lines(blocks: list[dict]) -> int:
    """본문이 차지할 줄 수 어림 — 한 줄 40자, 표는 줄마다 한 줄에 머리줄 하나."""
    total = 0
    for b in blocks:
        if b['role'] in ('표제', '날짜'):
            continue
        total += len(b['rows']) + 1 if 'rows' in b else max(1, -(-len(b.get('text') or '') // 40))
    return total


def convert(markdown: str, today: _dt.date | None = None) -> tuple[dict, list[str]]:
    today = today or _dt.date.today()
    warnings: list[str] = []
    blocks: list[dict] = []
    lines = markdown.replace('\r\n', '\n').replace('\t', '    ').split('\n')
    title = date = None
    band = 0
    i = 0
    while i < len(lines):
        raw = lines[i].rstrip()
        line = raw.strip()
        if not line or re.fullmatch(r'[-*_=]{3,}', line):
            i += 1
            continue
        if line.startswith('|'):
            block_lines = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                block_lines.append(lines[i]); i += 1
            head, body = _parse_table(block_lines)
            if not body:
                continue
            tb = _table_block(head, body, warnings)
            if tb:
                blocks.append(tb)
            else:
                warnings.append(f"표 머리줄({' | '.join(head)})이 일정표·예산표·실적표가 아니어서 ○ 목록으로 바꿨습니다.")
                for r in body:
                    if len(head) == 2:
                        text = f'{r[0]}: {r[1]}' if r[1] else r[0]
                    else:
                        pairs = [f'{h} {v}' for h, v in zip(head[1:], r[1:]) if v]
                        text = r[0] + (f" ({', '.join(pairs)})" if pairs else '')
                    blocks.append({'role': '2단계', 'text': text})
            continue
        m = re.match(r'^(#{1,6})\s*(.+)$', line)
        if m:
            level, text = len(m.group(1)), _clean(m.group(2))
            if level == 1 and title is None and not blocks:
                title = _title_values(text)
                blocks.append({'role': '표제', 'values': title})
            elif level <= 2:
                if band >= len(ROMAN):
                    warnings.append('띠 제목이 12개를 넘어 번호를 12에서 멈췄습니다.')
                blocks.append({'role': '띠', 'values': {'번호': ROMAN[min(band, len(ROMAN) - 1)],
                                                       '제목': _strip_lead(text)}})
                band += 1
            elif level == 3:
                blocks.append({'role': '1단계', 'text': _strip_lead(text)})
            else:
                blocks.append({'role': '2단계', 'text': _strip_lead(text)})
            i += 1
            continue
        dm = DATE_LINE.match(line)
        if dm and date is None and band == 0:
            date = re.sub(r'\s+', ' ', dm.group(1).replace(' .', '.')).strip()
            blocks.append({'role': '날짜', 'text': date})
            i += 1
            continue
        if line.startswith('※') or line.startswith('>') or re.match(r'^(참고|비고|주)\s*[:：]', line):
            text = _clean(re.sub(r'^(>\s*)+', '', line))
            text = re.sub(r'^(※\s*|(참고|비고|주)\s*[:：]\s*)', '', text)
            if text:
                blocks.append({'role': '참고', 'text': text})
            i += 1
            continue
        lm = re.match(r'^(\s*)(?:[-*+•○◦●▪]|\d+[.)]|[가-하][.)]|[①-⑳])\s+(.*)$', raw)
        if lm:
            indent = len(lm.group(1).replace('\t', '    '))
            text = _strip_lead(_clean(lm.group(2)))
            role = '2단계' if indent < 2 else '3단계'
            if text:
                blocks.append({'role': role, 'text': text})
            i += 1
            continue
        if line.startswith('□'):
            blocks.append({'role': '1단계', 'text': _strip_lead(_clean(line))})
            i += 1
            continue
        text = _strip_lead(_clean(line))
        if text:
            # 계획서 서식에는 줄글 문단이 없다 — ○(2단계)로 둔다.
            blocks.append({'role': '2단계', 'text': text})
        i += 1

    if title is None:
        warnings.append('맨 위 제목(# 제목)이 없어 "제목 없음"으로 두었습니다.')
        blocks.insert(0, {'role': '표제', 'values': {'위': '제목 없음', '아래': ''}})
    pos = 1
    if date is None:
        blocks.insert(1, {'role': '날짜', 'text': f'{today.year}. {today.month}.'})
    pos = next(n for n, b in enumerate(blocks) if b['role'] == '날짜') + 1
    # 날짜 뒤에 쪽을 나누면 첫 쪽에 제목만 남는다 — 표지를 따로 둘 만큼 긴 원고에서만 나눈다.
    if band and _body_lines(blocks) >= COVER_LINES and not any(b['role'] == '쪽나눔' for b in blocks):
        blocks.insert(pos, {'role': '쪽나눔'})
    if band == 0:
        warnings.append('## 큰 제목(띠)이 하나도 없습니다. ## 추진 개요 처럼 나누면 서식이 제대로 나옵니다.')
    return {'blocks': blocks}, warnings


if __name__ == '__main__':
    import json
    import sys
    plan, warns = convert(open(sys.argv[1], encoding='utf-8').read())
    print(json.dumps({'plan': plan, 'warnings': warns}, ensure_ascii=False, indent=1))
