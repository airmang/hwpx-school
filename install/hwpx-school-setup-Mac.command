#!/bin/sh
# 선택 사항: 플러그인은 처음 켜질 때 준비 프로그램(uv)을 스스로 받는다. 이 파일은 그 일을 미리 해 두고
# (첫 대화가 빨라진다), 한/글이 깔려 있는지 보고, Claude Code가 있으면 플러그인까지 등록한다.
echo ""
echo " hwpx-school 준비를 시작합니다. 몇 분 걸릴 수 있습니다. 이 창을 닫지 말아 주세요."
echo ""
uv=$(command -v uv 2>/dev/null)
[ -z "$uv" ] && [ -x "$HOME/.local/bin/uv" ] && uv="$HOME/.local/bin/uv"
if [ -z "$uv" ]; then
  echo " [1/3] 준비 프로그램을 받는 중입니다..."
  curl -LsSf https://astral.sh/uv/install.sh 2>/dev/null | sh >/dev/null 2>&1
  [ -x "$HOME/.local/bin/uv" ] && uv="$HOME/.local/bin/uv"
fi
if [ -z "$uv" ]; then
  echo ""; echo " 준비 프로그램을 받지 못했습니다. 인터넷 연결을 확인하고 이 파일을 다시 더블클릭해 주세요."
  echo " (학교 인터넷이 막혀 있으면 정보 담당 선생님께 \"astral.sh, github.com 접속\"을 여쭤 주세요.)"
  exit 1
fi
echo " [1/3] 준비 프로그램 확인."
echo " [2/3] 필요한 프로그램을 미리 받는 중입니다..."
if "$uv" python install 3.13 >/dev/null 2>&1; then echo "       완료."; else echo "       미리 받지 못했습니다. 처음 쓸 때 다시 받습니다."; fi
if ls -d /Applications/Hancom\ Office\ HWP*.app >/dev/null 2>&1; then
  echo " [3/3] 한/글 확인."
else
  echo " [3/3] 한/글(한컴오피스 HWP)을 찾지 못했습니다."
  echo "       한/글이 없어도 학습지·보고서·서식 채우기는 됩니다. 시험지 쪽 모양 확인에는 한/글이 필요합니다."
fi
if command -v claude >/dev/null 2>&1; then
  echo ""; echo " Claude Code에도 hwpx-school을 등록합니다..."
  claude plugin marketplace add airmang/hwpx-school >/dev/null 2>&1
  claude plugin install hwpx-school@hwpx-school >/dev/null 2>&1
fi
echo ""
echo " 준비가 끝났습니다."
echo " Claude 앱에 플러그인을 아직 올리지 않았다면: Customize → Plugins → 업로드에서 hwpx-school-plugin.zip을 고르세요."
echo " 그다음 Cowork나 Code 탭의 새 대화에서 이렇게 말씀해 주세요:"
echo ""
echo "     hwpx-school 준비 확인해줘"
echo ""
