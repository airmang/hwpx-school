# report — 보고서·계획서

한/글로 저장한 **견본**(글 자리에 `{{자리표시}}`를 적은 문서)의 서식 그대로 보고서·계획서를 만든다.
장 제목 띠, 제목표, □·ㅇ·-·※ 위계의 색·글꼴·들여쓰기는 견본이 갖고, 엔진은 그 문단·표를 복제해
글만 바꾼다. 조립은 python-hwpx-automation `office.authoring.design`이 한다.

    uv run python -m report_kit roles kits/standard
    uv run python -m report_kit make kits/standard/예시_계획.json --kit kits/standard -o /tmp/예시.hwpx
    uv run python -m report_kit make kits/standard/예시_결과보고.json --kit kits/standard -o /tmp/결과.hwpx

- 줄이 늘어나는 표(일정표·예산표·실적표): 블록에 `rows`를 주면 견본 표에서 자리표시가 든 행을 줄 수만큼 복제해 채운다
  (python-hwpx `Table.insert_rows(copy_content=True)`). 빈 칸은 `MARKED_ROW_EMPTY`, 금액 열의 합이 `합계`와 다르면
  `SUM_MISMATCH`로 알리기만 하고 고치지 않는다.

- 사진·로고: 견본 표 칸에 `{{사진.그림1}}`처럼 적은 자리에 블록의 `pictures`(파일·설명)를 넣는다 — 칸 크기 안에
  비율을 지켜 맞추고(python-hwpx `media.add_image` + `Paragraph.add_picture`), 사진이 자리보다 많으면 표를 이어 붙인다.
  못 넣은 사진은 `PICTURE_MISSING`·`PICTURE_NOT_FOUND`·`PICTURE_FORMAT`으로 알리고 회색 칸을 남긴다.
- 조직도: 블록의 `columns`로 자리표시 열을 늘리고(`Table.insert_columns`), 자리표시 없는 위 행은 늘어난 열에 걸쳐 합친다.
  표 폭은 그대로다. 사진 바꿔 끼우기·로고·조직도의 착상은 [greatsong/hwpx-report](https://github.com/greatsong/hwpx-report)(MIT)에서
  얻었고 코드는 가져오지 않았다.
- `kits/standard` — 합성 씨앗 킷. `견본.hwpx`는 `scripts/씨앗_견본.py`가 python-hwpx 기본 템플릿에서
  만든다. 다시 만든 뒤 `uv run python -m report_kit register kits/standard/견본.hwpx kits/standard`.
- 학교·교육청 견본은 사용자 로컬 킷 폴더에 둔다. 절차는 `skills/report/SKILL.md`.
- 테스트: `uv run pytest -q` (한컴 렌더는 `-m hancom`). 씨앗 견본은 다시 만들면 바이트가 같아야 한다.
- 계획서·결과보고서의 짜임, 처음에 받을 자료, 숫자 대조는 [greatsong/hwpx-report](https://github.com/greatsong/hwpx-report)(MIT)의
  작업 원칙을 참고해 새로 썼다. 코드는 가져오지 않았다.
