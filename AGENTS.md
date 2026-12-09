# hwpx-school — Agent Guide

## 제품 정의

학교에서 다루는 문서를 한글(HWPX)로 만든다 — 시험지(원안지)·학습지·수행평가 문제지, 이어서
가정통신문·학교 공문(기안)·평가계획 등. `python-hwpx` 엔진 위에 짓는 **별도 제품**이다.

## 헌법

1. **공개 API만 쓴다 — 복사하지 않고 의존한다.** 허용 범위는 `python-hwpx` 공개 API와
   `python-hwpx-automation`의 `public-modules.json` 등재 모듈. 내부(사설 헬퍼, 미등재 모듈)를
   만지고 싶어지면 그것은 상류 이슈다 — 상류에 올리고 우회 구현하지 않는다.
2. **두뇌는 스킬, 파이썬은 손.** 장르·학교 판단(문체·배치·위계·지울 것)은 스킬 문서와 킷(데이터)에
   둔다. 학교나 장르를 하나 더할 때 파이썬 코드가 늘어나면 설계 실패 신호다.
3. **근거는 실문서.** 기본값은 실제 문서 실측에서 유도하고 근거를 기록한다.
4. **점수 ≠ 제출 가능.** 기계 검사 결과는 "기계 잔존 N"으로만 쓴다. 최종 권위는 실제 한컴 렌더와
   교사(사용자) 검수다.
5. **성공 지표 = 실제 업무 문서를 이걸로 냈는가.** 기능 개수가 아니다.

## 이 저장소는 특정 학교용이 아니다

- 학교 킷·학교 스킬·서식 원본·실제 문항·학생 정보는 저장소에 넣지 않는다 — 각 사용자 로컬.
- 저장소에는 학교 무관 엔진·범용 스킬·합성 씨앗 킷·합성 테스트만 둔다. 씨앗 스켈레톤·합성 서식은
  python-hwpx 기본 템플릿에서 생성기로 만든다(`exam/tools/make_synthetic_form.py`,
  `worksheet/scripts/씨앗_스켈레톤.py`, `assessment/scripts/씨앗_스켈레톤.py`, `form/scripts/씨앗_*.py`).
- `exam/tests/test_no_school_names.py`는 로컬 킷 이름(`EXAM_KITS_DIR`)과 로컬 금칙어 파일
  (`HWPX_FORBIDDEN_FILE`)의 이름이 저장소에 들어오면 실패한다. 커밋 전에 돌린다.

## 사용자는 선생님이다

- 사용자는 대부분 컴퓨터에 익숙하지 않은 학교 선생님이다 — **사용성이 첫째다.** 선생님께 하는 말은
  `skills/hwpx-school/SKILL.md` §1(쉬운 말·명령어와 오류 코드 숨기기·한 번에 하나)을 따른다.
- 선생님이 쓰는 길은 플러그인(`.claude-plugin/`) + MCP 서버(`mcp/`)다. 엔진 명령의 결과·오류를 선생님 말로
  옮기는 일은 `mcp/hwpx_school_mcp/friendly.py`가 한다 — 엔진에 새 멈춤·검사 코드를 더하면 거기에도 더한다.
- `README.md`는 선생님용이다(업무별 문서, "이렇게 말씀하세요" 예시, 아직 안 되는 것). 엔진·테스트는 `docs/개발자.md`. 참고만 한 외부 저장소 이름은 README·스킬·문서에 적지 않는다. 남의 코드·데이터를 실제로 넣을 때 법이 요구하는 고지(MIT 저작권 문구, CC BY 데이터 출처 등)는 `NOTICE`와 그 데이터 폴더의 라이선스 파일에만 둔다.
  장르를 더하면 README의 두 표에 한 줄씩, `docs/개발자.md` 표에 한 줄을 더하고 "아직 안 되는 것"에서 지운다.
- 설치: 선생님용 `INSTALL.md`, 에이전트가 레포 주소만 받았을 때도 `INSTALL.md`의 "에이전트가 설치할 때".

## 구조

