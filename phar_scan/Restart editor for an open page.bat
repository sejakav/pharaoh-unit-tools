@echo off
rem Starts the editor again on the port of a page that is still open in your browser, so that page works again.
rem It stops an editor still running on that port first. Nothing to type. (Changed by a separate AI, roadmap A5.)
cd /d "%~dp0"
py editor.py --restart
pause
