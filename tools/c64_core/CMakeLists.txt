cmake_minimum_required(VERSION 3.20)
project(RetroRecompC64Gate LANGUAGES C CXX)

# The gate tool of the Commodore 64 core (stages 1a and 1b), on the same staged core and library as the games. Nothing here is part of an export.
#   RR_C64_CORE   the folder written by retrorecomp/c64_core.py (required)
add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/../../native/c64_machine/core" core)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
find_package(Threads REQUIRED)
add_executable(c64_gate gate.cpp)
target_link_libraries(c64_gate PRIVATE rr_c64_core Threads::Threads)
