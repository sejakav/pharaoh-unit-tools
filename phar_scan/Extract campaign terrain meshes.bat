@echo off
cd /d "%~dp0"
py extract_files.py "terrain/campaigns/phar_combi/global_meshes/*.logic_heights" "terrain/campaigns/phar_combi/global_map/*"
pause
