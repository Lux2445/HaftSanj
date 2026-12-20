@echo off
chcp 65001 >nul
title AI check
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY set PY=python
%PY% test_ai.py
pause
