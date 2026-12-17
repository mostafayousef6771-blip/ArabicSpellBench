# C++17 Shared Core Engine (`cpp_engine/`)

## 1. Core Architecture

Phase 04 established the shared C++17 foundation used across all three approximate string matching engines (`BK-Tree`, `SymSpell`, and `Trie + Levenshtein Automaton`). **BK-Tree** (Phase 05), **SymSpell** (Phase 06, Levenshtein only), and **Trie + Levenshtein Automaton** (Phase 07, Levenshtein only) are all implemented (`implemented = true`).

Key components inside `cpp_engine/`:

- **`asb/types.hpp`**: Canonical shared types (`NormalizationConfig`, `NormalizedText`, `DistanceMetric`, `UnicodeNormalizationForm`, `DictionaryEntry`, `Candidate`, `SearchOptions`, `SearchResult`, `IndexStatistics`, `AlgorithmMetadata`).
- **`asb/utf8_arabic.hpp/.cpp`**: RFC 3629 UTF-8 <-> UTF-32 (`std::u32string`) code-point codec, BOM detection/stripping, and Arabic Unicode block/letter/diacritic/whitespace predicates.
- **`asb/text_normalizer.hpp/.cpp`**: `TextNormalizer` implementing explicit, independently toggleable Arabic orthographic rules while preserving the original input string separately.
- **`asb/edit_distance.hpp/.cpp`**: Code-point-level Levenshtein distance and Unrestricted Damerau-Levenshtein distance (Lowrance-Wagner), both with bounded early-termination overloads.
- **`asb/candidate_ranking.hpp/.cpp`**: Deterministic candidate ranking (`edit_distance` ascending -> frequency availability & frequency descending -> lexicographical `term_utf8` ascending).
- **`asb/spell_index_interface.hpp`**: Unified `ISpellCorrectionIndex` contract (`metadata`, `build`, `search`, `clear`, `statistics`, `memory_usage_bytes`, `entry_count`).
- **`asb/cli.hpp/.cpp` & `main.cpp`**: Structured JSON CLI exposing `--health`, `--version`, `--normalize`, and `--distance`.

---

## 2. Unicode Handling Approach

- All normalization and edit-distance algorithms decode UTF-8 byte sequences into `std::u32string` Unicode code points **before** operating on characters.
- Edit distance is **never** computed over raw UTF-8 byte offsets (where Arabic letters occupy 2+ bytes).
- Malformed UTF-8 (invalid leading/continuation bytes, truncated multi-byte sequences, overlong encodings, UTF-16 surrogates `U+D800..U+DFFF`, and code points `> U+10FFFF`) is rejected explicitly via `std::invalid_argument` or `try_utf8_to_u32(...)`.

---

## 3. Arabic Normalization Rules & Python Parity

`NormalizationConfig` mirrors `backend/app/services/dataset_pipeline/normalizer.py` defaults and transformation order:

1. `unicode_normalization`: `NFC` (default), `NFD`, `NFKC`, `NFKD`, or `None`.
2. `strip_tatweel` (default `true`): strips `U+0640` (`ـ`).
3. `strip_diacritics` (default `false`): strips Arabic tashkeel and Quranic annotation marks (`U+0610..U+061A`, `U+064B..U+065F`, `U+0670`, `U+06D6..U+06DC`, `U+06DF..U+06E4`, `U+06E7..U+06E8`, `U+06EA..U+06ED`).
4. `normalize_alif` (default `false`): maps `أ آ إ ٱ` → `ا` (`U+0627`).
5. `normalize_alif_maqsura` (default `false`): maps `ى` (`U+0649`) → `ي` (`U+064A`).
6. `normalize_ta_marbuta` (default `false`): maps `ة` (`U+0629`) → `ه` (`U+0647`).
7. `custom_char_map` (default empty): optional per-codepoint replacement table.
8. `normalize_whitespace` (default `true`): collapses consecutive Unicode whitespace into single ASCII spaces and trims leading/trailing whitespace.

