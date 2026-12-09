@echo off
rem Copies the game files the unit tools ask for (all database tables, plus out\wanted_files.txt) into out\tools_files.zip
rem (read-only on the game; written by a separate AI for the unit tools).
cd /d "%~dp0"
py -3 extract_for_tools.py
pause
