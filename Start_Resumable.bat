@echo off
setlocal ENABLEDELAYEDEXPANSION
cd /d "%~dp0"

rem Single-entry launcher: always start GUI (resumable). Any args (e.g., drag&drop) will be passed to GUI.
python vr_fps_gui_resumable.py %*

endlocal

endlocal