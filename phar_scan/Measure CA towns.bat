@echo off
rem Measures CA's small towns (from out\extracted: run "Extract CA towns.bat" first) for the CA-likeness score:
rem each culture's usual houses, props and plants per hectare, house spacing, streets, size and how much of the town is built on,
rem the ground's ridges, ditches and banks (and whether rock faces them), bare ground, and the town's outskirts.
rem Writes battlemap_likeness.json. To score a map: py battlemap_likeness.py battle_maps\<name>\<name>.map
cd /d "%~dp0"
py battlemap_likeness.py > out\measure_ca_towns.log
type out\measure_ca_towns.log | findstr /b /c:"hatti" /c:"kemet" /c:"aegean" /c:"trojan" /c:"mesopotamian" /c:"canaan" /c:"Written"
pause
