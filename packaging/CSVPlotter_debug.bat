@echo off
rem Debug launcher: shows the console so errors are visible.
cd /d "%~dp0"
"%~dp0python\python.exe" -m csv_plotter %*
pause
