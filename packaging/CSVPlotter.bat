@echo off
rem CSV Plotter launcher.
rem Runs the app with the bundled, PSF-signed pythonw.exe (no console window).
rem No installation or admin rights needed.
cd /d "%~dp0"
start "" "%~dp0python\pythonw.exe" -m csv_plotter %*
