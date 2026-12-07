@echo off
chcp 65001 >nul
title hwpx-school 준비
echo.
echo  hwpx-school 준비를 시작합니다.
echo  1~2분 걸립니다. 이 창을 닫지 말아 주세요.
echo.
where uv >nul 2>nul
if %errorlevel%==0 goto done
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
if exist "%USERPROFILE%\.local\bin\uv.exe" goto done
echo.
echo  준비 중 문제가 생겼습니다. 인터넷 연결을 확인하고 이 파일을 다시 더블클릭해 주세요.
echo.
pause
exit /b 1
:done
echo.
echo  준비가 끝났습니다.
echo  Claude 앱을 완전히 껐다가 다시 켠 뒤, 새 대화에서 이렇게 말씀해 주세요:
echo.
echo      hwpx-school 준비 확인해줘
echo.
pause
exit /b 0
