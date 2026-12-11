# PSUM C Edition build for Microsoft NMAKE.
# Run from an x64 Visual Studio Developer Command Prompt.

CC = cl
RC = rc
OUTDIR = build
TARGET = $(OUTDIR)\psum.exe
DEBUG_TARGET = $(OUTDIR)\psum_debug.exe
RESOURCE = $(OUTDIR)\psum.res

DEFINES = /DUNICODE /D_UNICODE /DWIN32_LEAN_AND_MEAN
INCLUDES = /Ipsum
COMMON_CFLAGS = /nologo /utf-8 /std:c11 /W4 /GS /sdl /guard:cf $(DEFINES) $(INCLUDES)
RELEASE_CFLAGS = $(COMMON_CFLAGS) /O2
DEBUG_CFLAGS = $(COMMON_CFLAGS) /Zi /Od /RTC1
LIBS = wbemuuid.lib ole32.lib oleaut32.lib comctl32.lib shell32.lib user32.lib gdi32.lib
LDFLAGS = /link /SUBSYSTEM:WINDOWS /guard:cf /DYNAMICBASE /NXCOMPAT /CETCOMPAT $(LIBS)

SOURCES = psum\main.c psum\ui\app.c psum\automation\collect.c \
          psum\collector\wmi.c psum\collector\lenovo_wmi.c psum\collector\Windows_wmi.c \
          psum\models\battery.c psum\models\chemistry.c psum\models\odometer.c \
          psum\models\quality.c psum\models\system.c psum\analysis\health.c \
          psum\logging\history.c

all: release

release: $(TARGET)

debug: $(DEBUG_TARGET)

$(OUTDIR):
	@if not exist "$(OUTDIR)" mkdir "$(OUTDIR)"

$(RESOURCE): psum\psum.rc psum\resource.h psum\psum.manifest $(OUTDIR)
	$(RC) /nologo /fo $(RESOURCE) psum\psum.rc

$(TARGET): $(SOURCES) $(RESOURCE)
	$(CC) $(RELEASE_CFLAGS) $(SOURCES) $(RESOURCE) /Fe:$(TARGET) $(LDFLAGS)

$(DEBUG_TARGET): $(SOURCES) $(RESOURCE)
	$(CC) $(DEBUG_CFLAGS) $(SOURCES) $(RESOURCE) /Fe:$(DEBUG_TARGET) /Fd:$(OUTDIR)\psum_debug.pdb $(LDFLAGS) /DEBUG

test:
	cmd /c tests\run.bat

clean:
	@if exist "$(OUTDIR)\psum.exe" del /q "$(OUTDIR)\psum.exe"
	@if exist "$(OUTDIR)\psum_debug.exe" del /q "$(OUTDIR)\psum_debug.exe"
	@if exist "$(OUTDIR)\psum_debug.pdb" del /q "$(OUTDIR)\psum_debug.pdb"
	@if exist "$(OUTDIR)\psum.res" del /q "$(OUTDIR)\psum.res"
	@if exist "*.obj" del /q "*.obj"

.PHONY: all release debug test clean
