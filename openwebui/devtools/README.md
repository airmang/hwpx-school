# devtools — 등록과 끝까지 시험

Open WebUI가 깔린 서버에서 Open WebUI의 파이썬으로 돌린다(`jwt`·`requests`가 거기 있다).

```bash
cd openwebui/devtools
PY=~/.local/share/uv/tools/open-webui/bin/python      # uv tool 로 깐 경우
# 2시간짜리 관리자 토큰: 서버 서명 키로 만들어 tok 파일에만 둔다(화면에 찍지 않음, .gitignore)
$PY -c "import owui,sqlite3,os;c=sqlite3.connect(os.path.expanduser('~/.open-webui/webui.db'));uid=c.execute(\"select id from user where role='admin' order by created_at limit 1\").fetchone()[0];open('tok','w').write(owui.token(uid))"; chmod 600 tok

# owui_tool.py·system_prompt.md 를 올리고 Valves 를 채운다
BASE_MODEL=<로컬 모델 id> LLM_URL=http://127.0.0.1:8090/v1 $PY register.py

SUITE=suite.json  $PY run_suite.py   # 새 문서 7건(시험지는 "못 만든다"고 답해야 맞음)
SUITE=suite2.json $PY run_suite.py   # 학습지·수행평가 + 올린 파일 작업(att/ 합성 문서) 7건
```

- 결과는 `suite*_results.json`에 남는다. 건마다 걸린 시간, 도구 호출, 다운로드·미리보기 유무, 답 끝부분이 들어 있다.
- 시험 대화는 관리자 계정에 "[시험] …" 제목으로 남는다.
- `att/`의 문서는 모두 합성이다(가상중학교·가상시, 실제 학생 정보 없음).
