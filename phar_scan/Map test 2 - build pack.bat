@echo off
rem Runs the game to build the campaign start and AI map data for the edited map, then builds the test pack.
rem Close the game and its launcher first. The game window opens and closes by itself (10-30 minutes).
cd /d "%~dp0"
py startpos_build.py run
pause
