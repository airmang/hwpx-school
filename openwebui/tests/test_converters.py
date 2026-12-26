"""변환기 단위 시험(모델·엔진 없이 몇 초). 실행: cd openwebui && uv run pytest -q  (또는 python3 tests/test_converters.py)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dates  # noqa: E402
import langfix  # noqa: E402
import md2form  # noqa: E402
import md2gian  # noqa: E402
import md2report  # noqa: E402


def test_report():
    md = """# 2027학년도 디지털 수업 나눔 / 교내 수업 공개 운영 계획
날짜: 2027. 3.
## Ⅰ. 추진 개요
### 가. 추진 목적
- **교과별** 수업 사례를 나눔
  - 학기당 1회 이상
※ 일정은 바뀔 수 있음
## 추진 일정
| 시기 | 내용 | 담당 |
|---|---|---|
| 3월 | 안내 | 교무부 |
## 소요 예산
| 항목 | 산출근거 | 금액(원) | 비고 |
|---|---|---|---|
| 운영비 | 1만원×3회 | 30,000 | |
| **합계** | | 30,000 | |
## 기타
| 구분 | 방침 |
|---|---|
| 중점 | 데이터 기반 |"""
    plan, warns = md2report.convert(md)
    roles = [b['role'] for b in plan['blocks']]
    assert roles[:3] == ['표제', '날짜', '띠'], roles
    assert plan['blocks'][0]['values'] == {'위': '｢2027학년도 디지털 수업 나눔｣', '아래': '교내 수업 공개 운영 계획'}
    bands = [b['values'] for b in plan['blocks'] if b['role'] == '띠']
    assert [b['번호'] for b in bands] == ['Ⅰ', 'Ⅱ', 'Ⅲ', 'Ⅳ'] and bands[0]['제목'] == '추진 개요'
    assert {'role': '1단계', 'text': '추진 목적'} in plan['blocks']
    assert {'role': '2단계', 'text': '교과별 수업 사례를 나눔'} in plan['blocks']
    assert {'role': '3단계', 'text': '학기당 1회 이상'} in plan['blocks']
    assert {'role': '참고', 'text': '일정은 바뀔 수 있음'} in plan['blocks']
    budget = next(b for b in plan['blocks'] if b['role'] == '예산표')
    assert budget['values'] == {'합계': '30,000'} and len(budget['rows']) == 1
    assert {'role': '2단계', 'text': '중점: 데이터 기반'} in plan['blocks']
    assert any('목록으로' in w for w in warns)


def test_report_cover_page_only_for_long_body():
    head = '# 2027학년도 디지털 시민교육 / 운영 계획\n날짜: 2027. 3.\n## 추진 개요\n'
    short, _ = md2report.convert(head + '- 목적\n' * 20)
    long, _ = md2report.convert(head + '- 목적\n' * 80)
    assert '쪽나눔' not in [b['role'] for b in short['blocks']]
    assert [b['role'] for b in long['blocks']][:3] == ['표제', '날짜', '쪽나눔']


def test_report_unknown_month_is_still_the_date():
    plan, _ = md2report.convert('# 2027학년도 디지털 시민교육 / 운영 계획\n날짜: 2027. ○.\n## 추진 개요\n- 목적')
    assert plan['blocks'][1] == {'role': '날짜', 'text': '2027. ○.'}
    assert not any('날짜' in (b.get('text') or '') for b in plan['blocks'] if b['role'] == '2단계')


def test_gian():
    md = """# 현장체험학습 실시
2. 다음과 같이 실시하고자 합니다.
  - 일시: 2027. 4. 15.(목)
    - 교통비: 8,000원
## 붙임
- 운영 계획서 1부
- 가정통신문"""
    data, warns = md2gian.convert(md)
    assert data['제목'] == '현장체험학습 실시'
    assert data['본문'] == [{'글': '다음과 같이 실시하고자 합니다.', '아래': [{'글': '일시: 2027. 4. 15.(목)', '아래': ['교통비: 8,000원']}]}]
    assert data['붙임'] == ['운영 계획서 1부', '가정통신문 1부']


def test_form_checks_and_roster():
    md = """## 유형