| 폴더 | 내용 | 스킬 |
|---|---|---|
| `exam/` | 원안지 조판 엔진 `exam_kit` — 학교 서식 파일 그대로 위에 조판, 새 학교 등록(`onboard`) | `skills/exam` |
| `worksheet/` | 학습지 조판(hwpx·docx) — 씨앗 킷 `kits/standard` | `skills/worksheet` |
| `assessment/` | 수행평가 문제지 조판 — 씨앗 킷 `kits/standard` | `skills/assessment` |
| `mcp/` | 엔진을 감싼 MCP 서버 — 쉬운 이름의 도구, 결과·오류를 선생님 말로 | `skills/hwpx-school` |
| `form/` | 정해진 서식 엔진 `form_kit` — 채우기(이름표 옆·아래 빈칸·`{{자리표시}}`·명단 표 행 늘림·쪽 넘김), 서식 등록·짝짓기 점검(`register`·`check`), 작년 문서 갱신(`renew`·`survey`), 명단 일괄(`merge`), 교과 평가 계획서(`evalplan` — python-hwpx-automation 평가계획 엔진), 에듀파인 기안 공문(`gian`·`gian-check`·`gian-read` — 기안기에 붙여 넣을 글, 파일 아님) | `skills/form`, 기안은 `skills/gian` |
| `form/kits/학교폭력`·`가정통신문`·`회의록` | 학교폭력 사안 서류, 가정통신문·회신서, 회의록 — 실제 한/글 서식(MIT)을 따른 견본(`출처.md`) | `skills/school-violence`, `skills/home-letter`, `skills/meeting-minutes` |
| (작년 문서) 킷 없음 · `form/kits/기안/표기규칙.json` | 작년 문서 갱신은 킷 없이, 기안 본문 검사(`gian-check`)의 맞춤법·공문 표기는 규칙 데이터 `표기규칙.json` | `skills/renew-document`, `skills/gian` |
| `form/kits/출장`·`안전보건`·`현장체험학습` | 출장 복명서·여비 명세서, 안전·중대재해 서류, 현장체험학습 서류(셋 다 표준 칸 이름만 — 학교·교육청 양식 등록) | `skills/business-trip`, `skills/school-safety`, `skills/field-trip` |
| `form/kits/교권보호`·`상담기록`·`방과후` | 교권 보호·상담 기록·방과후 서식 표준 칸 이름(견본 없음 — 학교 양식 등록) | `skills/teacher-rights`, `skills/counseling`, `skills/after-school` |
| `form/form_kit/evalplan.py` | 교과 평가 계획서 — 학교 빈 양식 + 계획 글(.md) → 채움본(`form_kit evalplan`, 채우기는 python-hwpx-automation `office.evalplan`) | `skills/assessment-plan` |
| `form/kits/상장` | 명단 일괄 — 한 줄마다 한 장(`merge`)·모아찍기·수상자 명단 | `skills/award-batch` |
| `form/kits/회의록` 후속 조치 | 결정 사항 → '후속 조치' 할 일(무엇을·누가·언제까지), 다음 회의록 '지난 조치 확인'으로 잇기 — 다 쓴 문서의 칸·명단 표 읽기 `form_kit rows`, 조치대장은 견본 없음(학교 양식 등록) | `skills/meeting-minutes` |
| `form/kits/명렬표` | 반 명단으로 명렬표(점검 칸)·책상 이름표(`form_kit merge`), 견본 `scripts/씨앗_명렬표.py` — 늘봄은 `방과후`, 연수 결과 보고서는 `출장`, 선택과목 상담은 `상담기록`, 민원 기록은 `교권보호`에 | `skills/class-roster` |
| `form/kits/문서대조` | 두 문서 맞춰 보기(`form_kit compare`: 날짜·인원·금액·이름), 같은 뜻 이름표는 `대조규칙.json`, 견본 `scripts/씨앗_문서대조.py` | `skills/compare-documents` |
| `form/kits/가명화` | 학생 개인정보 가명화 — 이름·주민번호·전화·주소를 학생A·전화1로 바꾼 새 파일 + 로컬 대응표, 되돌리기(`form_kit pseudonymize`/`restore`), 규칙 `가명규칙.json`, 견본 `scripts/씨앗_가명화.py` | `skills/pseudonymize` |
| `report/` | 보고서·계획서 — 자리표시 견본의 서식(장 제목 띠·□ㅇ- 위계) 그대로 조립, 씨앗 킷 `kits/standard` | `skills/report` |
| `report/` | 보고서·계획서 — 자리표시 견본의 서식(장 제목 띠·□ㅇ- 위계) 그대로 조립, 사진·로고(`{{역할.그림}}` 칸)·조직도(열 늘림), 씨앗 킷 `kits/standard` | `skills/report` |
| `openwebui/` | 작은 로컬 모델(Open WebUI)용 연결 — 모델은 `doc_guide`→`make_doc` 두 번 부르고 원고(마크다운)만 쓴다. 외국어 섞임·요일은 코드가 고치고, 서식은 `mcp` 도구 함수가 입힌다. 작성 안내는 `guides.py`(스킬 규칙을 줄인 것), 칸 이름은 `catalog.json`(form 킷에서 생성). hwpx-web Gemini Canvas도 같은 `guides.kinds()`·`guide(종류, host="canvas")`·`md2*`를 브라우저(Pyodide)에서 읽어 쓴다 — 종류·칸·작성 규칙은 여기서만 정하고 Canvas 시작 프롬프트에 적지 않는다. mcp 도구 함수의 이름·인자를 바꾸면 `openwebui/worker.py`도 고친다 | (스킬 대신 `openwebui/guides.py`) |

