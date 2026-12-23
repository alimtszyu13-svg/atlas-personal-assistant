@echo off
cd /d C:\Users\Extra_PC\atlas
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
venv\Scripts\python.exe tests\run_all.py > logs\tests_win.txt 2>&1
venv\Scripts\python.exe tests\live_write_to.py > logs\live_write_to.txt 2>&1
echo done >> logs\tests_win.txt
