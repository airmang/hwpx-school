# form — 정해진 서식의 빈칸 채우기

학교폭력 사안 보고서·동의서·회의록처럼 **모양은 교육청·학교가 정해 두고 칸만 채우는** 한/글 문서를 다룬다.
서식 파일은 그대로 두고, 이름표 옆·아래의 빈 칸과 `{{자리표시}}`에 글만 넣는다. 명단 표는 머리 행 아래로 한 사람씩
채우고, 모자라면 행을 늘린다. 판단(어느 칸에 무엇을, 어떤 문체로)은 `skills/form`·`skills/school-violence`가 한다.

```bash
uv run python -m form_kit kit --kit kits/학교폭력                       # 서식과 칸 이름
uv run python -m form_kit fill 값.json --kit kits/학교폭력 -o 접수.hwpx  # 채우기(모르는 값은 빈칸으로 보고)
uv run python -m form_kit register 교육청서식.hwp --kit ~/hwpx-school/학교양식/우리교육청-학교폭력 --name 사안접수보고서
uv run python -m form_kit slots 서식.hwpx                               # 빈칸·자리표시 읽기만
uv run pytest -q
```

- 쓰는 공개 API: `hwpx_automation.forms.labels`(`form_slots`·`fill_by_path`), `hwpx_automation.mail_merge`
  (`inspect_mail_merge_placeholders`), python-hwpx `HwpxDocument`(`.hwp` 바로 열기, `tables.insert_rows`, `text.replace`).
- `kits/학교폭력`은 합성 견본이다(`scripts/씨앗_학교폭력.py`로 생성, 테스트가 바이트 일치 확인). 교육청 서식 원본은
  저장소에 넣지 않는다.
- 학교폭력 흐름(확인 한 번, 모르면 비움, 명사형 종결, 완곡한 동의서, 사안번호 하나로 통일)은
  [Nampard/school-violence-docs](https://github.com/Nampard/school-violence-docs)(MIT)의 작업 원칙을 참고했다. 코드와 서식은 가져오지 않았다.

## 학생부 문구 — 나이스 붙여넣기 글

```bash
uv run python -m form_kit neis 글.json --kit kits/학생부 --out 폴더   # 글자 수·나이스 바이트·한도·확인할 곳 + 나이스_붙여넣기.txt
uv run python scripts/씨앗_학생부.py kits/학생부                    # 합성 검토표 다시 만들기
```

- 학생부는 나이스에 붙여 넣는 글이라 한/글 파일이 아니다. `form_kit neis`는 세고 짚기만 하고 고치지 않는다.
  한도·바이트 규칙·확인 낱말은 `kits/학생부/나이스규칙.json`(2026학년도 기재요령 기준, 근거 적힘) — 해마다 이 파일만 고친다.
- `kits/학생부/검토표.hwpx`는 협의회용 합성 검토표(학생 한 명 한 행, 사람 수만큼 행이 는다).
- 작성 원칙(관찰 근거만, 초안으로 건넴, 글자 수와 NEIS Byte를 따로 셈)은
  [blueshadow62/korean-school-records-toolkit](https://github.com/blueshadow62/korean-school-records-toolkit)의
  생각을 참고했다. 그 저장소의 글·자료·코드는 가져오지 않았다(학생부 스킬은 비영리 조건 라이선스라 섞지 않는다).
  기재요령 원문은 저장소에 넣지 않고 링크한다.
