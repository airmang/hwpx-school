"""마크다운 원고 → hwpx-school form_fill 값({"서식", "값", "명단"}).

원고 약속
  ## 칸이름            그 아래 줄들이 그 칸의 값(여러 줄 그대로)
  칸이름: 짧은 값       알려진 칸 이름이면 한 줄로도 된다
  ## 명단이름           그 아래 마크다운 표가 명단(머리줄 = 명단 머리)
  ## 유형               (체크 묶음) "언어폭력, 사이버폭력" → 유형_언어폭력·유형_사이버폭력 칸에 ■
  # 제목                서식에 '제목' 칸이 있고 따로 안 주면 제목으로 쓴다
모르는 칸 이름은 버리지 않고 경고로 돌려준다(모델이 고쳐 다시 부를 수 있게).
"""
from __future__ import annotations

import re

import settings
SHORT = {'작성일', '학교장', '학교명', '담당부서', '전화', '작성자', '확인자', '부서', '보고일', '사안번호', '회신안내',
         '일시', '장소', '회의명', '참석', '불참', '심의일시', '접수일시'}
CHECK_ON = {'■', '☑', '✔', '✓', 'v', 'V', 'o', 'O', '○', '예', '네', '해당', '있음', '시행', 'yes', 'true'}


def norm(s: str) -> str:
    return re.sub(r'[\s_·()（）\[\]:：*#]', '', s or '')


def _clean_value(lines: list[str]) -> str:
    text = '\n'.join(lines).strip('\n')
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text).replace('`', '')
    return re.sub(r'\n{3,}', '\n\n', text).strip()


def _table(lines):
    rows = [[c.strip() for c in ln.strip().strip('|').split('|')] for ln in lines]
    rows = [r for r in rows if not all(re.fullmatch(r':?-{2,}:?', c) for c in r if c)]
    return (rows[0], rows[1:]) if rows else ([], [])


def load_catalog():
    return settings.catalog()


def load_profile():
    return settings.profile()


def fields_of(spec: dict) -> list[str]:
    return list(spec['칸']) + list(spec['자리'])


def groups_of(spec: dict) -> dict[str, list[str]]:
    """체크 묶음: '유형_폭행' 같은 이름을 앞말로 묶는다(값이 ■/O 인 칸들)."""
    g: dict[str, list[str]] = {}
    for f in fields_of(spec):
        if '_' in f:
            head, tail = f.split('_', 1)
            if head in ('유형', '미시행사유', '아닌사안', '요건'):
                g.setdefault(head, []).append(f)
    if '즉시분리시행' in fields_of(spec):
        g['즉시분리'] = ['즉시분리시행', '즉시분리미시행']
    return g


