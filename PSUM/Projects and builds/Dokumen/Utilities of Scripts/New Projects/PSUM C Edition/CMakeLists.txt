cmake_minimum_required(VERSION 3.20)
project(PSUM_C_Edition C)
set(CMAKE_C_STANDARD 11)
add_executable(psum WIN32
  psum/main.c psum/psum.rc psum/ui/app.c psum/automation/collect.c
  psum/collector/wmi.c psum/collector/lenovo_wmi.c psum/collector/Windows_wmi.c
  psum/models/battery.c psum/models/chemistry.c psum/models/odometer.c psum/models/quality.c psum/models/system.c
  psum/analysis/health.c psum/logging/history.c)
target_compile_definitions(psum PRIVATE UNICODE _UNICODE WIN32_LEAN_AND_MEAN)
target_link_libraries(psum PRIVATE wbemuuid ole32 oleaut32 comctl32 shell32 user32 gdi32)
if(MSVC)
  target_compile_options(psum PRIVATE /W4 /utf-8 /GS /sdl /guard:cf)
  target_link_options(psum PRIVATE /guard:cf /DYNAMICBASE /NXCOMPAT /CETCOMPAT)
endif()
