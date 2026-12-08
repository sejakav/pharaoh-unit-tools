@echo off
cd /d "%~dp0"
py startpos_build.py cleanup
py map_test.py restore
pause
