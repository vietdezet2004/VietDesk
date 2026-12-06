@echo off
cd /d "%~dp0"
python -m venv .venv || exit /b 1
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || exit /b 1
".venv\Scripts\python.exe" -X utf8 -m vietdesk.runtime || exit /b 1
echo Setup complete. Open Start-VietDesk.cmd.
pause
