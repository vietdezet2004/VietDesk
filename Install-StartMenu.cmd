@echo off
setlocal
cd /d "%~dp0"

set "APP_DIR=%LOCALAPPDATA%\Programs\VietDesk"

if not exist "%APP_DIR%" mkdir "%APP_DIR%" || exit /b 1
robocopy "%~dp0vietdesk" "%APP_DIR%\vietdesk" /E /XD __pycache__ /R:2 /W:1 >nul
if errorlevel 8 exit /b 1
for %%F in (requirements.txt Start-VietDesk.cmd Setup-VietDesk.cmd README.md) do (
    copy /y "%~dp0%%F" "%APP_DIR%\" >nul || exit /b 1
)

set "SCRCPY_WIN=scrcpy-win64-v5.0.1"
set "VENDOR_SOURCE=%~dp0vendor\%SCRCPY_WIN%"
set "VENDOR_INSTALL=%APP_DIR%\vendor\%SCRCPY_WIN%"
cd /d "%APP_DIR%" || exit /b 1

if not exist "%APP_DIR%\.venv\Scripts\pythonw.exe" (
    python -m venv "%APP_DIR%\.venv" || exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || exit /b 1
".venv\Scripts\python.exe" -c "from vietdesk.runtime import runtime; runtime()" >nul 2>&1
if errorlevel 1 (
    if exist "%VENDOR_SOURCE%\adb.exe" (
        robocopy "%VENDOR_SOURCE%" "%VENDOR_INSTALL%" /E /R:2 /W:1 >nul
        if errorlevel 8 exit /b 1
    )
    ".venv\Scripts\python.exe" -c "from vietdesk.runtime import runtime; runtime()" >nul 2>&1
    if errorlevel 1 ".venv\Scripts\python.exe" -X utf8 -m vietdesk.runtime || exit /b 1
)

powershell -NoProfile -Command ^
  "$ErrorActionPreference = 'Stop'; " ^
  "$path = Join-Path ([Environment]::GetFolderPath('Programs')) 'VietDesk.lnk'; " ^
  "$sc = (New-Object -ComObject WScript.Shell).CreateShortcut($path); " ^
  "$sc.TargetPath = Join-Path $env:APP_DIR '.venv\Scripts\pythonw.exe'; " ^
  "$sc.Arguments = '-m vietdesk'; " ^
  "$sc.WorkingDirectory = $env:APP_DIR; " ^
  "$sc.IconLocation = Join-Path $env:APP_DIR 'vietdesk\vietdesk.ico'; " ^
  "$sc.Description = 'VietDesk - Chia se chuot, ban phim va clipboard voi Android'; " ^
  "$sc.Save(); Write-Output ('Da cai dat VietDesk vao Start Menu: ' + $path)"

if errorlevel 1 (
    echo Khong tao duoc shortcut trong Start Menu.
    exit /b 1
)

if /i not "%~1"=="--quiet" pause
