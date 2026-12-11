@echo off
setlocal
cd /d "%~dp0"
if defined PSUM_PYTHON (
  "%PSUM_PYTHON%" -m venv .venv
) else (
  py -3 -m venv .venv
)
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Setup complete. Run Launch.bat.
goto done
:failed
echo Setup failed. Install Python 3.12+ with Tcl/Tk and pip, or set PSUM_PYTHON to its full path.
:done
pause
endlocal
