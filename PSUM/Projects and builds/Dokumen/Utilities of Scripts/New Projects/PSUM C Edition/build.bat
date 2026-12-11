@echo off
setlocal
set "VCVARS=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not exist "%VCVARS%" (
  echo Visual Studio 2022 C++ Build Tools were not found.
  exit /b 1
)
call "%VCVARS%" >nul
if not exist build mkdir build
rc /nologo /fo build\psum.res psum\psum.rc || exit /b 1
cl /nologo /utf-8 /std:c11 /W4 /O2 /GS /sdl /guard:cf /DUNICODE /D_UNICODE /DWIN32_LEAN_AND_MEAN /Ipsum ^
  psum\main.c psum\ui\app.c psum\automation\collect.c ^
  psum\collector\wmi.c psum\collector\lenovo_wmi.c psum\collector\Windows_wmi.c ^
  psum\models\battery.c psum\models\chemistry.c psum\models\odometer.c psum\models\quality.c psum\models\system.c ^
  psum\analysis\health.c psum\logging\history.c build\psum.res ^
  /Fe:build\psum.exe /link /SUBSYSTEM:WINDOWS wbemuuid.lib ole32.lib oleaut32.lib comctl32.lib shell32.lib user32.lib gdi32.lib || exit /b 1
echo Built build\psum.exe
