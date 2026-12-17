cmake_minimum_required(VERSION 3.16)
project(ArabicSpellBenchEngine VERSION 0.4.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(ASB_BUILD_TESTS "Build C++ unit tests using GoogleTest" ON)
set(ASB_OPT_LEVEL "O2" CACHE STRING "Optimization level for C++17 engine builds (O2 or O3)")
set_property(CACHE ASB_OPT_LEVEL PROPERTY STRINGS "O2" "O3")

if (NOT ASB_OPT_LEVEL STREQUAL "O2" AND NOT ASB_OPT_LEVEL STREQUAL "O3")
    message(FATAL_ERROR "ASB_OPT_LEVEL must be either 'O2' or 'O3' (got '${ASB_OPT_LEVEL}').")
endif()

add_library(arabic_spell_core STATIC
    src/utf8_arabic.cpp
    src/text_normalizer.cpp
    src/edit_distance.cpp
    src/candidate_ranking.cpp
    src/dictionary_loader.cpp
    src/json_utils.cpp
    src/benchmark_runner.cpp
    src/cli.cpp
    ../algorithms/bk_tree/bk_tree_index.cpp
    ../algorithms/symspell/symspell_index.cpp
    ../algorithms/trie_levenshtein/trie_levenshtein_index.cpp
)

target_include_directories(arabic_spell_core
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/../algorithms
)

if (MSVC)
    target_compile_options(arabic_spell_core PRIVATE /W4 /WX /O2)
    target_compile_definitions(arabic_spell_core PUBLIC ASB_OPT_FLAGS="/O2")
else()
    if (ASB_OPT_LEVEL STREQUAL "O3")
        set(ASB_GNU_OPT_FLAG "-O3")
    else()
        set(ASB_GNU_OPT_FLAG "-O2")
    endif()
    target_compile_options(arabic_spell_core PRIVATE ${ASB_GNU_OPT_FLAG} -Wall -Wextra -Wpedantic)
    target_compile_definitions(arabic_spell_core PUBLIC ASB_OPT_FLAGS="${ASB_GNU_OPT_FLAG}")
endif()

add_executable(arabic_spell_bench_cli
    src/main.cpp
)

target_link_libraries(arabic_spell_bench_cli
    PRIVATE
        arabic_spell_core
)

if (WIN32)
    target_link_libraries(arabic_spell_bench_cli
        PRIVATE
            shell32
    )
endif()

if (MSVC)
    target_compile_options(arabic_spell_bench_cli PRIVATE /W4 /O2)
else()
    target_compile_options(arabic_spell_bench_cli PRIVATE ${ASB_GNU_OPT_FLAG} -Wall -Wextra -Wpedantic)
endif()

if (ASB_BUILD_TESTS)
    include(CTest)
    enable_testing()

    find_package(GTest QUIET)
    if (NOT GTest_FOUND)
        include(FetchContent)
        FetchContent_Declare(
            googletest
            URL https://github.com/google/googletest/archive/refs/tags/v1.14.0.zip
            DOWNLOAD_EXTRACT_TIMESTAMP TRUE
        )
        set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
        FetchContent_MakeAvailable(googletest)
    endif()

    add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../tests/cpp ${CMAKE_CURRENT_BINARY_DIR}/tests_cpp)
endif()
