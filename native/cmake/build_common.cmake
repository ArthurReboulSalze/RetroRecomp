# Read by every CMake project the converter builds on Linux (toolchain.cmake_arguments, CMAKE_PROJECT_INCLUDE).
# A program written in C only has no use for unwind tables: no C++ exception crosses it, and nothing in it unwinds the stack. They
# are data beside the code, whose bytes are the same without them (the Mega Drive's MACHINE_CMAKE does it for its steps since
# 1.15), and about 2 % of a packed game. A project that also builds C++ keeps them, but for the 16-bit consoles' one (its only C++ is
# the YM2612, which throws nothing) and one that says RR_C_WITHOUT_UNWIND before project() because no exception crosses its C files. SDL2 is shared by every machine and stays as it is. Windows x64 needs them (SEH, longjmp).
get_property(RR_LANGUAGES GLOBAL PROPERTY ENABLED_LANGUAGES)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang" AND NOT PROJECT_NAME MATCHES "^SDL"
   AND (NOT "CXX" IN_LIST RR_LANGUAGES OR PROJECT_NAME STREQUAL "RetroRecomp16" OR RR_C_WITHOUT_UNWIND))
  add_compile_options($<$<COMPILE_LANGUAGE:C>:-fno-asynchronous-unwind-tables> $<$<COMPILE_LANGUAGE:C>:-fno-unwind-tables>)
endif()
