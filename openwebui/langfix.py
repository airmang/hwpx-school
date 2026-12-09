"""로컬 모델 원고에 섞인 외국어(중국어·일본어·엉뚱한 영어 낱말)를 찾아 한국어로 고친다.

찾기는 규칙으로(빠르고 확실), 고치기는 그 줄들만 로컬 모델에 한 번 더 맡긴다(JSON 스키마로 줄 수 고정).
고친 뒤에도 남으면 남은 낱말을 경고로 돌려준다 — 조용히 넘어가지 않는다.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request

import settings

HAN = re.compile(r'[㐀-䶿一-鿿豈-﫿]+')
KANA = re.compile(r'[぀-ヿ]+')
ACCENT = re.compile(r'[A-Za-z]*[À-ÖØ-öø-ÿĀ-žẠ-ỹ][A-Za-z]*')
# 소문자로 시작하는 영어 낱말, 또는 한글에 바로 붙은 영어 낱말(대문자 약어 AI·LMS 등은 그대로 둔다)
LOWER_WORD = re.compile(r'(?<![A-Za-z0-9./@:_-])[a-z][A-Za-z]{2,}(?![A-Za-z0-9./@_-])')
GLUED = re.compile(r'(?<=[가-힣])[A-Z]?[a-z]{2,}')
HYPHEN = re.compile(r'(?<![A-Za-z0-9])[a-z]{2,}(?:-[a-z]{2,})+(?![A-Za-z0-9])')
ALLOW = {
    'app', 'web', 'wifi', 'email', 'mail', 'blog', 'cafe', 'zoom', 'google', 'python', 'scratch', 'entry',
    'padlet', 'canva', 'chrome', 'http', 'https', 'www', 'com', 'net', 'org', 'kr', 'html', 'pdf', 'hwp',
    'hwpx', 'xlsx', 'pptx', 'docx', 'png', 'jpg', 'etc', 'vs', 'kg', 'cm', 'mm', 'km', 'ml', 'kcal',
}


def find(text: str) -> list[str]:
    hits = []
    hits += HAN.findall(text)
    hits += KANA.findall(text)
    hits += [w for w in ACCENT.findall(text) if w]
    hits += [w for w in LOWER_WORD.findall(text) if w.lower() not in ALLOW]
    hits += [w for w in GLUED.findall(text) if w.lower() not in ALLOW]
    hits += [w for w in HYPHEN.findall(text) if w.lower() not in ALLOW]
    seen, out = set(), []
    for h in hits:
        if h not in seen:
            seen.add(h)
            out.append(h)
    return out


SYSTEM = ('너는 한국 학교 공문서 교정자다. 각 줄에 섞인 중국어 한자어·일본어·불필요한 영어 낱말을 '
          '뜻이 같은 자연스러운 한국어로 바꾼다. 그 밖의 글자·숫자·기호·마크다운 표시(#, -, |, **)는 '
          '그대로 둔다. 줄 수와 순서를 바꾸지 않는다.')


def _post(url: str, body: dict | None, timeout: int) -> dict:
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body, ensure_ascii=False).encode(),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def chat(system: str, user: str, schema: dict, max_tokens: int, timeout: int = 180) -> dict:
    """OpenAI 호환 /chat/completions 에 JSON 스키마로 한 번 묻는다(생각 끄기)."""
    url, model = settings.llm()
    model = model or _post(url + '/models', None, 10)['data'][0]['id']
    body = {'model': model, 'temperature': 0.1, 'max_tokens': max_tokens,
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
            'chat_template_kwargs': {'enable_thinking': False},
            'response_format': {'type': 'json_schema', 'json_schema': {'name': 'out', 'schema': schema}}}
    text = _post(url + '/chat/completions', body, timeout)['choices'][0]['message']['content'] or ''
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.S)
    return json.loads(text)


def fix_lines(lines: list[str]) -> list[str]:
    schema = {'type': 'object', 'properties': {'lines': {'type': 'array', 'items': {'type': 'string'},
                                                         'minItems': len(lines), 'maxItems': len(lines)}},
              'required': ['lines']}
    user = '\n'.join(f'{n + 1}. {ln}' for n, ln in enumerate(lines))
    out = chat(SYSTEM, '다음 줄들을 고쳐 같은 순서로 돌려줘(앞 번호는 빼고):\n' + user,
               schema=schema, max_tokens=200 + 60 * sum(len(x) for x in lines) // 40)
    fixed = out.get('lines') or []
    if len(fixed) != len(lines):
        return lines
    return [re.sub(r'^\s*\d+\.\s+', '', f) if not re.match(r'^\s*\d+\.\s', ln) else f
            for f, ln in zip(fixed, lines)]


def clean_markdown(md: str, max_lines: int = 60) -> tuple[str, dict]:
    """원고 전체에서 섞인 줄만 골라 고친다. (고친 원고, 보고)"""
    lines = md.split('\n')
    # 문법 줄은 건드리지 않는다: 머리말(--- … ---), ':::' 블록 여는·닫는 줄
    skip = set()
    if lines and lines[0].strip() == '---':
        for n in range(1, len(lines)):
            skip.add(n)
            if lines[n].strip() == '---':
                break
        skip.add(0)
    skip |= {n for n, ln in enumerate(lines) if ln.lstrip().startswith(':::')}
    bad = [n for n, ln in enumerate(lines) if n not in skip and find(ln)][:max_lines]
    report = {'found': sorted({w for n in bad for w in find(lines[n])}), 'fixed_lines': 0, 'left': []}
    if not bad:
        report['found'] = []
        return md, report
    if not settings.llm()[0]:  # 고칠 모델 주소가 없으면 찾기만 하고 알린다
        report['left'] = report['found']
        return md, report
    try:
        new = fix_lines([lines[n] for n in bad])
    except Exception as e:  # 교정 실패 — 원고는 그대로 두고 알린다
        report['left'] = report['found']
        report['error'] = f'{type(e).__name__}: {e}'
        return md, report
    for n, text in zip(bad, new):
        # 표 줄은 칸 수가 바뀌면 받지 않는다
        if lines[n].lstrip().startswith('|') and text.count('|') != lines[n].count('|'):
            continue
        if text.strip() and text != lines[n]:
            lines[n] = text
            report['fixed_lines'] += 1
    out = '\n'.join(lines)
    report['left'] = sorted({w for n, ln in enumerate(lines) if n not in skip for w in find(ln)})
    return out, report


if __name__ == '__main__':
    src = open(sys.argv[1], encoding='utf-8').read()
    print(json.dumps(find(src), ensure_ascii=False))
    if len(sys.argv) > 2:
        new, rep = clean_markdown(src)
        open(sys.argv[2], 'w', encoding='utf-8').write(new)
        print(json.dumps(rep, ensure_ascii=False))
