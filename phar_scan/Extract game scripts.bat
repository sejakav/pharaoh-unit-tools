@echo off
cd /d "%~dp0"
rem Copies the game's campaign scripts (about 19 MB) to out\extracted\script, so the editor's author can read how Pharaoh's systems work.
py extract_files.py "script/campaign/*.lua" "script/_lib/*.lua"
pause
