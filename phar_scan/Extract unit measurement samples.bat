@echo off
cd /d "%~dp0"
rem Written 7 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this toolkit's author.
rem Copies one CA soldier's parts (Royal Khopesh Guards: body, hair, legs, bracelet, sword, shield), the far-away stand-in
rem pictures, the unit card pictures and a few sword-and-shield animations to out\extracted, so the AI can measure what the
rem game needs (triangles, texture sizes, proportions, weapon grip, speeds). Reads only; changes nothing.
py extract_files.py ^
 "variantmeshes/_variantmodels/man/skin/phar_egy_gen_generic_body_01/*" ^
 "variantmeshes/_variantmodels/humanoid01s/hair/phar_elit_pha_gen_generic_hair_01/*" ^
 "variantmeshes/_variantmodels/humanoid01s/leg/phar_elit_pha_generic_leg_01/*" ^
 "variantmeshes/_variantmodels/humanoid01s/armour/phar_gen_egy_bracelet/*" ^
 "variantmeshes/_variantmodels/humanoid01s/weapons/phar_elit_pha_royal_khopesh_guards_sword/*" ^
 "variantmeshes/_variantmodels/humanoid01s/shield/phar_elit_pha_generic_shield_01/*" ^
 "variantmeshes/_variantmodels/humanoid01s/armour/phar_elit_pha_royal_khopesh_guards_armour_01/tex/*" ^
 "*troy_imposter_tunic_small_shield*" ^
 "*phar_man_billboard_white*" ^
 "ui/units/icons*/phar_main_pharaoh_elite_royal_khopesh_guards*" ^
 "*/hu1_sws_stand_01.*" ^
 "*/hu1_sws_walk_01.*" ^
 "*/hu1_sws_run_01.*" ^
 "*/hu1_sws_charge_01.*" ^
 "*/hu1_sws_attack_01.*"
pause
