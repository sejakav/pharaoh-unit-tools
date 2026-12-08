@echo off
cd /d "%~dp0"
py map_test.py prepare
echo.
echo If that worked: open BOB, tick campaigns ^> phar_combi ^> "Campaign / Process start pos (phar_combi)" and press Start.
echo When BOB is finished (it launches the game; that is normal), run "Map test 2 - build pack.bat".
pause
