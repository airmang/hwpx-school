"""마크다운 원고 → hwpx-school 기안 공문 내용 JSON({"제목", "본문", "붙임"}).

원고 약속
  # 제목
  - 항목              (두 칸 들여쓰면 아래 단계)
  그냥 문장           맨 위 단계 항목
  ## 붙임             그 아래 목록이 붙임(또는 '붙임: 계획서 1부, 가정통신문 1부')
번호(1. 가. 1))·'끝.'·들여쓰기 칸 수는 쓰지 않아도 된다 — 엔진이 공문서 규칙대로 붙인다.
"""
from __future__ import annotations

import re

LEAD = re.compile(r'^\s*(?:\d+[.)]|[가-하][.)]|\(\d+\)|\([가-하]\)|[①-⑳㉮-㉻]|[-*+•○◦□])\s*')


def _item_text(s: str) -> str:
    s = re.sub(r'\*\*(.+?)\*\*', r'\1', s).replace('`', '')
    s = LEAD.sub('', s, count=1)
    s = re.sub(r'\s*끝\.?\s*$', '', s)
    return s.strip()


def convert(md: str) -> tuple[dict, list[str]]:
    warnings: list[str] = []
    title = ''
    body: list = []
    attach: list[str] = []
    stack: list[tuple[int, list]] = [(-1, body)]
    mode = 'body'
    for raw in md.replace('\r\n', '\n').replace('\t', '    ').split('\n'):
        if not raw.strip():
            continue
        h = re.match(r'^\s*(#{1,6})\s*(.+)$', raw)
        if h:
            text = h.group(2).strip()
            if len(h.group(1)) == 1 and not title:
                title = _item_text(text) if not re.match(r'^제목\s*[:：]', text) else text.split(':', 1)[-1].strip()
                continue
            if re.match(r'^붙임', text):
                mode = 'attach'
                rest = re.sub(r'^붙임\s*[:：]?\s*', '', text)
                attach += [a.strip() for a in re.split(r'[,，]', rest) if a.strip()]
                continue
            mode = 'body'
            # 본문 안의 소제목은 맨 위 단계 항목으로
            stack = [(-1, body)]
            body.append(_item_text(text))
            continue
        m = re.match(r'^\s*제목\s*[:：]\s*(.+)$', raw)
        if m and not title:
            title = m.group(1).strip()
            continue
        m = re.match(r'^\s*붙임\s*[:：]?\s*(.*)$', raw)
        if m and re.match(r'^\s*붙임', raw):
            mode = 'attach'
            attach += [a.strip() for a in re.split(r'[,，]', m.group(1)) if a.strip()]
            continue
        if mode == 'attach':
            t = _item_text(raw)
            t = re.sub(r'\s*1부\.?$', ' 1부', t) if t else t
            if t:
                attach.append(t)
            continue
        indent = len(raw) - len(raw.lstrip(' '))
        is_item = bool(LEAD.match(raw))
        level_indent = indent if is_item else 0
        text = _item_text(raw)
        if not text:
            continue
        while stack and stack[-1][0] >= level_indent:
            stack.pop()
        parent = stack[-1][1] if stack else body
        node = {'글': text, '아래': []}
        parent.append(node)
        stack.append((level_indent, node['아래']))

    def simplify(items):
        out = []
        for it in items:
            if isinstance(it, dict):
                sub = simplify(it['아래'])
                out.append({'글': it['글'], '아래': sub} if sub else it['글'])
            else:
                out.append(it)
        return out

    body = simplify(body)
    attach = [re.sub(r'\.\s*$', '', a) for a in attach]
    attach = [a if re.search(r'\d+\s*부$', a) else a + ' 1부' for a in attach]
    if not title:
        warnings.append('제목(# 제목)이 없습니다.')
    if not body:
        warnings.append('본문이 비어 있습니다.')
    data = {'제목': title or '○○', '본문': body}
    if attach:
        data['붙임'] = attach
    return data, warnings
