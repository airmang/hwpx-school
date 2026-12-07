# form — 정해진 서식의 빈칸 채우기

학교폭력 사안 보고서·동의서·회의록처럼 **모양은 교육청·학교가 정해 두고 칸만 채우는** 한/글 문서를 다룬다.
서식 파일은 그대로 두고, 이름표 옆·아래의 빈 칸과 `{{자리표시}}`에 글만 넣는다. 명단 표는 머리 행 아래로 한 사람씩
채우고, 모자라면 행을 늘린다. 판단(어느 칸에 무엇을, 어떤 문체로)은 `skills/form`·`skills/school-violence`가 한다.

```bash
uv run python -m form_kit kit --kit kits/학교폭력                       # 서식과 칸 이름
uv run python -m form_kit fill 값.json --kit kits/학교폭력 -o 접수.hwpx  # 채우기(모르는 값은 빈칸으로 보고)
uv run python -m form_kit register 교육청서식.hwp --kit ~/hwpx-school/학교양식/우리교육청-학교폭력 --name 사안접수보고서
uv run python -m form_kit slots 서식.hwpx                               # 빈칸·자리표시 읽기만
uv run python -m form_kit check 계획서.hwpx --kit kits/평가계획 --standards 성취기준.txt  # 킷의 점검 규칙으로 읽기만
uv run pytest -q
```

- 쓰는 공개 API: `hwpx_automation.forms.labels`(`form_slots`·`fill_by_path`), `hwpx_automation.mail_merge`
  (`inspect_mail_merge_placeholders`), python-hwpx `HwpxDocument`(`.hwp` 바로 열기, `tables.insert_rows`, `text.replace`).
- `kits/학교폭력`은 합성 견본이다(`scripts/씨앗_학교폭력.py`로 생성, 테스트가 바이트 일치 확인). 교육청 서식 원본은
  저장소에 넣지 않는다.
- `check`(`form_kit/check.py`)는 킷의 `"점검"` 규칙(합계·빈칸없음·묶음합계·성취기준·칸채움·들어있음·남은말·요일)으로
  다 쓴 문서를 읽기만 한다. 판정은 오류·경고·판정 불가(표를 못 찾음 — 통과 아님)·통과. `kits/평가계획`은 합성 견본이다
  (`scripts/씨앗_평가계획.py`). 점검 항목 아이디어는 [hong-jame/pyeongga-checker](https://github.com/hong-jame/pyeongga-checker)
  (라이선스 없음)에서 얻었고 코드·글은 가져오지 않았다.
- 학교폭력 흐름(확인 한 번, 모르면 비움, 명사형 종결, 완곡한 동의서, 사안번호 하나로 통일)은
  [Nampard/school-violence-docs](https://github.com/Nampard/school-violence-docs)(MIT)의 작업 원칙을 참고했다. 코드와 서식은 가져오지 않았다.
