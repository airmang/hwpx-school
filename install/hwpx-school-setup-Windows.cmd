@echo off
chcp 65001 >nul
title hwpx-school 준비
rem 선택 사항: 플러그인은 처음 켜질 때 준비 프로그램(uv)을 스스로 받는다. 이 파일은 그 일을 미리 해 두고
rem (첫 대화가 빨라진다), 한/글이 깔려 있는지 보고, Claude Code가 있으면 플러그인까지 등록한다.
echo.
echo  hwpx-school 준비를 시작합니다.
echo  몇 분 걸릴 수 있습니다. 이 창을 닫지 말아 주세요.
echo.

rem ── 1. 준비 프로그램(uv) ──
set "UVEXE="
for %%I in (uv.exe) do set "UVEXE=%%~$PATH:I"
if not defined UVEXE if exist "%USERPROFILE%\.local\bin\uv.exe" set "UVEXE=%USERPROFILE%\.local\bin\uv.exe"
if defined UVEXE goto uvok
echo  [1/3] 준비 프로그램을 받는 중입니다...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" >nul 2>nul
if exist "%USERPROFILE%\.local\bin\uv.exe" set "UVEXE=%USERPROFILE%\.local\bin\uv.exe"
if defined UVEXE goto uvok
echo.
echo  준비 프로그램을 받지 못했습니다. 인터넷 연결을 확인하고 이 파일을 다시 더블클릭해 주세요.
echo  (학교 인터넷이 막혀 있으면 정보 담당 선생님께 "astral.sh, github.com 접속"을 여쭤 주세요.)
echo.
pause
exit /b 1
:uvok
echo  [1/3] 준비 프로그램 확인.

rem ── 2. 파이썬을 미리 받아 둔다(첫 대화가 빨라진다) ──
rem Store판 Claude 앱은 AppData를 앱 전용 가상 폴더로 돌린다 — 파이썬은 AppData 밖(플러그인 시작 파일과 같은 자리)에 둔다.
if not defined UV_PYTHON_INSTALL_DIR set "UV_PYTHON_INSTALL_DIR=%USERPROFILE%\.local\share\uv\python"
echo  [2/3] 필요한 프로그램을 미리 받는 중입니다...
"%UVEXE%" python install 3.13 >nul 2>nul
if errorlevel 1 (echo        미리 받지 못했습니다. 처음 쓸 때 다시 받습니다.) else (echo        완료.)

rem ── 3. 한/글 ──
reg query "HKCR\HWPFrame.HwpObject" >nul 2>nul
if errorlevel 1 (
  echo  [3/3] 한/글^(한컴오피스^)을 찾지 못했습니다.
  echo        한/글이 없어도 학습지·보고서·서식 채우기는 됩니다. 시험지 쪽 모양 확인에는 한/글이 필요합니다.
) else (
  echo  [3/3] 한/글 확인.
)

rem ── Claude Code가 깔린 PC면 플러그인까지 등록 ──
where claude >nul 2>nul
if errorlevel 1 goto done
echo.
echo  Claude Code에도 hwpx-school을 등록합니다...
call claude plugin marketplace add airmang/hwpx-school >nul 2>nul
call claude plugin install hwpx-school@hwpx-school >nul 2>nul

:done
echo.
echo  준비가 끝났습니다.
echo  Claude 앱에 플러그인을 아직 올리지 않았다면: Customize - Plugins - 업로드에서 hwpx-school-plugin.zip을 고르세요.
echo  그다음 Cowork나 Code 탭의 새 대화에서 이렇게 말씀해 주세요:
echo.
echo      hwpx-school 준비 확인해줘
echo.
pause
exit /b 0
