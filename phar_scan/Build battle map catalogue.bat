@echo off
rem Builds battlemap_catalogue.json again from the game packs and the Assembly Kit.
cd /d "%~dp0"
py battlemap_catalogue.py
pause
