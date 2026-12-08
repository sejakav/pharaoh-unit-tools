@echo off
rem Builds the edited map.hex from the untouched backup (CAIME's own save scrambles Dynasties regions),
rem then has CAIME process it (read only) and fixes the map data's region order.
rem Close the CAIME editor and keep RPFM open before running this.
cd /d "%~dp0"
set CAIME=%LOCALAPPDATA%\CampaignMapToolkit\current\CAIME.exe
set PROJ=%~dp0caime_projects\phar_combi
set MAP=%PROJ%\map.hex
set BASE=%PROJ%\backups\map_before_balat.hex
if not exist "%BASE%" (echo Missing %BASE% & goto failed)
if exist "%MAP%" if not exist "%PROJ%\backups\map_caime_scrambled.hex" copy /y "%MAP%" "%PROJ%\backups\map_caime_scrambled.hex" >nul
echo === 1/3 Writing the map edits into map.hex ===
py map_split.py "%BASE%" "%MAP%" map_edits\balat_split.json
if errorlevel 1 goto failed
echo.
echo === 2/3 Processing pathfinding, map data and lookup images (several minutes) ===
"%CAIME%" process -m "%MAP%" --pathfinding --map-data --lookup
if errorlevel 1 goto failed
echo.
echo === 3/3 Fixing the map data's region order ===
py fix_map_data.py
if errorlevel 1 goto failed
"%CAIME%" export-layer -m "%MAP%" --dir out\map_survey_after --layer regions --layer town-slots --format binary
echo.
echo All done. Tell Claude.
pause
exit /b 0
:failed
echo.
echo Something failed above. Send Claude a screenshot of this window.
pause
exit /b 1
