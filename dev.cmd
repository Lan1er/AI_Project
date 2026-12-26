@echo off
setlocal
cd /d "%~dp0"
call "%~dp0runtime.cmd"
if not exist "%FOREXAM_ENV%\.venv\Scripts\python.exe" (
    echo ForExam Python environment not found.
    exit /b 1
)
set "PIP_CACHE_DIR=%FOREXAM_ENV%\cache\pip"
set "UV_CACHE_DIR=%FOREXAM_ENV%\cache\uv"
set "UV_PYTHON_INSTALL_DIR=%FOREXAM_ENV%\python"
set "UV_PYTHON_BIN_DIR=%FOREXAM_ENV%\tools\bin"
set "UV_PROJECT_ENVIRONMENT=%FOREXAM_ENV%\.venv"
set "HF_HOME=%FOREXAM_ENV%\cache\huggingface"
set "TIKTOKEN_CACHE_DIR=%FOREXAM_ENV%\cache\tiktoken"
set "PYINSTALLER_CONFIG_DIR=%FOREXAM_ENV%\cache\pyinstaller"
set "PATH=%FOREXAM_ENV%\tools\uv\bin;%PATH%"
call "%FOREXAM_ENV%\.venv\Scripts\activate.bat"
if errorlevel 1 exit /b 1
python -B -c "import sys, pathlib, os; print(sys.executable, sys.version.split()[0]); assert pathlib.Path(sys.prefix)==pathlib.Path(os.environ['FOREXAM_ENV'])/'.venv'"
if errorlevel 1 exit /b 1
if /i "%~1"=="--check" exit /b 0
"%ComSpec%" /d /k
