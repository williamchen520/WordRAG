@echo off
REM WordRAG D-drive project environment (ASCII only, no non-ASCII paths).
REM NOTE: this is a machine-local D-drive helper; its absolute paths only work on
REM this host. Do not treat user_data/ or these paths as release content.
REM Usage:  open cmd in D:\WordRAG, run "env.bat", then use python directly.
set "ETYMOLOGY_DATA_DIR=D:\WordRAG\data"
set "ETYMOLOGY_USER_DIR=D:\WordRAG\user_data"
set "PATH=D:\WordRAG\venv\Scripts;%PATH%"
set "PYTHONPATH=D:\WordRAG"
echo WordRAG D-drive environment ready.
echo   ETYMOLOGY_DATA_DIR=%ETYMOLOGY_DATA_DIR%
echo   ETYMOLOGY_USER_DIR=%ETYMOLOGY_USER_DIR%
echo   python=D:\WordRAG\venv\Scripts\python.exe
