@echo off
rem Starts the editor on the port of a page that is still open in your browser, so that page works again.
cd /d "%~dp0"
echo Look at the address of the editor page in your browser, e.g. http://127.0.0.1:54321/
set /p PORT=Type the number after the colon (54321 in the example) and press Enter: 
py editor.py %PORT% --no-browser
pause
