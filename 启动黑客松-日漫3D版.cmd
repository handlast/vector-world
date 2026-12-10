@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"

if exist ".venv\Scripts\python.exe" goto local_venv
if defined VIRTUAL_ENV if exist "%VIRTUAL_ENV%\Scripts\python.exe" goto active_venv
where python.exe >nul 2>&1
if not errorlevel 1 goto path_python
where py.exe >nul 2>&1
if not errorlevel 1 goto python_launcher
echo Python not found. Install 64-bit Python 3.12 and add it to PATH.
set "STATUS=1"
goto failed

:local_venv
".venv\Scripts\python.exe" "engine\web_bridge.py" --open-browser
goto finished
:active_venv
"%VIRTUAL_ENV%\Scripts\python.exe" "engine\web_bridge.py" --open-browser
goto finished
:path_python
python.exe "engine\web_bridge.py" --open-browser
goto finished
:python_launcher
py.exe -3 "engine\web_bridge.py" --open-browser

:finished
set "STATUS=%ERRORLEVEL%"
if "%STATUS%"=="0" goto done
:failed
echo.
echo If dependencies are missing, install requirements.txt in the selected Python environment.
echo If port 8799 is busy, close the previous arena terminal and run this file again.
pause
:done
popd
endlocal & exit /b %STATUS%

