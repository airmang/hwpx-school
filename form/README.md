# form — 정해진 서식의 빈칸 채우기

학교폭력 사안 보고서·동의서, 가정통신문, 회의록처럼 **모양은 교육청·학교가 정해 두고 칸만 채우는** 한/글 문서를 다룬다.
서식 파일은 그대로 두고, 이름표 옆·아래의 빈 칸과 `{{자리표시}}`에 글만 넣는다. 명단 표는 머리 행 아래로 한 사람씩
채우고, 모자라면 행을 늘린다. 판단(어느 칸에 무엇을, 어떤 문체로)은 `skills/form`과 장르 스킬(`school-violence`·`home-letter`·`meeting-minutes`)이 한다.

```bash
uv run python -m form_kit kit --kit kits/학교폭력                       # 서식과 칸 이름
uv run python -m form_kit kit --kit kits/출장                          # 출장 복명서·여비 명세서·연수 결과 보고서 견본(scripts/씨앗_출장.py)
uv run python -m form_kit fill 값.json --kit kits/학교폭력 -o 접수.hwpx  # 채우기(모르는 값은 빈칸으로 보고)
uv run python -m form_kit register 교육청서식.hwp --kit ~/hwpx-school/학교양식/우리교육청-학교폭력 --name 사안접수보고서
uv run python -m form_kit check --kit ~/hwpx-school/학교양식/우리교육청-학교폭력 --standard kits/학교폭력  # 짝짓기 점검(읽기만)
uv run python -m form_kit slots 서식.hwpx                               # 빈칸·자리표시 읽기만
uv run python -m form_kit rows 지난조치대장.hwpx --kit kits/회의록 --name 조치대장  # 다 쓴 문서의 명단 표 읽기만(다음 회의록 '지난조치'로)
uv run python -m form_kit survey 작년.hwp                               # 작년 문서의 해·요일 불일치
uv run python -m form_kit renew 작년.hwp 바꿀목록.json -o 올해.hwpx       # 바꾸고 남은 옛 값·요일 확인
uv run python -m form_kit pseudonymize 사안.hwpx -o 폴더   # 가명 새 파일 + 대응표(로컬), restore 사안_가명.hwpx --map 대응표.json로 되돌림
uv run python -m form_kit compare 계획서.hwpx 결과보고서.hwpx           # 두 문서 날짜·인원·금액·이름 대조(읽기만), 공문 요약 재료는 gist
uv run python -m form_kit review 받은공문.hwp                            # 결재 전 검토(읽기만): 요일·공문 꼴·맞춤법과 공문 표기·합계·개인정보
uv run python -m form_kit audit 계획서.hwpx --kit kits/평가계획 --standards 성취기준.txt  # 킷의 점검 규칙으로 읽기만
uv run python -m form_kit audit 계획서.hwpx --kit kits/평가계획 --standards "9과01, 9과02"  # 범위 글 = 그 영역 성취기준 모두
uv run python -m form_kit standards 9과01 광합성 --level 중 [--explain]  # 2022 개정 교육과정 성취기준 원문 찾기
uv run pytest -q
```

명단 일괄(상장·임명장) — 명단 한 줄마다 한 장, 모두를 이은 `모아찍기.hwpx`, 수상자 명단 표(`skills/award-batch`):

```bash
uv run python -m form_kit merge 명단.xlsx --kit kits/상장 --form 상장 -o 만든/상장 --preview   # 짝짓기·빈 자리만
uv run python -m form_kit merge 명단.xlsx --kit kits/상장 --form 상장 -o 만든/상장 \
    --common '{"수여일": "2026. 12. 7.", "학교장": "○○중학교장"}' --first-numbers '{"상장번호": "2026-15"}'
uv run python -m form_kit merge 반명단.xlsx --kit kits/명렬표 --form 이름표 -o 만든/이름표   # 책상 이름표 + 명렬표(skills/class-roster)
```

- 쓰는 공개 API: `hwpx_automation.forms.labels`(`form_slots`·`fill_by_path`), `hwpx_automation.mail_merge`
  (`inspect_mail_merge_placeholders`), python-hwpx `HwpxDocument`(`.hwp` 바로 열기, `tables.insert_rows`, `text.replace`).
- `kits/`(학교폭력·가정통신문·회의록)는 합성 견본이다(`scripts/씨앗_*.py`로 생성, 테스트가 바이트 일치 확인). 교육청 서식 원본은
  (`inspect_mail_merge_placeholders`·`load_mail_merge_rows`·`merge_template_rows`),
  python-hwpx `hwpx.tools.document_merge.append_document`·`hwpx.tools.id_integrity`(모아찍기), python-hwpx `HwpxDocument`(`.hwp` 바로 열기, `tables.insert_rows`, `text.replace`).
  저장소에 넣지 않는다.
- `kits/안전보건`도 합성 견본이다(`scripts/씨앗_안전보건.py`, `tests/test_safety_kit.py`). 흐름 착안은 kimjonghyeok62/safety-form(라이선스 없음 — 아이디어만, 코드·서식·글 가져오지 않음).
- `audit`(`form_kit/audit.py`)는 킷의 `"점검"` 규칙(합계·빈칸없음·묶음합계·성취기준·칸채움·들어있음·남은말·요일)으로
  다 쓴 문서를 읽기만 한다. 판정은 오류·경고·판정 불가(표를 못 찾음 — 통과 아님)·통과. `kits/평가계획`은 합성 견본이다
  (`scripts/씨앗_평가계획.py`). 점검 항목 아이디어는 [hong-jame/pyeongga-checker](https://github.com/hong-jame/pyeongga-checker)
  (라이선스 없음)에서 얻었고 코드·글은 가져오지 않았다.
- `data/성취기준/`은 2022 개정 교육과정 성취기준 6,444건이다 — [k-curriculum-2022](https://github.com/greatsong/k-curriculum-2022)
  (CC BY 4.0) `v3.0.0`, 원문은 교육부 고시. 출처·바꾼 것은 `data/성취기준/출처.md`, 다시 받기는 `scripts/성취기준_받기.py`(관리자용).
  선생님 PC는 내려받지 않는다(저장소에 담음 — 학교망에서 GitHub가 막혀도 첫 실행부터 된다). `standards`(`form_kit/standards.py`)와
  `audit`의 성취기준 규칙(교육과정에 없는 코드 경고, 범위 글로 빠진 성취기준)이 쓴다.
- 학교폭력 흐름(확인 한 번, 모르면 비움, 명사형 종결, 완곡한 동의서, 사안번호 하나로 통일)은
  [Nampard/school-violence-docs](https://github.com/Nampard/school-violence-docs)(MIT)의 작업 원칙을 참고했다. 코드와 서식은 가져오지 않았다.
- `kits/현장체험학습`도 합성 견본이다(`scripts/씨앗_현장체험학습.py`, 스킬 `skills/field-trip`). 서류를 한 번에 엮는 흐름은
  [WBmaker2/school-trip-builder](https://github.com/WBmaker2/school-trip-builder)에서 착안했다(라이선스 없음 — 생각만, 코드·글은 가져오지 않음).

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
