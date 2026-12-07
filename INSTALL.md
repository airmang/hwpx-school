# hwpx-school 설치

## 선생님이 설치할 때 (한 번만)

준비물: **Claude 앱**(claude.ai 계정으로 로그인), **한컴오피스 한/글**, 그리고 받은 파일 **하나**
(`hwpx-school-plugin.zip`). [Releases](https://github.com/airmang/hwpx-school/releases) 페이지 맨 위에서도 받을 수 있습니다.

1. Claude 앱 왼쪽 메뉴의 **Customize → Plugins**에서 **업로드**를 누르고 `hwpx-school-plugin.zip`을 고릅니다. **설치**를 누릅니다.
2. 새 대화를 열고 이렇게 적습니다: **hwpx-school 준비 확인해줘**
   처음 한 번은 필요한 프로그램을 스스로 받느라 몇 분 걸립니다. "준비가 끝났습니다"라고 답하면 끝입니다.

따로 설치할 프로그램은 없습니다. 플러그인이 처음 켜질 때 필요한 준비 프로그램(uv)을 알아서 받습니다.

**미리 준비해 두고 싶을 때(선택)**: `hwpx-school-준비-Windows.cmd`(Mac은 `hwpx-school-준비-Mac.command`)를 더블클릭하면
준비 프로그램을 미리 받고, 한/글이 깔려 있는지 알려 주고, Claude Code가 있으면 플러그인까지 등록합니다.
첫 대화가 빨라집니다. (Windows가 "PC 보호" 창을 띄우면 **추가 정보 → 실행**을 누릅니다.)

그다음부터는 평소 말로 요청하시면 됩니다.

- "우리 학교 원안지 양식 등록해줘" (빈 원안지 양식 파일을 대화창에 끌어다 놓고)
- "2학년 1학기 1차 정보 시험지 만들어줘. 15문제."
- "이 한/글 원안지를 원고로 바꿔줘" (원안지 파일을 끌어다 놓고)
- "3번 정답만 ④로 고쳐줘"
- "연습용으로 해줘" (학교 양식 없이 견본 양식으로 먼저 해 보기)

만든 시험지는 내 문서 폴더 안 `hwpx-school/만든문서`에, 학교 양식 설정은 `hwpx-school/학교양식`에 모입니다.

### 다른 방법: 저장소 주소로 설치

Claude 앱의 **Customize → Plugins → Add marketplace**에 `airmang/hwpx-school`을 적고, 목록에 나온 hwpx-school을
**설치**합니다. 업데이트는 같은 화면의 **Update**로 받습니다.

## 에이전트가 설치할 때

사용자가 이 저장소 주소(`https://github.com/airmang/hwpx-school`)만 주고 "설치해줘"라고 했을 때 따르는 순서다.
사용자에게 명령을 치게 하지 않는다 — 셸을 쓸 수 있으면 직접 하고, 끝나면 "Claude 앱(또는 이 프로그램)을 껐다 켠 뒤
'hwpx-school 준비 확인해줘'라고 말씀해 주세요" 한 줄만 전한다. 선생님께 하는 말은 `skills/hwpx-school/SKILL.md` §1.

1. **uv** — 플러그인으로 설치하면 건너뛴다: MCP 서버 시작 파일(`mcp/launch`, Windows는 `mcp/launch.cmd`)이 uv를 찾고,
   없으면 처음 한 번 사용자 홈의 `.local/bin`에 받는다(관리자 권한 없이). 다른 에이전트에 MCP를 직접 등록할 때도
   명령을 `uv` 대신 `<받은 자리>/mcp/launch`로 주면 uv를 따로 깔지 않아도 된다. 손으로 깔아야 하면
   - Windows: `powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"`
   - macOS·Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. **플러그인 / 도구 등록** — 쓰는 도구에 맞춰 하나.
   - Claude Code(셸에서 `claude --version`이 될 때): `claude plugin marketplace add airmang/hwpx-school` →
     `claude plugin install hwpx-school@hwpx-school`
   - `claude` 명령이 없을 때(Claude 앱 안의 Code 탭·Cowork는 `claude`가 PATH에 없다): 명령으로 등록하지 않는다.
     선생님께 한 동작만 부탁한다 — "Claude 앱 왼쪽 메뉴 **Customize → Plugins → Add marketplace**를 누르고
     `airmang/hwpx-school`을 적은 뒤, 목록에 나온 hwpx-school의 **설치**를 눌러 주세요."
     (zip 파일이 있으면 같은 화면의 **업로드**로 올려도 된다.) 그다음 새 대화에서 "hwpx-school 준비 확인해줘".
   - Codex·Antigravity 등 MCP와 스킬을 읽는 다른 에이전트: 저장소를 사용자 홈의 `hwpx-school-app/`에 받고
     (`git clone https://github.com/airmang/hwpx-school ~/hwpx-school-app`), MCP 서버를 등록한다 —
     명령 `<받은 자리>/mcp/launch`(Windows는 `<받은 자리>\mcp\launch.cmd`, 인자 없음, uv가 없으면 스스로 받는다),
     환경변수 `HWPX_SCHOOL_ROOT=<받은 자리>`.
     예(Codex): `codex mcp add hwpx-school --env HWPX_SCHOOL_ROOT=$HOME/hwpx-school-app -- $HOME/hwpx-school-app/mcp/launch`.
     스킬은 `<받은 자리>/skills/` 폴더 전부를 그 에이전트의 스킬 자리에 연결(또는 복사)한다.
3. **확인** — 도구 `check_setup`을 부른다(엔진을 미리 받고 한/글 연결을 본다). 도구를 부를 수 없는 단계면
   `uv run --project <받은 자리>/mcp pytest -q <받은 자리>/mcp/tests`로 서버만 확인한다.
4. 학교 양식·실문항은 저장소에 넣지 않는다 — 사용자 자료는 `~/hwpx-school/학교양식`·`~/hwpx-school/만든문서`.

## Gemini(학교 Google 계정)로 쓸 때

Claude 앱이 없어도 학교 Google 계정의 **Gemini**에서 서식 문서(가정통신문, 학교폭력 사안 서류, 회의록, 출장 복명서,
안전 점검표, 현장체험학습 서류, 상담·교권·방과후 서류, 평가 계획서 등)를 한/글 파일로 받을 수 있습니다.
Gemini가 내용을 쓰고, 한/글 파일은 **선생님 컴퓨터의 브라우저 안에서** 만들어집니다. 문서 파일을 어디로도 보내지 않습니다.

준비 (한 번만)

- **Gemini 스킬 추가** — 받은 스킬 링크를 열고 **스킬 추가**를 누릅니다.
  (직접 만들 때: Gemini 설정 → 스킬 → 만들기 → 직접 만들기. 이름 `hwpx-school`, 지침 칸에 `web/gemini/스킬_지침.md`
  내용을, 파일로 `web/gemini/서식목록.md`를 붙입니다.)
- 설치할 프로그램은 없습니다.

쓰기

1. Gemini에 "/hwpx-school 체험학습 안내 가정통신문 만들어줘, 회신서도"처럼 평소 말로 부탁합니다.
2. 답 맨 아래 코드 상자 오른쪽 위의 **복사** 단추를 누릅니다.
3. [변환 페이지](https://airmang.github.io/hwpx-school/)에서 파란 **붙여넣고 한/글 파일 받기** 단추를 누르면 파일이 내려받아집니다.
   (자주 쓰시면 변환 페이지를 즐겨찾기에 넣어 두세요.)

우리 학교 양식으로 받기 (한 번만): 변환 페이지 아래쪽 **우리 학교 양식으로 받기**에서 문서 종류를 고르고, 빈 양식 파일(.hwp, .hwpx)을
끌어다 놓습니다. 칸마다 자리를 짐작해 보여 주니 틀린 것만 고치고 **저장**을 누릅니다. 함께 받아지는 확인용 파일을 한/글로 열어
칸 이름이 제자리에 들어갔는지 봅니다. 그다음부터는 같은 문서가 우리 학교 양식으로 나옵니다(양식은 그 컴퓨터의 브라우저에만 저장).

Gemini가 "오류가 발생했습니다"라고 하면 **새 채팅**을 열고 다시 부탁합니다(긴 대화에서 잘 생깁니다).

Gemini로는 아직 안 되는 것: 시험지·학습지·보고서 조판, 상장 여러 장 한 번에, 한/글로 쪽 모양 확인.
이것들은 Claude 앱 플러그인으로 합니다. 학생 이름은 Gemini에 "학생A·학생B"로 적고, 받은 파일에서 실명으로 바꾸시길 권합니다.

## 알려진 한계 (시제품)

- 준비 프로그램(uv)은 플러그인 안에 넣지 않고 처음 켜질 때 받는다(astral.sh·github.com 접속 필요). 학교 인터넷이 이 주소를
  막으면 도구가 뜨지 않는다 — 정보 담당자에게 두 주소 허용을 부탁하거나, 열린 망에서 준비 파일을 한 번 돌린다.
- 처음 켤 때는 uv·Python을 받느라 MCP 서버가 늦게 뜬다. 앱이 기다리다 포기하면 새 대화에서 다시 부르면 된다(두 번째부터는 빠르다).
- 한/글로 쪽 모양을 확인하는 단계는 Windows·macOS 한컴오피스가 있어야 한다. 한/글 없이 되는 것: 원고 점검, 학습지·보고서 만들기.
