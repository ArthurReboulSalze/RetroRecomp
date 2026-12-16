# The include folders of a staged core (RR_C64_CORE), and what compiling against it needs: for the core itself and for what is linked with it.
if(NOT EXISTS "${RR_C64_CORE}/vcconfig.h")
    message(FATAL_ERROR "RR_C64_CORE must name the folder retrorecomp/c64_core.py staged")
endif()
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(RR_C64_FOLDERS "${RR_C64_CORE}" "${RR_C64_CORE}/rr_stubs" "${RR_C64_CORE}/utlib/include" "${RR_C64_CORE}/utlib/thirdparty" "${RR_C64_CORE}/rvlib"
    "${RR_C64_CORE}/rvlib/Images/Encoders" "${RR_C64_CORE}/rvlib/FileSystems/CBM" "${RR_C64_CORE}/rvlib/Images")
file(GLOB_RECURSE RR_C64_HEADERS CONFIGURE_DEPENDS
     "${RR_C64_CORE}/Components/*.h" "${RR_C64_CORE}/Infrastructure/*.h" "${RR_C64_CORE}/Media/*.h" "${RR_C64_CORE}/Misc/*.h"
     "${RR_C64_CORE}/Peripherals/*.h" "${RR_C64_CORE}/Ports/*.h")
foreach(RR_C64_HEADER IN LISTS RR_C64_HEADERS)
    get_filename_component(RR_C64_FOLDER "${RR_C64_HEADER}" DIRECTORY)
    if(NOT RR_C64_FOLDER MATCHES "/resid$")
        list(APPEND RR_C64_FOLDERS "${RR_C64_FOLDER}")
    endif()
endforeach()
list(REMOVE_DUPLICATES RR_C64_FOLDERS)
