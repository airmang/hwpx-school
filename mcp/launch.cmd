@echo off
rem hwpx-school MCP server launcher (Windows). The plugin calls "mcp/launch" without an extension
rem and Windows picks this file. If uv is missing it is downloaded once, so teachers install nothing.
rem stdout is the MCP channel: every message and installer log goes to stderr only.
rem Keep this file ASCII-only: cmd reads it in the OEM code page (949 on Korean Windows).
setlocal
set "HERE=%~dp0"
rem Microsoft Store Claude app: writes under AppData go to a per-app virtual folder, so the junction uv
rem makes for Python points at a path that does not exist ("Missing expected target directory").
rem Keep Python outside AppData, next to uv (~\.local). The setup file uses the same folder.
if not defined UV_PYTHON_INSTALL_DIR set "UV_PYTHON_INSTALL_DIR=%USERPROFILE%\.local\share\uv\python"
set "UVEXE="
if defined HWPX_SCHOOL_UV if exist "%HWPX_SCHOOL_UV%" set "UVEXE=%HWPX_SCHOOL_UV%"
if not defined UVEXE for %%I in (uv.exe) do set "UVEXE=%%~$PATH:I"
if not defined UVEXE if exist "%USERPROFILE%\.local\bin\uv.exe" set "UVEXE=%USERPROFILE%\.local\bin\uv.exe"
if not defined UVEXE if exist "%USERPROFILE%\.cargo\bin\uv.exe" set "UVEXE=%USERPROFILE%\.cargo\bin\uv.exe"
if not defined UVEXE if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\uv.exe" set "UVEXE=%LOCALAPPDATA%\Microsoft\WinGet\Links\uv.exe"
if defined UVEXE goto run

echo hwpx-school: installing uv once (1-2 minutes) 1>&2
powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" <nul 1>&2
if exist "%USERPROFILE%\.local\bin\uv.exe" set "UVEXE=%USERPROFILE%\.local\bin\uv.exe"
if defined UVEXE goto run
echo hwpx-school: UV_MISSING - could not download uv. Check the internet connection. 1>&2
exit /b 1

:run
set "HWPX_SCHOOL_UV=%UVEXE%"
for %%D in ("%UVEXE%") do set "PATH=%%~dpD;%PATH%"
if not defined HWPX_SCHOOL_ROOT for %%R in ("%HERE%..") do set "HWPX_SCHOOL_ROOT=%%~fR"
"%UVEXE%" run --quiet --project "%HERE%." hwpx-school-mcp
exit /b %errorlevel%
