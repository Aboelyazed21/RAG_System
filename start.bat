@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt -r web\requirements.txt
python main.py
pause
