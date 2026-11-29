# SUPREM geometry/mesh core (M0, suprem4/doc/plan_m0_geometry_core.md)
cmake_minimum_required(VERSION 3.16)
project(suprem_core C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()

# Mmg v5.8.0 (LGPL-3), 2D library only, static, no optional dependencies.
set(BUILD MMG2D CACHE STRING "" FORCE)
set(LIBMMG2D_STATIC ON CACHE BOOL "" FORCE)
set(LIBMMG2D_SHARED OFF CACHE BOOL "" FORCE)
set(USE_SCOTCH OFF CACHE BOOL "" FORCE)
set(USE_ELAS OFF CACHE BOOL "" FORCE)
set(USE_VTK OFF CACHE BOOL "" FORCE)
set(BUILD_TESTING OFF CACHE BOOL "" FORCE)
add_subdirectory(third_party/mmg EXCLUDE_FROM_ALL)

# SUPREM links the core as one pre-linked object exporting only its C API
# (tools/build_native64.py).  Template static data (CDT predicates) would be
# STB_GNU_UNIQUE, which cannot be made local and clashes with SUPREM's own copy.
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
  add_compile_options($<$<COMPILE_LANGUAGE:CXX>:-fno-gnu-unique>)
endif()

# -DSUPREM_CORE_SANITIZE=ON: AddressSanitizer + UBSan build of the core and its
# tools (core_replay over the dump corpus: tools/core_corpus.py --sanitize)
option(SUPREM_CORE_SANITIZE "Build with AddressSanitizer and UBSan" OFF)
if(SUPREM_CORE_SANITIZE)
  add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer)
  add_link_options(-fsanitize=address,undefined)
endif()

set(CLIPPER2_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../src/third_party/clipper2)
add_library(suprem_core STATIC
  src/str_file.cpp
  src/mesh.cpp
  src/brep.cpp
  src/locate.cpp
  src/remesh.cpp
  src/transfer.cpp
  src/evolve.cpp
  src/etch.cpp
  src/local_repair.cpp
  src/capi.cpp
  src/suprem_check.cpp
  ${CLIPPER2_DIR}/src/clipper.engine.cpp
  ${CLIPPER2_DIR}/src/clipper.offset.cpp
  ${CLIPPER2_DIR}/src/clipper.rectclip.cpp)
target_include_directories(suprem_core PUBLIC include
  ${CMAKE_CURRENT_SOURCE_DIR}/third_party/cdt/include
  ${CMAKE_CURRENT_SOURCE_DIR}/../src/third_party/clipper2/include)
target_include_directories(suprem_core PRIVATE ${CMAKE_CURRENT_BINARY_DIR}/third_party/mmg/include)
target_link_libraries(suprem_core PUBLIC libmmg2d_a)
target_compile_options(suprem_core PRIVATE -Wall -Wextra)

add_executable(core_str tools/core_str.cpp)
target_link_libraries(core_str suprem_core)

add_executable(core_remesh tools/core_remesh.cpp)
target_link_libraries(core_remesh suprem_core)

add_executable(core_evolve_test tools/core_evolve_test.cpp)
target_link_libraries(core_evolve_test suprem_core)

add_executable(core_check_suprem tools/core_check_suprem.cpp)
target_link_libraries(core_check_suprem suprem_core)

add_executable(core_deposit tools/core_deposit.cpp)
target_link_libraries(core_deposit suprem_core)
add_executable(core_etch tools/core_etch.cpp)
target_link_libraries(core_etch suprem_core)
add_executable(core_isoetch tools/core_isoetch.cpp)
target_link_libraries(core_isoetch suprem_core)
add_executable(core_replay tools/core_replay.cpp)
target_link_libraries(core_replay suprem_core)
add_executable(core_update tools/core_update.cpp)
target_link_libraries(core_update suprem_core)
add_executable(core_quality tools/core_quality.cpp)
target_link_libraries(core_quality suprem_core)
