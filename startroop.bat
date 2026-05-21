@echo off
cd /D "%~dp0"
call .\venv\Scripts\activate.bat
python run.py
pause
