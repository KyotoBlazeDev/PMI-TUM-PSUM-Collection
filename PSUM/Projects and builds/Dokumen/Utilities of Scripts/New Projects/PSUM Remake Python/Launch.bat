@echo off
setlocal
cd /d "%~dp0"
if defined PSUM_PYTHON (
  "%PSUM_PYTHON%" main.py %*
  goto done
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import tkinter" >nul 2>&1
  if not errorlevel 1 (
    ".venv\Scripts\python.exe" main.py %*
    goto done
  )
)
py -3 main.py %*
if not errorlevel 1 goto done
python main.py %*
:done
if errorlevel 1 (
  echo.
  echo PSUM could not start. Install Python 3.12+ with Tcl/Tk and run Setup.bat.
  pause
)
endlocal
