@echo off
setlocal
cd /d "%~dp0.."
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
if not exist build mkdir build
cl /nologo /utf-8 /std:c11 /W4 /DUNICODE /D_UNICODE /DWIN32_LEAN_AND_MEAN tests\lenovo_live.c psum\collector\wmi.c psum\collector\lenovo_wmi.c psum\collector\Windows_wmi.c psum\models\battery.c psum\models\chemistry.c psum\automation\collect.c /Fo:build\ /Fe:build\lenovo_live.exe /link wbemuuid.lib ole32.lib oleaut32.lib user32.lib || exit /b 1
build\lenovo_live.exe
exit /b %errorlevel%
