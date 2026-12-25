@echo off
setlocal
cd /d "%~dp0"
set "ROOT=%~dp0."
if not exist "%ROOT%\.venv\Scripts\pythonw.exe" (
    echo Missing ForExam environment. See README.md
    pause
    exit /b 1
)
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "TEMP=%ROOT%\tmp"
set "TMP=%TEMP%"
start "" "%ROOT%\.venv\Scripts\pythonw.exe" -m forexam

