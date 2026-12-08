@echo off
rem Copies samples of the game's horses, oxen, camels, chariots, riders and campaign figures into out\mount_samples.zip
rem (read-only on the game; written by a separate AI for the unit tools' chariot and mount work).
cd /d "%~dp0"
py -3 extract_mount_samples.py
pause
