@echo off
title MatDuel Desktop
cd /d "%~dp0"
python desktop.py
if errorlevel 1 (
    echo.
    echo MatDuel Desktop exited with an error. Press any key to close.
    pause >nul
)
