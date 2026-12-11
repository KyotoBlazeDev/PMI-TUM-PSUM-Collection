@echo off
setlocal
cd /d "%~dp0.."
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
if not exist build mkdir build
cl /nologo /utf-8 /std:c11 /W4 /DUNICODE /D_UNICODE /DWIN32_LEAN_AND_MEAN tests\lenovo_regression.c /Fe:build\lenovo_regression.exe /Fo:build\lenovo_regression.obj /link wbemuuid.lib ole32.lib oleaut32.lib user32.lib || exit /b 1
build\lenovo_regression.exe || exit /b 1
cl /nologo /utf-8 /std:c11 /W4 /DUNICODE /D_UNICODE /DWIN32_LEAN_AND_MEAN tests\battery_collection.c /Fe:build\battery_collection.exe /Fo:build\battery_collection.obj /link user32.lib || exit /b 1
build\battery_collection.exe || exit /b 1
cl /nologo /utf-8 /std:c11 /W4 /DUNICODE /D_UNICODE /DWIN32_LEAN_AND_MEAN tests\window_responsiveness.c /Fe:build\window_responsiveness.exe /Fo:build\window_responsiveness.obj /link ole32.lib comctl32.lib shell32.lib user32.lib gdi32.lib || exit /b 1
build\window_responsiveness.exe
exit /b %errorlevel%
