"""작은 로컬 모델용 학교 문서 작업기 — JSON in(stdin) / JSON out(stdout).

실행 파이썬: mcp 엔진의 파이썬(mcp/.venv/bin/python) — hwpx_school_mcp.server 의 도구 함수를 그대로 부른다.
actions
  guide   {doc_type}                                  → 작성 안내(비우면 종류 목록)
  make    {user_id, doc_type, filename, markdown}     → 외국어 교정 → 요일 맞춤 → 변환 → 엔진 → 결과
  file    {user_id, op: compare|renew|hide|restore, path, …}  → 올린 파일 다루기
경로는 선생님별 작업 폴더(settings.docs_root()/<user_id>/) 안으로만. 같은 이름이 있으면 _2, _3 … 을 붙인다(덮어쓰지 않음).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dates  # noqa: E402
import guides  # noqa: E402
import langfix  # noqa: E402
import md2form  # noqa: E402
import md2gian  # noqa: E402
import md2report  # noqa: E402
import settings  # noqa: E402


def user_dir(user_id: str) -> Path:
    if not user_id or Path(user_id).name != user_id:
        raise ValueError('Invalid user id')
    d = (settings.docs_root() / user_id).resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


def safe_stem(name: str, fallback: str) -> str:
    stem = Path(name or '').stem or fallback
    stem = re.sub(r'[^\w가-힣().\- ]', '_', stem).strip(' ._') or fallback
    return stem[:80]


def free_path(folder: Path, stem: str, suffix: str) -> Path:
    p = folder / f'{stem}{suffix}'
    n = 2
    while p.exists():
        p = folder / f'{stem}_{n}{suffix}'
        n += 1
    return p


FM_KEYS = {'worksheet': ('kit', 'title', 'grade', 'keywordPage'), 'assessment': ('kit', 'title', 'total', 'score')}


def normalize_front_matter(md: str, engine: str, stem: str) -> tuple[str, list[str]]:
    """머리말을 엔진이 받는 꼴로: kit 은 standard 로, 모르는 키는 뺀다, 수행평가 total 은 배점에서 계산."""
    notes = []
    md = md.replace('\r\n', '\n').strip('\n')
    fence = re.match(r'^\s*```[\w-]*\s*\n(.*?)\n\s*```\s*$', md, re.S)  # 원고 전체를 코드 울타리로 감싼 경우
    if fence:
        md = fence.group(1)
    # 머리말이 맨 앞이 아니어도(앞에 '# 제목'이나 빈 줄) 처음 몇 줄 안에 있으면 머리말로 읽는다
    m = re.match(r'^((?:[ \t]*(?:#(?!#)[^\n]*)?\n){0,4})[ \t]*---[ \t]*\n(.*?)\n[ \t]*---[ \t]*(?:\n|$)', md, re.S)
    if m:  # 앞의 '# 제목' 은 머리말 뒤 본문 첫머리로 옮겨, 아래에서 title 로 쓰이게 한다
        lead = m.group(1).strip()
        if re.search(r'^\s*title\s*:', m.group(2), re.M):
            lead = ''  # 머리말에 title 이 있으면 앞의 '# 제목' 은 겹치는 제목이다
        md = '---\n' + m.group(2) + '\n---\n' + (lead + '\n' if lead else '') + md[m.end():]
    m = re.match(r'^---\s*\n(.*?)\n---\s*\n', md, re.S)
    fm, body = ({}, md) if not m else ({}, md[m.end():])
    if m:
        for ln in m.group(1).split('\n'):
            if ':' in ln:
                k, v = ln.split(':', 1)
                fm[k.strip()] = v.strip()
    keep = FM_KEYS[engine]
    dropped = [k for k in fm if k not in keep]
    if dropped:
        notes.append('머리말에서 쓸 수 없는 항목을 뺐습니다: ' + ', '.join(dropped))
    fm = {k: v for k, v in fm.items() if k in keep}
    fm['kit'] = 'standard'
    if not fm.get('title'):
        h = re.search(r'^#\s+(.+)$', body, re.M)
        fm['title'] = h.group(1).strip() if h else stem
        if h:
            body = body.replace(h.group(0), '', 1)
    if engine == 'assessment':
        total = 0
        for head in re.findall(r'^##\s.*\{([^}]*)\}', body, re.M):
            t = re.search(r'총\s*(\d+)\s*점', head) or re.search(r'(\d+)\s*점', head)
            total += int(t.group(1)) if t else 0
        if total:
            if fm.get('total') and fm['total'] != str(total):
                notes.append(f"총점을 배점 합계 {total}점으로 맞췄습니다(원고에는 {fm['total']}).")
            fm['total'] = str(total)
    head = '---\n' + '\n'.join(f'{k}: {fm[k]}' for k in keep if fm.get(k)) + '\n---\n'
    return head + body.lstrip('\n'), notes


ONE_LINE = {'assessment': {'답칸', '서술칸', '단나눔'}, 'worksheet': set()}  # 닫는 ':::' 가 없는 블록


def close_blocks(md: str, engine: str) -> tuple[str, list[str]]:
    """':::이름' 블록을 닫지 않고 다음 문항(##)·다음 블록으로 넘어가면 그 앞에 ':::' 를 넣는다(작은 모델이 자주 빠뜨림)."""
    out, opened, closed = [], None, 0
    for ln in md.split('\n'):
        s = ln.strip()
        starts_block = s.startswith(':::') and s != ':::'
        if opened and (starts_block or s.startswith('#')):
            out.append(':::')
            closed += 1
            opened = None
        if s == ':::':
            opened = None
        elif starts_block:
            name = s[3:].split()[0] if s[3:].split() else ''
            opened = None if name in ONE_LINE[engine] else name
        out.append(ln)
    if opened:
        out.append(':::')
        closed += 1
    return '\n'.join(out), ([f"닫히지 않은 ':::' 블록 {closed}곳을 닫았습니다."] if closed else [])


def make(data: dict) -> dict:
    from hwpx_school_mcp import server
    t0 = time.time()
    key = data['doc_type'].strip().replace(' ', '_')
    if key not in guides.DOCS:
        g = guides.guide(key)
        if not g.get('ok'):
            return {'ok': False, **g}
        key = g['doc_type']
    engine, kit, form = guides.DOCS[key]
    md = data.get('markdown') or ''
    if len(md.strip()) < 10:
        return {'ok': False, 'message': '원고(markdown)가 비어 있습니다. 작성 안내대로 원고를 써서 다시 부르세요.'}
    folder = user_dir(data['user_id'])
    work = folder / '.school'
    work.mkdir(exist_ok=True)
    stem = safe_stem(data.get('filename'), key)

    md, lang = langfix.clean_markdown(md)
    notes: list[str] = []
    if lang.get('fixed_lines'):
        notes.append(f"섞여 있던 외국어 낱말 {len(lang['found'])}개를 한국어로 고쳤습니다.")
    if lang.get('left'):
        notes.append('아직 남은 외국어 낱말: ' + ', '.join(lang['left'][:10]))
    direction = 'past' if key in ('결과보고서', '회의록') or key.startswith('학교폭력') else 'future'
    md, date_notes = dates.fix_weekdays(md, direction)
    notes += date_notes
    stamp = dt.datetime.now().strftime('%m%d-%H%M%S')
    (work / f'{stamp}_{stem}.md').write_text(md, encoding='utf-8')

    if engine == 'report':
        plan, warns = md2report.convert(md)
        notes += warns
        pj = work / f'{stamp}_{stem}.json'
        pj.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding='utf-8')
        out = free_path(folder, stem, '.hwpx')
        ans = server.report_build(plan_json=str(pj), kit=None, out_file=str(out))
        files = [str(out)] if out.exists() else []
        summary = {'블록': len(plan['blocks']),
                   '띠': sum(b['role'] == '띠' for b in plan['blocks']),
                   '표': sum(b['role'] in ('일정표', '예산표', '실적표') for b in plan['blocks'])}
    elif engine == 'form':
        fill, warns, missing = md2form.convert(kit, form, md)
        notes += warns
        fj = work / f'{stamp}_{stem}.json'
        fj.write_text(json.dumps(fill, ensure_ascii=False, indent=1), encoding='utf-8')
        out = free_path(folder, stem, '.hwpx')
        ans = server.form_fill(fill_json=str(fj), kit=kit, out_file=str(out))  # 학교 양식이 있으면 그것, 없으면 견본
        files = [str(out)] if out.exists() else []
        summary = {'채운 칸': len([v for v in fill['값'].values() if v]),
                   '명단 줄': sum(len(v) for v in fill.get('명단', {}).values())}
    elif engine == 'gian':
        body, warns = md2gian.convert(md)
        notes += warns
        bj = work / f'{stamp}_{stem}.json'
        bj.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding='utf-8')
        ans = server.gian_body(body_json=str(bj), out_dir=str(work / f'{stamp}_{stem}_기안'))
        files = []
        summary = {'본문 항목': len(body['본문']), '붙임': len(body.get('붙임', []))}
    elif engine in ('worksheet', 'assessment'):
        text, fm_notes = normalize_front_matter(md, engine, stem)
        text, close_notes = close_blocks(text, engine)
        notes += fm_notes + close_notes
        mj = work / f'{stamp}_{stem}.md'
        mj.write_text(text, encoding='utf-8')
        # 수행평가는 <이름>_학생용·_정답용 두 파일을 쓴다 — 그 이름들까지 비어 있는 번호를 고른다(덮어쓰지 않음)
        tails = ('', '_학생용', '_정답용')
        base, n = stem, 2
        while any((folder / f'{stem}{x}.hwpx').exists() for x in tails):
            stem, n = f'{base}_{n}', n + 1
        out = folder / f'{stem}.hwpx'
        build = server.worksheet_build if engine == 'worksheet' else server.assessment_build
        ans = build(manuscript=str(mj), kit=None, out_file=str(out))
        files = sorted(str(folder / f'{stem}{x}.hwpx') for x in tails if (folder / f'{stem}{x}.hwpx').exists())
        summary = {'문항·소제목': len(re.findall(r'^##\s', text, re.M))}
    else:
        return {'ok': False, 'message': 'Unsupported engine'}

    status = ans.get('상태')
    ok = status in ('완성', '확인할 곳 있음') and (files or engine == 'gian')
    result = {
        'ok': bool(ok),
        'doc_type': key,
        'status': status,
        'message': ans.get('안내'),
        'todo': ans.get('다음_할_일'),
        'check': ans.get('확인할_곳'),
        'notes': notes,
        'files': files,
        'summary': summary,
        'seconds': round(time.time() - t0, 1),
    }
    if not ok:
        result['technical'] = (ans.get('기술_기록') or '')[-800:]
    return result


