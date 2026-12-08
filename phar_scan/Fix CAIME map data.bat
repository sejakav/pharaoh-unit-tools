@echo off
cd /d "%~dp0"
py fix_map_data.py %*
pause
