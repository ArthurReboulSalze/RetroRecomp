# game.cmake: read once, at the first project() of a game's own CMake project (CMAKE_PROJECT_TOP_LEVEL_INCLUDES), when it is configured with the NDK. The project is
# the converter's, unchanged: its program becomes a library the app loads, with one name visible outside (main), and SDL2 the shared one the app carries.
#   RR_GAME_TARGET  the target that is the game's program (game)      RR_ANDROID_HERE  this folder      RR_ANDROID_SDL  build_sdl.sh's install
include_guard(GLOBAL)
if(NOT RR_GAME_TARGET)
  set(RR_GAME_TARGET game)
endif()
# The ARM64 flags of retrorecomp/toolchain.py, after every flag of the project: floating point and `char` as on the other computers.
add_compile_options(-ffp-contract=off -fsigned-char -fvisibility=hidden -include ${RR_ANDROID_HERE}/rr_android.h)
if(NOT TARGET SDL2::SDL2-static)
  add_library(SDL2::SDL2-static SHARED IMPORTED GLOBAL)
  set_target_properties(SDL2::SDL2-static PROPERTIES IMPORTED_LOCATION ${RR_ANDROID_SDL}/lib/libSDL2.so
    INTERFACE_INCLUDE_DIRECTORIES "${RR_ANDROID_SDL}/include;${RR_ANDROID_SDL}/include/SDL2")
  add_library(SDL2::SDL2 ALIAS SDL2::SDL2-static)
endif()
set(SDL2_DIR ${RR_ANDROID_HERE}/sdl2-package CACHE PATH "" FORCE)
macro(add_executable name)
  if("${name}" STREQUAL "${RR_GAME_TARGET}")
    set(rr_sources ${ARGN})
    list(REMOVE_ITEM rr_sources WIN32)
    add_library(${name} SHARED ${rr_sources} ${RR_ANDROID_HERE}/rr_android.c)
    target_link_options(${name} PRIVATE -Wl,--wrap=readlink,--wrap=__readlink_chk,--wrap=fopen,--wrap=SDL_GetBasePath,--wrap=SDL_SetWindowSize,--wrap=SDL_SetWindowMinimumSize,--wrap=SDL_SetWindowPosition,--wrap=SDL_Quit -Wl,--version-script=${RR_ANDROID_HERE}/game.map -Wl,--gc-sections -Wl,-s -llog)
    set_target_properties(${name} PROPERTIES PREFIX "" SUFFIX ".so" LINK_DEPENDS ${RR_ANDROID_HERE}/game.map)
  else()
    _add_executable(${name} ${ARGN})
  endif()
endmacro()
