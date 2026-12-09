"""원고 속 '월. 일.(요일)' 요일을 달력으로 맞춘다 — 모델이 쓴 요일을 믿지 않는다.

연도: 날짜에 적힌 연도 → 없으면 원고에 가장 많이 나온 연도(2027학년도면 1·2월은 다음 해) → 그래도 없으면 모름.
연도를 모르면 요일을 (○)로 비우고 알린다(지어내지 않는다).
"""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter

WEEK = '월화수목금토일'
DATE = re.compile(r'(?:(?P<y>20\d\d)\s*[.년]\s*)?(?P<m>1[0-2]|0?[1-9])\s*[.월]\s*(?P<d>3[01]|[12]\d|0?[1-9])\s*[.일]?\s*\(\s*(?P<w>[월화수목금토일])\s*\)')


def doc_year(md: str):
    years = Counter(int(y) for y in re.findall(r'(20\d\d)\s*(?:학년도|년|\.)', md))
    if not years:
        return None, False
    y, _ = years.most_common(1)[0]
    school_year = bool(re.search(rf'{y}\s*학년도', md))
    return y, school_year


def infer_year_from_weekdays(md: str, today: dt.date | None = None, direction: str | None = None):
    """연도 없이 '4. 15.(목)'처럼 요일까지 적힌 날짜가 있으면, 올해 전후에서 요일이 맞는 해를 찾는다(하나로 정해질 때만).
    direction='future'(안내·계획: 지난 날짜가 되는 해 제외) / 'past'(결과·회의록: 앞날이 되는 해 제외)."""
    today = today or dt.date.today()
    found = [(int(m['m']), int(m['d']), m['w']) for m in DATE.finditer(md) if not m['y']]
    if not found:
        return None
    score = {}
    for y in range(today.year - 1, today.year + 3):
        try:
            days = [dt.date(y, mo, d) for mo, d, _ in found]
        except ValueError:
            continue
        if direction == 'future' and min(days) < today - dt.timedelta(days=30):
            continue
        if direction == 'past' and max(days) > today + dt.timedelta(days=30):
            continue
        ok = 0
        for mo, d, w in found:
            try:
                ok += WEEK[dt.date(y, mo, d).weekday()] == w
            except ValueError:
                pass
        score[y] = ok
    if not score:
        return None
    best = max(score.values())
    years = [y for y, v in score.items() if v == best]
    return years[0] if best and len(years) == 1 else None


def fix_weekdays(md: str, direction: str | None = None, today: dt.date | None = None) -> tuple[str, list[str]]:
    base, school = doc_year(md)
    notes, unknown = [], 0
    guessed = None
    if not base:
        guessed = base = infer_year_from_weekdays(md, today, direction)
        school = False

    def repl(m):
        nonlocal unknown
        mo, d, w = int(m['m']), int(m['d']), m['w']
        y = int(m['y']) if m['y'] else (base + 1 if (base and school and mo <= 2) else base)
        if not y:
            unknown += 1
            return m.group(0)[:m.start('w') - m.start()] + '○' + m.group(0)[m.end('w') - m.start():]
        try:
            real = WEEK[dt.date(y, mo, d).weekday()]
        except ValueError:
            notes.append(f'없는 날짜: {m.group(0)}')
            return m.group(0)
        if real != w:
            notes.append(f'{mo}. {d}.({w}) → ({real}) — {y}년 달력 기준')
            return m.group(0)[:m.start('w') - m.start()] + real + m.group(0)[m.end('w') - m.start():]
        return m.group(0)

    out = DATE.sub(repl, md)
    msgs = []
    if guessed and notes:
        msgs.append(f'연도가 없어 요일이 맞는 날짜로 보아 {guessed}년으로 계산했습니다.')
    if notes:
        msgs.append('요일을 달력에 맞게 고쳤습니다: ' + '; '.join(dict.fromkeys(notes)))
    if unknown:
        msgs.append(f'연도를 몰라 요일 {unknown}곳을 (○)로 비웠습니다. 연도를 알려 주시면 맞춰 넣습니다.')
    return out, msgs


if __name__ == '__main__':
    for s in ['회신서 제출 - 4. 5.(일)까지', '2027학년도 계획\n4. 15.(수) 체험학습, 2. 3.(월) 졸업', '2027. 4. 5.(일)']:
        print(fix_weekdays(s))
