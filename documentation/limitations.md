# Threats to Validity & Known Limitations

ArabicSpellBench prioritizes scientific honesty. Researchers interpreting outputs from this platform should account for the following structural, algorithmic, and environmental limitations:

---

## 1. Algorithmic Metric Boundaries

- **Levenshtein-Only Pruning in SymSpell & Trie + Automaton**:
  - `SymSpellIndex` uses symmetric deletion keys, which do not guarantee 100% recall under unrestricted Damerau-Levenshtein transpositions (`ab` ↔ `ba` when modeled as 1 transposition rather than 2 edits).
  - `TrieLevenshteinIndex` traverses a lazy deterministic Levenshtein finite-state automaton parameterized for insertion, deletion, and substitution transitions only.
  - Both algorithms explicitly reject `damerau_levenshtein` (`UNSUPPORTED_METRIC` / HTTP `422`).
- **Isolated BK-Tree Damerau-Levenshtein Ablation**:
  - `BkTreeIndex` supports both standard Levenshtein and unrestricted Lowrance-Wagner Damerau-Levenshtein (both satisfy the triangle inequality). Any Damerau-Levenshtein measurement is isolated from primary three-way Levenshtein comparisons.

---

## 2. Memory Accounting Scope

- **`index_heap_bytes` (`memory_is_estimated = true`)**: Reported per-index structural memory estimates are computed analytically inside each C++ index from container node counts, string buffers, hash buckets, and pointer tables. They exclude allocator slab overhead (`malloc`/`jemalloc`/Windows CRT heap metadata).
- **`peak_rss_bytes`**: Captured at the OS process level via `getrusage(RUSAGE_SELF)` on POSIX/macOS (`0` if unsupported in a non-POSIX minimal build). Because each algorithm benchmark executes as a separate CLI invocation, Peak RSS reflects the high-water mark of that process—including loaded file buffers—and not strictly differential delta RSS.

---

## 3. Synthetic Evaluation Errors vs. Real-World Arabic Typos

- Generated evaluation pairs (`dataset/synthetic_errors/`) inject random character insertions, deletions, substitutions, and transpositions seeded via PRNG.
- Real human Arabic typing errors exhibit strong domain biases (adjacent Arabic keyboard keys, Hamming-1 Hamza omissions `أ/إ/آ -> ا`, Ta Marbuta / Haa confusion `ة/ه`, Alif Maqsura / Yaa confusion `ى/ي`, and morphological prefix/suffix errors).
- Accuracy metrics (`Top-1`, `Top-K`, `MRR`) measured on `synthetic_evaluation_data` are stratified separately from held-out corpus or real typo datasets and must **not** be generalized uncritically as real-world human typo accuracy.

---

## 4. Microbenchmark Timing & Warm-up Noise

- Single-thread steady-clock query timings (`std::chrono::steady_clock`) remain sensitive to OS background scheduling, thermal throttling, CPU frequency scaling, and L1/L2/L3 cache occupancy.
- Very short dictionary runs (`N < 1,000`) yield sub-millisecond batch times where OS timer granularity and branch prediction dominate algorithmic asymptotics. Researchers should run multiple trials (`measured_trials >= 5`) after `warmup_runs >= 2` and inspect median/IQR alongside Wilcoxon / permutation p-values rather than single-run means.

---

## 5. Statistical Power with Small Samples

- Log-log scaling regression requires distinct dictionary cardinalities ($N$). When only 2 distinct sizes exist, $R^2 = 1.0$ holds mechanically for OLS linear regression through two points and carries zero inferential significance.
- Non-parametric Wilcoxon signed-rank and permutation tests cannot confirm practical superiority on tiny query batches (`query_count < 20`).

---

## 6. Runtime Dependency & Platform Notes

- Full Python statistical inference and plotting (`backend/requirements.txt`) require `fastapi`, `pydantic`, `numpy`, `pandas`, `scipy`, and `matplotlib`. In stripped-down Python stdlib environments without those packages, the statistical analysis engine falls back cleanly for pure-Python descriptive/bootstrap/permutation math while skipping Matplotlib plot rendering (`matplotlib_available: false`) and FastAPI `TestClient` tests.
- Building with CMake GoogleTest requires CMake (`>= 3.16`) plus either a pre-installed system `GTest` package or network access for `FetchContent`. When offline or without CMake, `tests/cpp/verify_core_standalone.cpp` serves as the standalone C++17 oracle test runner.
