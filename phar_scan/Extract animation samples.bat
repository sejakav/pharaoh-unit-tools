@echo off
cd /d "%~dp0"
rem Written 8 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this toolkit's author.
rem Copies samples of the game's foot-soldier animations (spear, axe, bow and the rest) and their timing files into
rem out\anim_samples.zip, so the AI can measure new weapon grips and attacks (roadmap D1, D2, D3, D6). Reads only.
py extract_anim_samples.py
pause
