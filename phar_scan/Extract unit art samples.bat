@echo off
cd /d "%~dp0"
rem Written 7 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this toolkit's author.
rem Copies the game's animation tables (about 30 MB) and the Royal Khopesh Guards' model files to out\extracted,
rem so the AI can read their real layout before building custom unit art (roadmap B7). Reads only; changes nothing.
py extract_files.py "animations/animation_tables/animation_tables.animpack" "animations/animation_tables/animation_tables.bin" "variantmeshes/variantmeshdefinitions/phar_main_pharaoh_elite_royal_khopesh_guards.variantmeshdefinition" "variantmeshes/_variantmodels/humanoid01s/armour/phar_elit_pha_royal_khopesh_guards_armour_0*.wsmodel" "variantmeshes/_variantmodels/humanoid01s/armour/phar_elit_pha_royal_khopesh_guards_armour_0*.material"
pause
