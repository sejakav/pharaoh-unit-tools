@echo off
cd /d "%~dp0"
py editor.py
if errorlevel 1 pause
