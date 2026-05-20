@echo off
setlocal

cd /d "%~dp0"

set MPLCONFIGDIR=%CD%\.matplotlib-cache
if not exist ".matplotlib-cache" mkdir ".matplotlib-cache"

if not exist ".venv\Scripts\python.exe" (
    echo Создаю виртуальное окружение .venv...
    py -3 -m venv .venv
)

".venv\Scripts\python.exe" -c "import django, pandas, matplotlib" >nul 2>nul
if errorlevel 1 (
    echo Окружение не подходит для этого компьютера. Пересобираю...
    py -3 -m venv --clear .venv
    echo Ставлю библиотеки...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    if exist requirements.lock.txt (
        ".venv\Scripts\python.exe" -m pip install -r requirements.lock.txt
    ) else (
        ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    )
)

echo Запускаю сайт: http://127.0.0.1:8000/
".venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000
