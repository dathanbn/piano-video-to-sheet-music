@echo off
rem Drag a MIDI file onto this icon, or double-click and drag it into the window.
chcp 65001 >nul
set PYTHONUTF8=1
title MIDI to Sheet Music
python "%~dp0scripts\midi_to_sheet.py" %*
echo.
pause
