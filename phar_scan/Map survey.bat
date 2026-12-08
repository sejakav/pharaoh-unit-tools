@echo off
rem Reads the CAIME project's layers so Claude can plan map edits. Changes nothing.
cd /d "%~dp0"
set CAIME=%LOCALAPPDATA%\CampaignMapToolkit\current\CAIME.exe
set MAP=%~dp0caime_projects\phar_combi\map.hex
set OUT=%~dp0out\map_survey
if not exist "%OUT%" mkdir "%OUT%"
echo Reading the map (this takes a minute or two)...
"%CAIME%" query -m "%MAP%" --info --layers > "%OUT%\info.txt" 2>&1
"%CAIME%" query -m "%MAP%" --swatches --layer regions --layer town-slots > "%OUT%\swatches.txt" 2>&1
"%CAIME%" fill-swatches -m "%MAP%" --layer regions --dry-run > "%OUT%\fill_swatches.txt" 2>&1
"%CAIME%" export-layer -m "%MAP%" --dir "%OUT%" --layer regions --layer town-slots --layer town-sprawl --layer impassable --format binary > "%OUT%\export.txt" 2>&1
dir /b "%OUT%"
echo Done. Tell Claude.
pause
