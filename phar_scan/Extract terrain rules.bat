@echo off
rem Copies the rules for grass, ground clutter and every battle tile's textures out of the game packs (about 1.4 MB, into out\extracted).
cd /d "%~dp0"
py extract_files.py "terrain/vegetation/battle/*.xml" "terrain/tiles/battle/_tile_database/*.xml" > out\extract_terrain_rules.log
echo Done. The list of files is in out\extract_terrain_rules.log
pause
