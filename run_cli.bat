@echo off
setlocal
cd /d "%~dp0"

set "PY_EXE=%~dp0runtime\python\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"

"%PY_EXE%" cli.py %*
