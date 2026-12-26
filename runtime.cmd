@echo off
if not defined FOREXAM_ENV if exist "%~dp0.local\runtime.txt" set /p "FOREXAM_ENV="<"%~dp0.local\runtime.txt"
if not defined FOREXAM_ENV set "FOREXAM_ENV=%~dp0."
for %%I in ("%FOREXAM_ENV%") do set "FOREXAM_ENV=%%~fI"
if not defined FOREXAM_TIKA_JAR set "FOREXAM_TIKA_JAR=%FOREXAM_ENV%\tools\tika-app-3.4.0.jar"
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
if exist "%FOREXAM_ENV%\tmp\" set "TEMP=%FOREXAM_ENV%\tmp"
set "TMP=%TEMP%"
