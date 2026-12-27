# find_package(SDL2) of a game's project: the targets are game.cmake's (the shared SDL2 of the app).
set(SDL2_FOUND TRUE)
set(SDL2_INCLUDE_DIRS ${RR_ANDROID_SDL}/include/SDL2)
set(SDL2_LIBRARIES SDL2::SDL2)
