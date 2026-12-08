@echo off
rem Cuts every CA small town copied out by "Extract CA towns.bat" into clusters (houses packed together with their fences,
rem walls, props and plants) and writes the library (battlemap_patterns.json) and a page drawing every cluster.
cd /d "%~dp0"
py battlemap_patterns.py > out\make_pattern_library.log
type out\make_pattern_library.log
start "" battlemap_patterns_review.html
pause
