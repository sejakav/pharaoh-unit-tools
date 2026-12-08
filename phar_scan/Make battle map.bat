@echo off
rem Makes a battle map from a brief. Drag a brief (.json) onto this file, or run it as it is to make the sample.
cd /d "%~dp0"
if "%~1"=="" (
  py battlemap_run.py battle_briefs\zeleia_field_01.json
) else (
  py battlemap_run.py "%~1"
)
pause
