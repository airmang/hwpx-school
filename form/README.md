# form — 정해진 서식의 빈칸 채우기

학교폭력 사안 보고서·동의서, 가정통신문, 회의록처럼 **모양은 교육청·학교가 정해 두고 칸만 채우는** 한/글 문서를 다룬다.
서식 파일은 그대로 두고, 이름표 옆·아래의 빈 칸과 `{{자리표시}}`에 글만 넣는다. 명단 표는 머리 행 아래로 한 사람씩
채우고, 모자라면 행을 늘린다. 판단(어느 칸에 무엇을, 어떤 문체로)은 `skills/form`과 장르 스킬(`school-violence`·`home-letter`·`meeting-minutes`)이 한다.

```bash
uv run python -m form_kit kit --kit kits/학교폭력                       # 서식과 칸 이름
uv run python -m form_kit kit --kit kits/출장                          # 견본 없는 장르: 표준 칸 이름과 '양식필요'
uv run python -m form_kit mark --kit <학교킷> --name 상장 '{"홍길동": "수상자"}'  # 등록한 서식의 보기 글 → 자리표시
uv run python -m form_kit fill 값.json --kit kits/학교폭력 -o 접수.hwpx  # 채우기(모르는 값은 빈칸으로 보고)
uv run python -m form_kit register 교육청서식.hwp --kit ~/hwpx-school/학교양식/우리교육청-학교폭력 --name 사안접수보고서
uv run python -m form_kit check --kit ~/hwpx-school/학교양식/우리교육청-학교폭력 --standard kits/학교폭력  # 짝짓기 점검(읽기만)
uv run python -m form_kit slots 서식.hwpx                               # 빈칸·자리표시 읽기만
uv run python -m form_kit rows 지난회의록.hwpx --kit kits/회의록 --name 회의록  # 다 쓴 문서의 칸·명단 표 읽기만(다음 회의록 '지난 조치 확인'으로)
uv run python -m form_kit survey 작년.hwp                               # 작년 문서의 해·요일 불일치
uv run python -m form_kit renew 작년.hwp 바꿀목록.json -o 올해.hwpx       # 바꾸고 남은 옛 값·요일 확인
uv run python -m form_kit pseudonymize 사안.hwpx -o 폴더   # 가명 새 파일 + 대응표(로컬), restore 사안_가명.hwpx --map 대응표.json로 되돌림
uv run python -m form_kit compare 계획서.hwpx 결과보고서.hwpx           # 두 문서 날짜·인원·금액·이름 대조(읽기만)
uv run python -m form_kit review 받은공문.hwp                            # 결재 전 검토(읽기만): 요일·공문 꼴·맞춤법과 공문 표기·합계·개인정보
uv run python -m form_kit evalplan 빈양식.hwpx 계획글.md -o 평가계획.hwpx  # 교과 평가 계획서(학교 양식 그대로)
uv run python -m form_kit gian 기안.json -o 폴더 [--before 작년.json]   # 에듀파인 기안 공문(붙여 넣을 글, 보관용 .txt)
uv run python -m form_kit gian-check 본문.txt                       # 다 쓴 기안 본문 검사
uv run python -m form_kit gian-read 작년공문.hwp|.odt|.txt|-         # 작년 공문 읽기(구조·바꿀거리)
uv run pytest -q
```

명단 일괄(상장·임명장) — 명단 한 줄마다 한 장, 모두를 이은 `모아찍기.hwpx`, 수상자 명단 표(`skills/award-batch`):

```bash
uv run python -m form_kit merge 명단.xlsx --kit <학교 상장 설정> --form 상장 -o 만든/상장 --preview   # 짝짓기·빈 자리만
uv run python -m form_kit merge 명단.xlsx --kit <학교 상장 설정> --form 상장 -o 만든/상장 \
    --common '{"수여일": "2026. 12. 7.", "학교장": "○○중학교장"}' --first-numbers '{"상장번호": "2026-15"}'
uv run python -m form_kit merge 반명단.xlsx --kit <학교 명렬표 설정> --form 이름표 -o 만든/이름표   # 책상 이름표 + 명렬표(skills/class-roster)
```

- 쓰는 공개 API: `hwpx_automation.forms.labels`(`form_slots`·`fill_by_path`), `hwpx_automation.mail_merge`
  (`inspect_mail_merge_placeholders`), python-hwpx `HwpxDocument`(`.hwp` 바로 열기, `tables.insert_rows`, `text.replace`).
- 명단 일괄(`merge`)은 `hwpx_automation.mail_merge`(`inspect_mail_merge_placeholders`·`load_mail_merge_rows`·`merge_template_rows`),
  python-hwpx `hwpx.tools.document_merge.append_document`·`hwpx.tools.id_integrity`(모아찍기)를 쓴다.
- `kits/학교폭력`·`가정통신문`·`회의록`은 실제 한/글 서식(MIT)에 채울 자리만 표시한 견본이다(`scripts/씨앗_학교폭력.py`,
  `scripts/씨앗_통신문_회의록.py` — 원본 폴더를 받아 만든다. 출처·바꾼 것은 각 킷의 `출처.md`). 학교·교육청 서식 원본은
  저장소에 넣지 않는다. 엔진 시험용 합성 서식은 `tests/fixtures/kits/`(`scripts/씨앗_시험용_*.py`, 테스트가 바이트 일치 확인).
- `kits/안전보건`은 교육청마다 서식이 달라 견본 없이 표준 칸 이름만 둔다. 엔진 시험용 합성 서식은 `tests/fixtures/kits/안전보건`(`scripts/씨앗_안전보건.py`, `tests/test_safety_kit.py`).
- `evalplan`(`form_kit/evalplan.py`)은 python-hwpx-automation 평가계획 엔진(`fill_evalplan`·`finalize_evalplan`)을 잇는다.
  계획 글의 꼴은 `skills/assessment-plan/계획글_꼴.md`. 저장소에 평가계획 양식은 두지 않는다(시험은 엔진을 바꿔 끼워 잇는 일만 본다).
- 교권보호·상담기록·방과후·상장·출장·명렬표·현장체험학습은 견본 서식이 없다(`kit.json`만, `"견본없음": true`) —
  채우면 `학교 양식 필요`로 멈춘다. 이 장르의 엔진 시험용 합성 서식과 생성기 출력은 `tests/fixtures/kits/`에 있다.

