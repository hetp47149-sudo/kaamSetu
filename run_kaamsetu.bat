@echo off
title KaamSetu - Django Development Server
cd /d "%~dp0backend"

if exist "..\.venv\Scripts\python.exe" (
    "..\.venv\Scripts\python.exe" manage.py runserver
) else (
    python manage.py runserver
)

pause
