@echo off
rem One-time setup for the Pharaoh unit tools: checks Python and the game folder, finds Blender, installs or updates
rem the Total War Unit Bridge add-on in it, and makes a desktop shortcut to Unit Editor.bat. Safe to run again.
rem Never changes the game's own files. (Written by a separate AI, roadmap A11; the work is done by setup.py.)
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python is not installed, or not on the path.
  echo Install the newest Python from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" in its installer. Then run Setup.bat again.
  pause
  exit /b 1
)
py -3 setup.py %*
pause
