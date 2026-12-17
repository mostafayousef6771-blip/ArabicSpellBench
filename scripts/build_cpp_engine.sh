#!/usr/bin/env bash
set -euo pipefail

# Build ArabicSpellBench C++17 engine (BK-Tree, SymSpell, and Trie + Levenshtein Automaton).
# Optional first argument: optimization level (O2 [default] or O3).
OPT_LEVEL="${1:-O2}"
case "$OPT_LEVEL" in
  O2|o2|-O2)
    CMAKE_OPT="O2"
    GCC_OPT="-O2"
    ;;
  O3|o3|-O3)
    CMAKE_OPT="O3"
    GCC_OPT="-O3"
    ;;
  *)
    echo "Invalid optimization level '$OPT_LEVEL'. Expected O2 or O3." >&2
    exit 1
    ;;
esac

if command -v cmake >/dev/null 2>&1; then
  cmake -S cpp_engine -B cpp_engine/build -DCMAKE_BUILD_TYPE=Release -DASB_OPT_LEVEL="$CMAKE_OPT"
  cmake --build cpp_engine/build --parallel

  if command -v ctest >/dev/null 2>&1; then
    ctest --test-dir cpp_engine/build --output-on-failure
  fi
else
  echo "cmake not found; building standalone CLI with g++ -std=c++17 ($GCC_OPT) into cpp_engine/build/arabic_spell_bench_cli"
  mkdir -p cpp_engine/build
  g++ -std=c++17 "$GCC_OPT" -DASB_OPT_FLAGS="\"$GCC_OPT\"" -Wall -Wextra -Wpedantic \
    -Icpp_engine/include -Ialgorithms \
    cpp_engine/src/utf8_arabic.cpp \
    cpp_engine/src/text_normalizer.cpp \
    cpp_engine/src/edit_distance.cpp \
    cpp_engine/src/candidate_ranking.cpp \
    cpp_engine/src/dictionary_loader.cpp \
    cpp_engine/src/json_utils.cpp \
    cpp_engine/src/benchmark_runner.cpp \
    cpp_engine/src/cli.cpp \
    cpp_engine/src/main.cpp \
    algorithms/bk_tree/bk_tree_index.cpp \
    algorithms/symspell/symspell_index.cpp \
    algorithms/trie_levenshtein/trie_levenshtein_index.cpp \
    -o cpp_engine/build/arabic_spell_bench_cli
fi
