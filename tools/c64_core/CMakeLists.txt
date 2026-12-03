cmake_minimum_required(VERSION 3.20)
project(RetroRecompC64Core LANGUAGES C CXX)

# Stage 1a of the Commodore 64: the staged core (stage.py), headless, and the gate tool. Nothing here is part of an export yet.
#   RR_C64_CORE   the folder written by stage.py (required)
set(RR_C64_CORE "" CACHE PATH "Staged VirtualC64 core")
if(NOT EXISTS "${RR_C64_CORE}/vcconfig.h")
    message(FATAL_ERROR "RR_C64_CORE must name the folder written by stage.py")
endif()
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# The staged tree is an explicit list already: what is in it is what is compiled.
file(GLOB_RECURSE RR_SOURCES CONFIGURE_DEPENDS "${RR_C64_CORE}/*.cpp" "${RR_C64_CORE}/*.cc" "${RR_C64_CORE}/*.c")
set(RR_FOLDERS "${RR_C64_CORE}" "${RR_C64_CORE}/rr_stubs" "${RR_C64_CORE}/utlib/include" "${RR_C64_CORE}/utlib/thirdparty" "${RR_C64_CORE}/rvlib"
    "${RR_C64_CORE}/rvlib/Images/Encoders" "${RR_C64_CORE}/rvlib/FileSystems/CBM" "${RR_C64_CORE}/rvlib/Images")
file(GLOB_RECURSE RR_HEADERS CONFIGURE_DEPENDS
     "${RR_C64_CORE}/Components/*.h" "${RR_C64_CORE}/Infrastructure/*.h" "${RR_C64_CORE}/Media/*.h" "${RR_C64_CORE}/Misc/*.h"
     "${RR_C64_CORE}/Peripherals/*.h" "${RR_C64_CORE}/Ports/*.h")
foreach(RR_HEADER IN LISTS RR_HEADERS)
    get_filename_component(RR_FOLDER "${RR_HEADER}" DIRECTORY)
    if(NOT RR_FOLDER MATCHES "/resid$")
        list(APPEND RR_FOLDERS "${RR_FOLDER}")
    endif()
endforeach()
list(REMOVE_DUPLICATES RR_FOLDERS)

find_package(Threads REQUIRED)
add_library(rr_c64_core STATIC ${RR_SOURCES})
target_include_directories(rr_c64_core PUBLIC ${RR_FOLDERS})
target_compile_definitions(rr_c64_core PUBLIC _USE_MATH_DEFINES)
target_compile_options(rr_c64_core PRIVATE -w)
target_link_libraries(rr_c64_core PUBLIC Threads::Threads)

add_executable(c64_gate gate.cpp)
target_link_libraries(c64_gate PRIVATE rr_c64_core)
