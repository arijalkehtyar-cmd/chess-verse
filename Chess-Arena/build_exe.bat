@echo off
cd /d "%~dp0"
.venv\Scripts\python -m pip install -r desktop\requirements.txt || exit /b 1
.venv\Scripts\python -m PyInstaller --noconfirm desktop\chess_arena.spec
