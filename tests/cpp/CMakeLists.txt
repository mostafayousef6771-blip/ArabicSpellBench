add_executable(test_asb_core
    test_utf8_arabic.cpp
    test_normalization.cpp
    test_edit_distance.cpp
    test_bk_tree.cpp
    test_symspell.cpp
    test_trie_levenshtein.cpp
    test_ranking_and_interface.cpp
    test_cli.cpp
)

target_link_libraries(test_asb_core
    PRIVATE
        arabic_spell_core
        GTest::gtest_main
)

include(GoogleTest)
gtest_discover_tests(test_asb_core)