### Known Parity Scope Note
To avoid heavy external dependencies (such as ICU), `cpp_engine` implements canonical Unicode mark ordering and Arabic hamza/madda composition/decomposition (`NFC` / `NFD`) directly. Full general-purpose Unicode compatibility decomposition tables (`NFKC` / `NFKD` across non-Arabic scripts) are not bundled in C++17; if exact cross-script `NFKC`/`NFKD` compatibility normalization is required, apply it in the Python `unicodedata` pipeline prior to indexing.

---

## 4. Distance Metric Definitions

### Levenshtein Distance
- Operations: insertion, deletion, substitution (cost `1` each; match cost `0`).
- Complexity: `O(m * n)` time, `O(min(m, n))` rolling memory.
- Bounded variant (`levenshtein_distance_bounded`): applies length-difference pruning (`|m - n| > max_distance`) and row-minimum early termination.

### Damerau-Levenshtein Distance (Unrestricted Lowrance-Wagner)
- **Exact Variant**: **True Unrestricted Damerau-Levenshtein** implemented with the Lowrance-Wagner algorithm (`O(m * n)` time/space over `(m + 2) * (n + 2)` DP table and per-codepoint last-seen index map).
- Unlike Restricted Optimal String Alignment (OSA), substrings may be edited more than once (e.g., `d("ca", "abc") == 2`, whereas OSA returns `3`), and the metric **preserves the triangle inequality** needed for BK-Tree branch pruning.

---

## 5. Build, Test, and CLI Usage

### Build with CMake (Recommended)
```bash
cmake -S cpp_engine -B cpp_engine/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp_engine/build --parallel
ctest --test-dir cpp_engine/build --output-on-failure
```

### Fallback Build with `g++` (Minimal Environments Without CMake/GoogleTest)
```bash
./scripts/build_cpp_engine.sh
```

### CLI Usage Examples
```bash
# Engine health & implemented capabilities (reports bk_tree, symspell, and trie_levenshtein all true)
./cpp_engine/build/arabic_spell_bench_cli --health

# Engine version metadata
./cpp_engine/build/arabic_spell_bench_cli --version

# Configurable Arabic normalization (preserves original alongside normalized text)
./cpp_engine/build/arabic_spell_bench_cli --normalize \
  --text "  أَحْـمَدُ  " --normalize-alif --strip-diacritics

# Code-point edit distance calculation
./cpp_engine/build/arabic_spell_bench_cli --distance \
  --source "كتب" --target "كبت" --metric damerau_levenshtein --max-distance 2

# Execute BK-Tree, SymSpell, or Trie + Automaton approximate search over a UTF-8 corpus (.jsonl/.csv/.tsv/.txt)
./cpp_engine/build/arabic_spell_bench_cli --run \
  --algorithm bk_tree --dictionary dataset/processed/<dataset_id>.jsonl \
  --query "كتااب" --max-distance 2 --metric levenshtein --top-k 5

./cpp_engine/build/arabic_spell_bench_cli --run \
  --algorithm symspell --dictionary dataset/processed/<dataset_id>.jsonl \
  --query "كتااب" --max-distance 2 --prefix-length 7 --metric levenshtein --top-k 5

./cpp_engine/build/arabic_spell_bench_cli --run \
  --algorithm trie_levenshtein --dictionary dataset/processed/<dataset_id>.jsonl \
  --query "كتااب" --max-distance 2 --metric levenshtein --top-k 5
```

---

## 6. Known Limitations

- **SymSpell** and **Trie + Levenshtein Automaton** support `levenshtein` only (`damerau_levenshtein` is explicitly rejected with `UNSUPPORTED_METRIC`). See `documentation/bk_tree.md`, `documentation/symspell.md`, and `documentation/trie_levenshtein.md`.
- Compatibility normalization forms (`NFKC` / `NFKD`) only perform canonical Arabic composition/decomposition in the dependency-free C++ core (see Parity Scope Note above).
- If `cmake` or `GoogleTest` is missing from a host environment, GoogleTest targets in `tests/cpp/` cannot compile via CMake; use `tests/cpp/verify_core_standalone.cpp` + `tests/backend/test_cpp_normalization_parity.py` as direct alternative verification suites.
