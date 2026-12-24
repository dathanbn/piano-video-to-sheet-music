@echo off
rem Paste a link when asked, or drag a video file onto this icon.
chcp 65001 >nul
set PYTHONUTF8=1
title Video to MIDI
python "%~dp0scripts\video_to_midi.py" %* --folder "%USERPROFILE%\Music\Sheet Music"
echo.
pause
