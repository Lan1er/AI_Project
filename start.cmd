@echo off
setlocal
cd /d "%~dp0"
call "%~dp0runtime.cmd"
if not exist "%FOREXAM_ENV%\.venv\Scripts\pythonw.exe" (
    echo Missing ForExam environment. See README.md
    pause
    exit /b 1
)
if /i "%~1"=="--check" exit /b 0
start "" "%FOREXAM_ENV%\.venv\Scripts\pythonw.exe" -m forexam

