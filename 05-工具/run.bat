@echo off
setlocal
cd /d "%~dp0"
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY (
  echo [!] Python not found. Install Python 3.8+ and try again.
  pause
  exit /b 1
)

set "SRC=%~1"
if "%SRC%"=="" if exist "locres" set "SRC=locres"
if "%SRC%"=="" if exist "zz_locres" set "SRC=zz_locres"
if "%SRC%"=="" (
  echo Usage:
  echo   1^) drag a folder containing *.locres onto this .bat, or
  echo   2^) put a folder named "locres" next to this .bat
  echo.
  pause
  exit /b 1
)

echo Input : %SRC%
echo Output: locres_text
echo.
"%PY%" locres2text.py -i "%SRC%" -o locres_text
echo.
pause