각 폴더는 독립 uv 프로젝트다(자기 `pyproject.toml`·`uv.lock`). 엔진 폴더에서 `uv run`으로 돌린다.

## 테스트와 한컴

- `exam`: `uv run pytest -q -m "not render"`(한컴 없이). 학교 킷이 필요한 테스트는 환경변수가 없으면 skip — `exam/README.md`.
- `report`: `uv run pytest -q`(한컴 렌더는 `-m hancom`).
- `form`: `uv run pytest -q`(한컴 없이). 견본 서식은 `scripts/씨앗_*.py`로 다시 만들고, 테스트가 바이트 일치를 본다.
- **견본은 실제 서식을 따른다.** 실제 한/글 서식(공개된 교육청 서식, 라이선스가 허락하는 실파일)을 재어 그 표·병합·결재란·문구를
  옮길 수 있는 장르만 `form/kits/<장르>`에 견본 서식을 둔다. 학교마다 모양이 다르고 기준 서식이 없는 장르(교권보호·상담기록·방과후·
  상장·출장·명렬표·현장체험학습·안전보건, 회의록의 조치대장)는 `kit.json`(표준 칸 이름·명단 머리·자리 이름, `"견본없음": true`)만 두고, 채우기는
  "학교 양식 필요"로 멈춰 선생님 양식 등록(`form_register` → 짝짓기 → 글 속 자리는 `form_mark`)으로 이어진다. 엔진 시험용 합성
  서식은 `form/tests/fixtures/kits/`에만 둔다(선생님께 보이지 않음). 지어 낸 모양을 견본으로 내놓지 않는다.
- `mcp`: `uv run pytest -q`(엔진·한컴 없이). 플러그인 모양은 `claude plugin validate .`.
- `openwebui`: `uv run pytest -q`(모델·엔진 없이). mcp 도구 함수 연결까지 보려면 `../mcp/.venv/bin/python -m pytest -q tests`. form 킷의 칸을 바꾸면 `cd form && uv run python ../openwebui/build_catalog.py`로 `catalog.json`을 다시 만든다.
- `worksheet`·`assessment`: `uv run --python 3.13 pytest -q`. **`-m`을 주지 않는다** — addopts가 한컴·외부 렌더 테스트를 빼는데 `-m`이 그 기본을 덮는다.
- 실제 한컴 렌더는 공용 자원이다: 한 번에 하나, 넣기 전 zip 검사, 다른 세션의 창·대화상자는 건드리지 않는다.