def convert(kit: str, form: str, md: str, catalog=None, profile=None) -> tuple[dict, list[str]]:
    catalog = catalog or load_catalog()
    profile = profile if profile is not None else load_profile()
    spec = catalog[kit]['forms'][form]
    fields = fields_of(spec)
    by_norm = {norm(f): f for f in fields}
    rosters = {norm(r): r for r in spec['명단']}
    groups = groups_of(spec)
    values: dict[str, str] = {}
    lists: dict[str, list[dict]] = {}
    warnings: list[str] = []
    title = None

    # 1) 절(##)로 나눈다
    sections: list[tuple[str, list[str]]] = []
    cur_name, cur = None, []
    for raw in md.replace('\r\n', '\n').split('\n'):
        m = re.match(r'^\s*(#{1,6})\s*(.+?)\s*$', raw)
        if m:
            if cur_name is not None or any(x.strip() for x in cur):
                sections.append((cur_name, cur))
            if len(m.group(1)) == 1 and title is None and cur_name is None:
                title = _clean_value([m.group(2)])
                cur_name, cur = None, []
            else:
                cur_name, cur = m.group(2), []
            continue
        cur.append(raw)
    sections.append((cur_name, cur))

    def put(name: str, value: str):
        if name in values and values[name] and value and values[name] != value:
            warnings.append(f"'{name}' 칸이 두 번 나와 뒤의 값을 썼습니다.")
        values[name] = value

    for name, lines in sections:
        if name is None:
            # 이름 없는 앞부분: '칸: 값' 줄만 받는다
            for ln in lines:
                m = re.match(r'^\s*[-*]?\s*([^:：]{1,20})\s*[:：]\s*(.+)$', ln)
                if m and norm(m.group(1)) in by_norm:
                    put(by_norm[norm(m.group(1))], _clean_value([m.group(2)]))
                elif ln.strip():
                    warnings.append(f'칸 이름(## 칸이름) 없이 쓴 줄은 넣지 못했습니다: {ln.strip()[:40]}')
            continue
        key = norm(re.sub(r'^명단\s*[:：]?\s*', '', name))
        table_lines = [ln for ln in lines if ln.strip().startswith('|')]
        if table_lines and key not in rosters:
            # 표를 엉뚱한 칸 아래 넣은 경우: 머리줄이 2개 이상 맞는 명단이 있으면 그 명단으로
            head, body = _table(table_lines)
            best, score = None, 0
            for rn, heads in spec['명단'].items():
                s = len({norm(h) for h in head} & {norm(h) for h in heads})
                if s > score:
                    best, score = rn, s
            if best and score >= 2 and best not in lists:
                want_n = {norm(h): h for h in spec['명단'][best]}
                cols = [want_n.get(norm(h)) for h in head]
                lists[best] = [{c: v for c, v in zip(cols, r) if c} for r in body]
                warnings.append(f"'{name}' 아래 표를 '{best}' 명단으로 넣었습니다.")
                if key in by_norm and '성명' in head:
                    i = head.index('성명')
                    put(by_norm[key], ', '.join(r[i] for r in body if i < len(r) and r[i]))
                continue
            # 맞는 명단이 없으면 표를 줄글로 풀어 칸에 넣는다(마크다운 표 글자가 문서에 남지 않게)
            rows = [', '.join(c for c in r if c) for r in body]
            lines = [ln for ln in lines if not ln.strip().startswith('|')] + rows
            table_lines = []
        if key in rosters and table_lines:
            head, body = _table(table_lines)
            want = spec['명단'][rosters[key]]
            want_n = {norm(h): h for h in want}
            cols = [want_n.get(norm(h)) for h in head]
            for h, c in zip(head, cols):
                if c is None:
                    warnings.append(f"'{rosters[key]}' 명단에 '{h}' 머리가 없어 그 칸은 뺐습니다(쓸 수 있는 머리: {', '.join(want)}).")
            lists[rosters[key]] = [{c: v for c, v in zip(cols, r) if c} for r in body]
            continue
        # 절 안에 끼어든 '짧은칸: 값' 줄(들여쓰기·목록 아님)은 그 칸으로 뗀다 — 예: 회신내용 아래 '작성일: …'
        kept = []
        for ln in lines:
            m = re.match(r'^([^\s:：\-*0-9][^:：]{0,12})\s*[:：]\s*(.+)$', ln)
            k2 = norm(m.group(1)) if m else ''
            if m and k2 in by_norm and by_norm[k2] in SHORT and k2 != key:
                put(by_norm[k2], _clean_value([m.group(2)]))
            else:
                kept.append(ln)
        lines = kept
        value = _clean_value(lines)
        if key in by_norm:
            put(by_norm[key], value)
            continue
        if key in groups:
            opts = [o for o in re.split(r'[,，、/\n]+|\s{2,}', value) if o.strip()]
            hit = []
            for o in opts:
                o_n = norm(re.sub(r'^[■□☑✔✓\-•]\s*', '', o))
                for f in groups[key]:
                    tail = f.split('_', 1)[1] if '_' in f else f.replace(key, '')
                    if o_n and (o_n == norm(tail) or (len(o_n) >= 2 and o_n in norm(tail))):
                        hit.append(f)
            if not hit:
                warnings.append(f"'{name}'에서 고를 수 있는 값은 {', '.join(f.split('_', 1)[-1] if '_' in f else f for f in groups[key])} 입니다. 넣지 못한 값: {value[:40]}")
            for f in hit:
                put(f, 'O' if key == '요건' else '■')
            continue
        warnings.append(f"'{name}'은(는) 이 서식에 없는 칸이라 넣지 못했습니다.")

    # 체크 칸에 '예'·'O' 를 쓴 경우 ■ 로 (요건은 O/X)
    for f, v in list(values.items()):
        if f.split('_', 1)[0] in ('유형', '미시행사유') or f.startswith('즉시분리'):
            values[f] = '■' if v.strip() in CHECK_ON else ('' if v.strip() in ('□', '', '아니오', 'X', 'x') else v)
        elif f.startswith('요건_') or f == '동의서제출':
            s = v.strip()
            values[f] = 'O' if s in CHECK_ON else ('X' if s in ('X', 'x', '아니오', '없음', '×') else s)

    if title and '제목' in fields and not values.get('제목'):
        values['제목'] = title
    for f in fields:
        if not values.get(f) and profile.get(f):
            values[f] = profile[f]
    missing = [f for f in fields if not values.get(f) and not f.split('_', 1)[0] in groups]
    data = {'서식': form, '값': values}
    if lists:
        data['명단'] = lists
    return data, warnings, missing