def scoped(folder: Path, value: str, exts=('.hwp', '.hwpx')) -> Path:
    p = Path(value or '')
    p = (p if p.is_absolute() else folder / p).resolve()
    if not p.is_relative_to(folder) or p.suffix.lower() not in exts or not p.exists():
        raise ValueError('내 작업 폴더의 한/글 파일이 아닙니다. my_files 가 돌려준 path 를 쓰세요.')
    return p


PLAIN = [(re.compile(r"'(.)' 앞에 '(.)'이\(가\) 와야 함"), r"항목 기호 차례가 건너뜀: '\1.' 앞에 '\2.' 항목이 없음")]


def _plain(items):
    out = []
    for x in items or []:
        for pat, rep in PLAIN:
            x = pat.sub(rep, x) if isinstance(x, str) else x
        out.append(x)
    return out


def _answer(ans: dict, ok_states=('완성', '확인할 곳 있음')) -> dict:
    files = {k: v for k, v in (ans.get('파일') or {}).items() if '대응표' not in k}  # 실명 대응표는 내보내지 않는다
    return {'ok': ans.get('상태') in ok_states, 'status': ans.get('상태'), 'message': ans.get('안내'),
            'todo': ans.get('다음_할_일'), 'check': _plain(ans.get('확인할_곳')),
            'files': [v for v in files.values() if isinstance(v, str) and v.endswith(('.hwpx', '.hwp'))],
            'file_labels': {k: Path(v).name for k, v in files.items() if isinstance(v, str)}}


