@echo off
rem Copies the files the battle map catalogue learns from out of the game packs (about 100 MB, into out\extracted):
rem prefabs, building logic files, vegetation rules, and the tree models (their shapes: how far each crown reaches, and which way it leans).
cd /d "%~dp0"
py extract_files.py "prefabs/*.bmd" "prefabs/*.vegetation" "rigidmodels/buildings/*/*.cs2.parsed" "battleterrain/vegetation/*.xml" "battleterrain/vegetation/trees/*/*.rigid_model_v2" "battleterrain/vegetation/trees/*/*_tech.cs2.parsed" > out\extract_battle_assets.log
echo Done. The list of files is in out\extract_battle_assets.log
pause
