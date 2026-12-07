# web — Gemini에서 쓰기 (서버 없음)

학교 Google 계정의 Gemini 웹은 파이썬을 돌리지 못하고, 만든 파일로 .hwpx를 주지도 못한다(2026-12 학교 계정으로 직접 확인).
그래서 **Gemini는 내용만 쓰고, 한/글 파일은 선생님 브라우저 안에서** 만든다. 서버는 두지 않는다.

```
Gemini 스킬(지침 + 서식목록.md)
   └─ 답 맨 끝 코드 상자: {"hwpx-school": 1, "킷", "서식", "값", "명단"}
        ├─ 크롬 확장: content.js가 코드 상자를 찾아 '한/글로 받기' 단추 → offscreen 문서 → 엔진
        └─ 변환 페이지(GitHub Pages): 복사 → 붙여넣고 받기 → 엔진
엔진 = Pyodide(WebAssembly 파이썬) + python-hwpx + python-hwpx-automation + form_kit + 견본 킷  (worker.mjs)
```

PC에서 도는 `form_kit fill`과 같은 코드가 돈다 — 같은 입력이면 바이트까지 같은 파일이 나온다.

| 파일 | 하는 일 |
|---|---|
| `src/engine/hwpx_school_web.py` | 입구: JSON 글 → 서식 찾기(킷 생략 가능, 이름이 겹치면 묻기) → `form_kit.fill` → 선생님 말 결과. 우리 학교 양식 등록(`register_school` 칸 자리 짐작 → `save_school` 저장·확인용 파일 → `make`가 그 양식으로) |
| `src/engine/worker.mjs`, `engine.mjs` | Pyodide 켜기·엔진 부르기, Gemini 답 글에서 내용 덩어리 찾기, 내려받기 |
| `src/site/` | 변환 페이지 |
| `src/extension/` | 크롬 확장(MV3). 원격 코드를 받을 수 없어 런타임 전부를 확장 안에 담는다(약 20MB) |
| `gemini/스킬_지침.md` | Gemini 스킬 지침(손으로 씀) |
| `gemini/서식목록.md` | 킷에서 자동 생성(`gemini_skill.py`) — 킷을 고치면 다시 만든다(시험이 확인) |
| `build.py` | `dist/web/site`, `dist/web/extension`, `dist/web/hwpx-school-chrome-<판>.zip` |

```bash
cd form && uv run pytest -q ../web/tests          # 모든 견본 서식을 입구로 채워 보기 + 서식목록 최신 확인
cd form && uv run python ../web/gemini_skill.py   # 서식목록.md 다시 만들기
node --test web/tests/*.test.mjs                          # 내용 찾기(페이지·확장 같은 규칙)
python3 web/build.py                              # 묶음 (npm·PyPI·Pyodide CDN에서 받음)
node web/tests/e2e.cjs                            # Chromium으로 변환 페이지와 가짜 Gemini 화면 위 확장 시험 (playwright 필요)
```

판 올리기: Pyodide·python-hwpx 판은 `build.py` 맨 위(`PYODIDE`, `PYPI`)에서 `form/uv.lock`과 맞춘다. 확장 판은 `src/extension/manifest.json`.
지금 선생님께 안내하는 길은 **변환 페이지**다. 크롬 확장은 웹스토어 개발자 등록(1회 등록비)이 필요해 준비만 해 두었다(코드·시험은 유지).
배포: `.github/workflows/web.yml` — main이면 변환 페이지를 Pages로, `v*` 태그면 확장 zip을 Releases로(크롬 웹스토어에는 손으로 올린다).

우리 학교 양식: 변환 페이지가 빈 양식을 `form_kit.register`로 넣고 표준 칸 이름마다 이름표가 같거나(띄어쓰기·괄호 무시) 품은 빈칸을 제안한다. 명단 표는 머리 행에서 열을 짝짓는다(`web.json`의 `열짝`). Gemini는 표준 칸 이름 그대로 쓰고, 파일을 만들 때 등록한 양식이 있으면 그것으로 채운다. 양식과 짝짓기는 브라우저 IndexedDB에만 둔다.

아직 브라우저에서 하지 않는 것: 명단 일괄(상장·이름표, `merge`), 확장 쪽 양식 등록, 시험지·학습지·보고서 엔진, 한/글 렌더 확인.
Gemini의 화면 구조(코드 상자 = `code-block > pre`)가 바뀌면 `content.js`의 `scan()`을 고친다.