def file_op(data: dict) -> dict:
    from hwpx_school_mcp import server
    folder = user_dir(data['user_id'])
    op = data['op']
    if op == 'compare':
        return _answer(server.compare_documents(first_file=str(scoped(folder, data['path'])),
                                                second_file=str(scoped(folder, data['path_b']))))
    if op == 'renew':
        src = scoped(folder, data['path'])
        survey = server.renew_survey(source_file=str(src), year=data.get('year') or None,
                                     school_days_off=data.get('days_off') or None)
        draft = (survey.get('자료') or [{}])[0]
        if not draft.get('규칙'):
            return _answer(survey, ok_states=())
        work = folder / '.school'
        work.mkdir(exist_ok=True)
        rj = work / f'{src.stem}_바꿀목록.json'
        rj.write_text(json.dumps(draft['규칙'], ensure_ascii=False, indent=1), encoding='utf-8')
        out = free_path(folder, f'{src.stem}_새해', '.hwpx')
        res = _answer(server.renew_document(source_file=str(src), rules_json=str(rj), out_file=str(out)))
        res['changes_table'] = draft.get('보일표')
        res['questions'] = survey.get('확인할_곳')
        return res
    if op in ('hide', 'restore'):
        private = folder / '가명문서'
        private.mkdir(exist_ok=True)
        # 대응표(실명)를 이 선생님 폴더에만 둔다 — 여러 선생님이 한 서버를 쓰므로 공용 가명문서 폴더를 쓰지 않는다
        server._pseudonym_dir = lambda: private
        if op == 'hide':
            res = _answer(server.pseudonymize_document(source_file=str(scoped(folder, data['path'])),
                                                       style=data.get('style') or '학생A'))
        else:
            res = _answer(server.restore_real_names(source_file=str(scoped(folder, data['path']))))
        res['privacy'] = '대응표(실명)는 서버의 선생님 작업 폴더에만 있고 모델에게 보이지 않는다.'
        if op == 'hide':
            left = [c for c in res.get('check') or [] if str(c).startswith('[남음]')]
            for f in res.get('files') or []:
                marker = Path(f + '.남음')
                if left:
                    marker.write_text(json.dumps(left, ensure_ascii=False), encoding='utf-8')
                else:
                    marker.unlink(missing_ok=True)
            if left:
                res['remaining'] = left
                res['next'] = ('가명 파일에 실명이 남았을 수 있다. read_doc 은 막혀 있다. 남은 곳을 선생님께 알리고, '
                               '선생님이 한/글에서 고쳐 다시 올리거나 "그대로 읽어도 된다"고 답하면 그때 teacher_confirmed=true 로 read_doc 을 부른다.')
        return res
    raise ValueError('Unsupported op')


def main():
    data = json.load(sys.stdin)
    action = data.get('action')
    if action == 'guide':
        return guides.guide(data.get('doc_type', '')) if data.get('doc_type') else {'ok': True, **guides.doc_list()}
    if action == 'make':
        return make(data)
    if action == 'file':
        return file_op(data)
    raise ValueError('Unsupported action')


if __name__ == '__main__':
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({'ok': False, 'error': type(exc).__name__, 'message': str(exc)}, ensure_ascii=False))
        sys.exit(1)
