#!/bin/sh
# 더블클릭하면 터미널 창에서 돈다. uv(hwpx-school을 돌리는 준비 프로그램)가 없으면 설치한다.
echo ""
echo " hwpx-school 준비를 시작합니다. 1~2분 걸립니다. 이 창을 닫지 말아 주세요."
echo ""
if ! command -v uv >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/uv" ]; then
  curl -LsSf https://astral.sh/uv/install.sh | sh || {
    echo ""; echo " 준비 중 문제가 생겼습니다. 인터넷 연결을 확인하고 이 파일을 다시 더블클릭해 주세요."; exit 1; }
fi
echo ""
echo " 준비가 끝났습니다."
echo " Claude 앱을 완전히 껐다가(⌘Q) 다시 켠 뒤, 새 대화에서 이렇게 말씀해 주세요:"
echo ""
echo "     hwpx-school 준비 확인해줘"
echo ""
