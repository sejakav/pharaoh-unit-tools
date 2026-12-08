@echo off
rem Makes a batch of battle maps and opens its contact sheet. The first run plans 24 maps (about 1 GB);
rem for more, delete battle_maps\batch_01\batch.json and change the number below (leave --limit out for every dry battle place: about 8 GB).
rem It can be stopped and run again: maps already made are kept.
cd /d "%~dp0"
if not exist battle_maps\batch_01\batch.json py battlemap_batch.py plan battle_maps\batch_01 --limit 24
py battlemap_batch.py run battle_maps\batch_01
if exist battle_maps\batch_01\sheet.html start "" battle_maps\batch_01\sheet.html
pause
