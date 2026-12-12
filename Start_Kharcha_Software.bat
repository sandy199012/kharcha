@echo off
title Kharcha and Len-Den Local Software
cd /d "%~dp0"
color 0A

echo ============================================================
echo   KHARCHA ^& LEN-DEN LOCAL SOFTWARE (1-CLICK LAUNCHER)
echo ============================================================
echo.

if not exist "app.py" goto NO_APP_FILE

set "PY_CMD="

py -c "import sys, sqlite3; assert 'WindowsApps' not in sys.executable" >nul 2>nul
if %errorlevel%==0 set "PY_CMD=py"
if defined PY_CMD goto FOUND_PYTHON

python -c "import sys, sqlite3; assert 'WindowsApps' not in sys.executable" >nul 2>nul
if %errorlevel%==0 set "PY_CMD=python"
if defined PY_CMD goto FOUND_PYTHON

python3 -c "import sys, sqlite3; assert 'WindowsApps' not in sys.executable" >nul 2>nul
if %errorlevel%==0 set "PY_CMD=python3"
if defined PY_CMD goto FOUND_PYTHON

if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PY_CMD="%LOCALAPPDATA%\Programs\Python\Python313\python.exe""
if defined PY_CMD goto FOUND_PYTHON

if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY_CMD="%LOCALAPPDATA%\Programs\Python\Python312\python.exe""
if defined PY_CMD goto FOUND_PYTHON

if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY_CMD="%LOCALAPPDATA%\Programs\Python\Python311\python.exe""
if defined PY_CMD goto FOUND_PYTHON

if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set "PY_CMD="%LOCALAPPDATA%\Programs\Python\Python310\python.exe""
if defined PY_CMD goto FOUND_PYTHON

if exist "C:\Python312\python.exe" set "PY_CMD="C:\Python312\python.exe""
if defined PY_CMD goto FOUND_PYTHON

if exist "C:\Python311\python.exe" set "PY_CMD="C:\Python311\python.exe""
if defined PY_CMD goto FOUND_PYTHON

if exist "C:\Program Files\Python312\python.exe" set "PY_CMD="C:\Program Files\Python312\python.exe""
if defined PY_CMD goto FOUND_PYTHON

if exist "C:\Program Files\Python311\python.exe" set "PY_CMD="C:\Program Files\Python311\python.exe""
if defined PY_CMD goto FOUND_PYTHON

if exist "D:\Python311\python.exe" set "PY_CMD="D:\Python311\python.exe""
if defined PY_CMD goto FOUND_PYTHON

goto NO_PYTHON

:FOUND_PYTHON
echo [OK] Python Found: %PY_CMD%
echo [1/3] Checking Excel export library (openpyxl)...
%PY_CMD% -c "import openpyxl" >nul 2>nul
if not %errorlevel%==0 (
    echo Installing openpyxl for Excel export...
    %PY_CMD% -m pip install -r requirements.txt --quiet
)

echo [2/3] Initializing Local Database ^& Safe Backup...
echo [3/3] Opening Local Browser Software...
echo.
%PY_CMD% app.py
echo.
echo ============================================================
echo   Software band ho gaya hai.
echo ============================================================
pause
exit /b 0

:NO_APP_FILE
color 0C
echo [ERROR] app.py file nahi mili!
echo.
echo Aapne ZIP file ko Extract kiye bina andar se hi .bat file chalayi hai.
echo Pehle ZIP par Right-Click karke "Extract All..." karein, phir folder kholkar chalayein.
echo.
pause
exit /b 1

:NO_PYTHON
color 0C
echo [ERROR] Is laptop par Python install nahi mila!
echo.
echo Please https://www.python.org/downloads/ se Python install karein
echo (Install karte waqt "Add python.exe to PATH" par TICK zaroor lagayein).
echo.
pause
exit /b 1
