# hwpx-school 설치

## 선생님이 설치할 때 (한 번만, 5분)

준비물: **Claude 앱**(claude.ai 계정으로 로그인), **한컴오피스 한/글**, 그리고 받은 파일 두 개
(`hwpx-school-plugin.zip`, `hwpx-school-준비-Windows.cmd` — Mac이면 `hwpx-school-준비-Mac.command`).
두 파일은 [Releases](https://github.com/airmang/hwpx-school/releases) 페이지 맨 위에서도 받을 수 있습니다.

1. **`hwpx-school-준비-Windows.cmd`를 더블클릭합니다.** 검은 창이 뜨고 1~2분 뒤 "준비가 끝났습니다"가 나오면 아무 키나 눌러 닫습니다.
   (Windows가 "PC 보호" 창을 띄우면 **추가 정보 → 실행**을 누릅니다.)
2. **Claude 앱을 완전히 껐다가 다시 켭니다.**
3. 왼쪽 메뉴의 **Customize → Plugins**에서 **업로드**를 누르고 `hwpx-school-plugin.zip`을 고릅니다. **설치**를 누릅니다.
4. 새 대화를 열고 이렇게 적습니다: **hwpx-school 준비 확인해줘**
   처음 한 번은 프로그램을 받느라 몇 분 걸립니다. "준비가 끝났습니다"라고 답하면 끝입니다.

그다음부터는 평소 말로 요청하시면 됩니다.

- "우리 학교 원안지 양식 등록해줘" (빈 원안지 양식 파일을 대화창에 끌어다 놓고)
- "2학년 1학기 1차 정보 시험지 만들어줘. 15문제."
- "이 한/글 원안지를 원고로 바꿔줘" (원안지 파일을 끌어다 놓고)
- "3번 정답만 ④로 고쳐줘"
- "연습용으로 해줘" (학교 양식 없이 견본 양식으로 먼저 해 보기)

만든 시험지는 내 문서 폴더 안 `hwpx-school/만든문서`에, 학교 양식 설정은 `hwpx-school/학교양식`에 모입니다.

### 다른 방법: 저장소 주소로 설치

Claude 앱의 **Customize → Plugins → Add marketplace**에 `airmang/hwpx-school`을 적고, 목록에 나온 hwpx-school을
**설치**합니다. 업데이트는 같은 화면의 **Update**로 받습니다(1번 준비 파일은 그래도 한 번 필요합니다).

## 에이전트가 설치할 때

사용자가 이 저장소 주소(`https://github.com/airmang/hwpx-school`)만 주고 "설치해줘"라고 했을 때 따르는 순서다.
사용자에게 명령을 치게 하지 않는다 — 셸을 쓸 수 있으면 직접 하고, 끝나면 "Claude 앱(또는 이 프로그램)을 껐다 켠 뒤
'hwpx-school 준비 확인해줘'라고 말씀해 주세요" 한 줄만 전한다. 선생님께 하는 말은 `skills/hwpx-school/SKILL.md` §1.

1. **uv** — `uv --version`이 되면 건너뛴다. 없으면
   - Windows: `powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"`
   - macOS·Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. **플러그인 / 도구 등록** — 쓰는 도구에 맞춰 하나.
   - Claude Code: `claude plugin marketplace add airmang/hwpx-school` → `claude plugin install hwpx-school@hwpx-school`
   - Claude 앱(Cowork): 사용자에게 위 "다른 방법"(Add marketplace) 한 동작을 부탁한다.
   - Codex·Antigravity 등 MCP와 스킬을 읽는 다른 에이전트: 저장소를 사용자 홈의 `hwpx-school-app/`에 받고
     (`git clone https://github.com/airmang/hwpx-school ~/hwpx-school-app`), MCP 서버를 등록한다 —
     명령 `uv`, 인자 `run --quiet --project <받은 자리>/mcp hwpx-school-mcp`, 환경변수 `HWPX_SCHOOL_ROOT=<받은 자리>`.
     예(Codex): `codex mcp add hwpx-school --env HWPX_SCHOOL_ROOT=$HOME/hwpx-school-app -- uv run --quiet --project $HOME/hwpx-school-app/mcp hwpx-school-mcp`.
     스킬은 `<받은 자리>/skills/` 폴더 전부를 그 에이전트의 스킬 자리에 연결(또는 복사)한다.
3. **확인** — 도구 `check_setup`을 부른다(엔진을 미리 받고 한/글 연결을 본다). 도구를 부를 수 없는 단계면
   `uv run --project <받은 자리>/mcp pytest -q <받은 자리>/mcp/tests`로 서버만 확인한다.
4. 학교 양식·실문항은 저장소에 넣지 않는다 — 사용자 자료는 `~/hwpx-school/학교양식`·`~/hwpx-school/만든문서`.

## 알려진 한계 (시제품)

- 준비 프로그램(uv)은 플러그인 파일 안에 넣지 못해 준비 파일을 한 번 따로 실행해야 한다.
- macOS의 Claude 앱은 터미널의 PATH를 물려받지 않을 수 있어, uv를 `~/.local/bin`에 깔았는데도 도구가 안 보이면 앱을 다시 켠다.
- 한/글로 쪽 모양을 확인하는 단계는 Windows·macOS 한컴오피스가 있어야 한다. 한/글 없이 되는 것: 원고 점검, 학습지·보고서 만들기.
