cmake_minimum_required(VERSION 3.20)
project(RetroRecompC64Core LANGUAGES C CXX)

# The machine of the Commodore 64's games as one static library: VirtualC64's core as retrorecomp/c64_core.py stages it (its own explicit
# file list, our edits), without a window, a sound device, a network or the emulator's own thread. Built once per core and toolchain, then
# linked into every game's player (../CMakeLists.txt) and into the gate tool (tools/c64_core).
#   RR_C64_CORE   the staged folder (required)
set(RR_C64_CORE "" CACHE PATH "Staged VirtualC64 core")
include("${CMAKE_CURRENT_SOURCE_DIR}/folders.cmake")
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

# The staged tree is an explicit list already: what is in it is what is compiled.
file(GLOB_RECURSE RR_SOURCES CONFIGURE_DEPENDS "${RR_C64_CORE}/*.cpp" "${RR_C64_CORE}/*.cc" "${RR_C64_CORE}/*.c")
add_library(rr_c64_core STATIC ${RR_SOURCES})
target_include_directories(rr_c64_core PUBLIC ${RR_C64_FOLDERS})
target_compile_definitions(rr_c64_core PUBLIC _USE_MATH_DEFINES)
target_compile_options(rr_c64_core PRIVATE -w)