언어폭력, 사이버폭력
## 즉시분리
미시행
## 사실확인_관련학생
| 학교명 | 학번 | 성명 | 성별 |
|---|---|---|---|
| ○○ | 20301 | 학생A | 남 |
## 없는칸
x"""
    data, warns, missing = md2form.convert('학교폭력', '사안접수보고서', md, profile={})
    v = data['값']
    assert v['유형_언어폭력'] == '■' and v['유형_사이버폭력'] == '■' and v['즉시분리미시행'] == '■'
    assert 'v' not in v.get('즉시분리시행', 'v') or not v.get('즉시분리시행')
    assert data['명단']['관련학생'][0]['성명'] == '학생A'
    assert v['사실확인_관련학생'] == '학생A'
    assert any('없는 칸' in w for w in warns)


def test_form_short_field_split():
    md = """# 체험학습 안내
## 회신내용
□ 참가합니다   □ 참가하지 않습니다
작성일: 2027. 3. 3."""
    data, _, _ = md2form.convert('가정통신문', '가정통신문_회신서', md, profile={'학교명': '○○고등학교'})
    assert data['값']['작성일'] == '2027. 3. 3.'
    assert '작성일' not in data['값']['회신내용']
    assert data['값']['제목'] == '체험학습 안내' and data['값']['학교명'] == '○○고등학교'


def test_dates():
    assert dates.fix_weekdays('2027. 4. 5.(일)')[0] == '2027. 4. 5.(월)'
    import datetime as dt
    today = dt.date(2026, 12, 9)
    out, notes = dates.fix_weekdays('회신 4. 5.(일)까지', 'future', today)
    assert out == '회신 4. 5.(○)까지' and notes            # 2026-04-05(일)은 지난 날 → 2027년에선 월요일 → 모름
    out, notes = dates.fix_weekdays('일시: 4. 15.(목)\n회신 4. 5.(일)까지', 'future', today)
    assert '4. 15.(목)' in out and '4. 5.(월)' in out and '2027년' in notes[0]
    out, _ = dates.fix_weekdays('10. 5.(월) 회의', 'past', today)
    assert out == '10. 5.(월) 회의'                         # 지난 일(2026-10-05 월요일)은 그대로
    out, _ = dates.fix_weekdays('2027학년도\n2. 3.(월) 졸업식')
    assert '2. 3.(목)' in out  # 학년도 1·2월은 다음 해 달력


def test_langfix_find():
    assert set(langfix.find('윤리准则 정립, 활용자として, however 필요, 향상을Supported, -interest-free')) >= {
        '准则', 'として', 'however', 'Supported', 'interest-free'}
    assert langfix.find('AI 기반 LMS를 e-book 으로, Python 수업, 2027. 3.') == []


if __name__ == '__main__':
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith('test_') and callable(fn):
            fn()
            n += 1
            print('ok', name)
    print(f'{n} passed')


def test_front_matter_found_after_heading_or_fence():
    import worker

    for md in ("# 탐색\n\n---\ntitle: 탐색\ngrade: 2학년\n---\n## 소제목\n한 줄",
               "```markdown\n---\ntitle: 탐색\ngrade: 2학년\n---\n## 소제목\n한 줄\n```"):
        out, _ = worker.normalize_front_matter(md, 'worksheet', 'x')
        assert out.startswith('---\nkit: standard\ntitle: 탐색\ngrade: 2학년\n---\n## 소제목'), out
    # '---' 가 본문 가운데 있으면 머리말이 아니다
    out, _ = worker.normalize_front_matter("## a\n---\nb\n---\nc", 'worksheet', 'x')
    assert out.endswith("## a\n---\nb\n---\nc")
