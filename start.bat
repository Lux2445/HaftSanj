@echo off
chcp 65001 >nul
title Hushyor bot
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
  echo Python not found. Install it from https://www.python.org and start this file again.
  pause
  exit /b 1
)
:run
%PY% bot.py
if errorlevel 3 (
  ping -n 11 127.0.0.1 >nul
  goto run
)
pause
