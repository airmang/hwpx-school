# openwebui — 작은 로컬 모델용 연결

학교 서버에 올린 작은 로컬 모델(예: 35B급 MoE)이 [Open WebUI](https://openwebui.com) 채팅에서 hwpx-school 서식 문서를 만들게 한다.
학교 밖으로 글이 나가지 않는다.

## 왜 따로 있나

작은 모델은 여러 도구를 차례로 이어 부르는 일에 약하다. MCP 도구를 그대로 붙이면 같은 도구를 되풀이해 부르다 멈추곤 한다.
여기서는 일을 나눈다.

- **모델:** 원고를 마크다운으로 쓴다.
- **코드:** 서식을 입힌다.

새 문서는 `doc_guide` → `make_doc` 두 번의 호출로 끝난다. 시험에서는 한 건에 12~24초 걸렸다.

```
모델: doc_guide(종류)          → 짧은 작성 안내(칸 이름·원고 꼴·글쓰기 규칙, 850~1,300자)
모델: make_doc(종류, 파일명, 마크다운)
  → langfix   외국어 섞임 찾기(규칙) → 그 줄만 모델로 한 번 더 교정
  → dates     '4. 5.(일)' 같은 요일을 달력으로 맞춤(연도를 모르면 (○)로 비우고 알림)
  → md2report / md2form / md2gian / 머리말 정리(학습지·수행평가)
  → hwpx_school_mcp.server 의 도구 함수(report_build·form_fill·gian_body·worksheet_build·assessment_build)
  → 다운로드 링크 + 미리보기 그림(python-hwpx-automation render_preview, 근사 조판)
```

## 되는 것 / 안 되는 것

| 되는 것 | |
|---|---|
| 새로 만들기 | 계획서·결과보고서, 가정통신문(회신서 포함), 회의록, 기안문(에듀파인에 붙여 넣을 글), 학교폭력 서류 5종, 학습지, 수행평가 문제지(학생용·정답용) |
| 올린 파일 다루기 | 두 문서 대조, 작년 문서를 올해로(제출본 + 형광펜 확인본), 가명 처리와 실명 되돌리기, 읽기·요약 |

**안 되는 것**
- **시험지(원안지):** 조판에 한컴 한/글이 있어야 한다. 리눅스 서버에서는 만들 수 없다.
- **견본 없는 장르:** 출장, 현장체험학습, 안전보건, 교권보호, 상담기록, 방과후, 상장, 명렬표가 해당한다. 학교 양식을 먼저 등록해야 한다.

**알아 둘 점**
- 미리보기는 근사 그림이다. 한/글의 실제 줄바꿈·쪽나눔과 다를 수 있다.
- 가명 처리는 성을 뺀 이름("길동이는")을 바꾸지 못한다. 그런 곳이 남으면 표시 파일(`*.남음`)을 둔다. `read_doc`은 선생님이 확인하기 전까지 그 파일을 읽지 않는다.

## 파일

| 파일 | 하는 일 | 실행 파이썬 |
|---|---|---|
| `owui_tool.py` | Open WebUI 도구(함수 8개). 설정은 Valves | Open WebUI |
| `system_prompt.md` | 모델 시스템 프롬프트 | — |
| `worker.py` | 작업기(JSON 입출력): 안내, 만들기, 파일 다루기 | `mcp/.venv/bin/python` |
| `hwpx_side.py` | 한/글 파일 읽기와 미리보기 | `form/.venv/bin/python` |
| `guides.py` | 문서 종류 목록과 작성 안내 | |
| `md2report.py`, `md2form.py`, `md2gian.py` | 마크다운을 엔진 입력으로 바꾼다 | |
| `langfix.py`, `dates.py` | 외국어 섞임 교정, 요일 맞춤 | |
| `settings.py` | 자리와 설정(환경변수) | |
| `catalog.json`, `build_catalog.py` | 서식별 칸·명단·자리표시 이름(견본 킷에서 뽑음) | `form` |
| `devtools/` | Open WebUI 등록, 실제 모델로 끝까지 시험 | Open WebUI |

## 설치

1. 엔진을 준비한다. 저장소 뿌리에서 `cd mcp && uv sync`, `cd form && uv sync`를 한 번씩 돌린다. report·worksheet·assessment는 처음 쓸 때 저절로 준비된다.
2. Open WebUI 관리자 화면 → 작업 공간 → 도구에 `owui_tool.py` 내용을 붙여 넣는다.
3. 도구 설정(Valves)을 채운다.
   - `school_root`: 이 저장소 자리
   - `llm_url`: 외국어 섞임을 고칠 OpenAI 호환 주소(예: `http://127.0.0.1:8090/v1`). 비우면 섞인 낱말을 찾아 알리기만 한다.
   - `school_home`, `docs_root`: 비우면 `~/hwpx-school`, `~/hwpx-school/만든문서/로컬모델`
4. 모델을 하나 만든다.
   - 바탕은 서버의 로컬 모델로 한다.
   - 시스템 프롬프트에 `system_prompt.md`를 넣는다.
   - 도구에 이 도구를 붙이고, 함수 호출은 Native로 한다.
   - 파일 내용 자동 넣기(file context)는 끈다.
   - `devtools/register.py`가 2~4를 한 번에 한다(`devtools/README.md`).
5. 학교 기본 정보는 `<school_home>/학교 정보.json`에 둔다. 형식은 `학교 정보.예시.json`을 본다. 가정통신문 머리의 학교명·주소·전화 같은 칸이 저절로 채워진다. 저장소에는 넣지 않는다.
6. 학교 양식을 등록했으면 `cd form && uv run python ../openwebui/build_catalog.py --home`으로 칸 목록을 다시 만든다.

## 시험

```bash
cd openwebui && uv run pytest -q                      # 변환기·설정(모델·엔진 없이 몇 초)
../mcp/.venv/bin/python -m pytest -q tests            # + mcp 도구 함수 연결 확인
```

실제 모델로 끝까지 하는 시험은 `devtools/README.md`를 본다. 화면과 같이 대화방 id와 메시지 id로 보내야 서버가 도구를 실행한다.
