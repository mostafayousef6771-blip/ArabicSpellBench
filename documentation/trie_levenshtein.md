# Trie with Levenshtein Automaton (`algorithms/trie_levenshtein/`)

## 1. Overview

`TrieLevenshteinIndex` (`algorithms/trie_levenshtein/trie_levenshtein_index.hpp` and `.cpp`) implements Phase 07 of **ArabicSpellBench**: a genuine Unicode code point **Prefix Trie** traversed synchronously by a lazy deterministic **Levenshtein Automaton** implementing `asb::ISpellCorrectionIndex`.

Unlike BK-Tree (triangle-inequality metric pruning) and SymSpell (precomputed symmetric deletion keys), `TrieLevenshteinIndex` collapses shared dictionary prefixes into a single rooted tree over `char32_t` transitions and tracks bounded edit-distance states incrementally along each path, avoiding redundant dynamic programming computations across shared Arabic prefixes and pruning unreachable branches early.

---

## 2. Trie Structure & Arabic Normalization Handling

- **Unicode-Aware Transitions**: Input UTF-8 strings are decoded into `std::u32string` via `asb::utf8_to_u32` and normalized through the shared `asb::TextNormalizer`. Every edge in `TrieNode::children` stores a `(char32_t codepoint, std::uint32_t child_node_index)` pair sorted by code point for compact storage and logarithmic lookup—never raw UTF-8 byte prefixes.
- **Arena Storage**: Nodes live in a contiguous `std::vector<TrieNode>` (root at index `0`) for cache locality and deterministic iterative construction, clearing, and traversal.
- **Original Surface & Frequency Preservation**: Terminal nodes mark the end of normalized dictionary keys (`is_terminal = true`, `normalized_utf8`) and store a vector of `SurfaceVariant{term_utf8, frequency}`. Multiple surface forms normalizing to the same key (e.g., `أَحْمَد` and `احمد` when Alif and diacritic normalization are active) remain distinct candidates with their own frequency metadata. Missing frequencies (`std::nullopt`) are never fabricated as `0`.

---

## 3. Levenshtein Automaton Design & Pruning

`asb::algorithms::LevenshteinAutomaton` parameterizes a finite-state acceptor for a normalized query $q = q_0 q_1 \dots q_{m-1}$ and edit-distance bound $k$:

1. **Capped Frontier States**: Each automaton state is an integer vector $s[0 \dots m]$ where entries exceed $k$ are capped at $\text{cap} = k + 1$. Capping guarantees a finite canonical state space without changing any distance $\le k$.
2. **Initial State**: For the empty trie prefix at node `0`, $s[j] = \min(j, k + 1)$ for $0 \le j \le m$.
3. **Characteristic Alphabet Partitioning & Lazy Transition Caching**: Distinct code points occurring in $q$ receive equivalence class IDs $1 \dots U$; all characters absent from $q$ share class ID `0`. The DFA caches `step(state_id, class_id)` lazily in a flat transition matrix (`transition_table_`) and interns resulting states via `state_intern_`.
4. **Live-State Branch Pruning**: A state `q_s` is **live** (`is_live(q_s)`) iff $\min_{0 \le j \le m} s[j] \le k$. Whenever stepping across a trie edge produces a dead state ($\min_j s'[j] > k$), no descendant of that trie node can match $q$ within distance $k$, so the entire subtree is pruned immediately (`branches_pruned++`).
5. **Accepting States**: A terminal trie node reached with state `q_s` produces candidate matches iff `is_accepting(q_s)` ($s[m] \le k$), with exact Levenshtein distance $s[m]$.

---

## 4. Metric Support Contract

- **Supported**: `DistanceMetric::Levenshtein`
- **Explicitly Rejected**: `DistanceMetric::DamerauLevenshtein`
  - Standard single-character Levenshtein automaton frontiers track insertion, deletion, and substitution column transitions only and do not model unrestricted Lowrance-Wagner transpositions. Both C++ (`build()` / `search()` throwing `std::invalid_argument`), CLI (`UNSUPPORTED_METRIC`, exit code `1`), and FastAPI (`HTTP 422 UNSUPPORTED_METRIC`) reject Damerau-Levenshtein requests consistently.

---

## 5. Statistics, Telemetry & Memory Estimation

- **Index Statistics (`IndexStatistics`)**:
  - `entry_count`, `unique_normalized_count`, `terminal_node_count`
  - `node_count` (including root), `edge_count` (`node_count - 1` when built), `tree_depth`
  - `memory_usage_bytes` (`memory_is_estimated = true`): explicit sum of `sizeof(*this)`, `nodes_.capacity() * sizeof(TrieNode)`, per-node `children.capacity() * sizeof(std::pair<char32_t, std::uint32_t>)`, `normalized_utf8.capacity()`, and `SurfaceVariant` string/vector capacities.
- **Search Telemetry (`SearchResult`)**:
  - `states_visited`: number of live `(trie_node, automaton_state)` pairs visited during traversal.
  - `transitions_evaluated`: number of `(trie_edge, automaton_state)` transitions inspected.
  - `branches_pruned`: number of subtrees pruned upon reaching a dead automaton state.

---

## 6. CLI & FastAPI Integration

```bash
./cpp_engine/build/arabic_spell_bench_cli --run \
  --algorithm trie_levenshtein \
  --dictionary dataset/processed/<dataset_id>.jsonl \
  --query "كتااب" --max-distance 2 --metric levenshtein --top-k 5
```

And via FastAPI `POST /api/v1/spellcheck` with `"algorithm": "trie_levenshtein"`.
