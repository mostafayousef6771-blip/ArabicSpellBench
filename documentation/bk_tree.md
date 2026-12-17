# BK-Tree (Burkhard-Keller Metric Tree)

**Module**: `algorithms/bk_tree/bk_tree_index.hpp`, `algorithms/bk_tree/bk_tree_index.cpp`  
**Interface**: `asb::ISpellCorrectionIndex` (`asb::algorithms::BkTreeIndex`)

---

## 1. Data Structure & Storage

- The BK-Tree is stored in a contiguous arena (`std::vector<Node>`) rather than scattered heap allocations to improve cache locality and avoid recursive stack overflow.
- Each node represents one **unique normalized key** (`normalized_utf8`, `normalized_u32`) and stores:
  - `variants`: all distinct original dictionary surface forms (`term_utf8` + `std::optional<uint64_t> frequency`) that normalized to that key. Missing frequencies remain `std::nullopt` and are never fabricated.
  - `children`: labeled child edges `(edge_distance, child_node_index)` representing pairwise integer edit distances between the parent's `normalized_u32` and the child's `normalized_u32`.

---

## 2. Insertion & Duplicate Handling

1. Validate `entry.term_utf8` as valid UTF-8 and decode into `std::u32string` (throws `std::invalid_argument` on malformed UTF-8).
2. Normalize with `asb::TextNormalizer(normalization_)` without mutating the original surface form. Empty or empty-normalized strings are safely skipped (`insert()` returns `false`).
3. Traverse iteratively from the root:
   - Compute `d = metric(current.normalized_u32, norm_u32)`.
   - If `d == 0`, merge into `current.variants` (exact `term_utf8` duplicates deduplicate while preserving any real available frequency; distinct surface variants under normalization such as `"أحمد"` and `"احمد"` under `normalize_alif=true` are retained separately on the same node).
   - If child edge `d` exists, descend to that child; otherwise allocate a new child node and attach edge `(d, child_idx)`.

---

## 3. Search, Triangle-Inequality Pruning & Metric Validity

For any distance function $d$ satisfying the metric axioms (non-negativity, identity of indiscernibles, symmetry, and **triangle inequality** $d(x, z) \le d(x, y) + d(y, z)$), a radius query $q$ with threshold $k$ at a node $u$ with $d_u = d(u, q)$ guarantees that any descendant $v$ attached under edge $e = d(u, v)$ with $d(v, q) \le k$ must satisfy:

$$|d_u - k| \le e \le d_u + k$$

Child subtrees outside $[ \max(0, d_u - k),\ d_u + k ]$ are pruned safely.

### Validated Metrics in ArabicSpellBench
- **Levenshtein (`levenshtein`)**: Satisfies all metric axioms. Valid for BK-Tree pruning.
- **Unrestricted Damerau-Levenshtein (`damerau_levenshtein`)**: ArabicSpellBench implements **Unrestricted True Damerau-Levenshtein (Lowrance-Wagner)**, which satisfies the metric triangle inequality (unlike Restricted Optimal String Alignment / OSA). Valid for BK-Tree pruning.
- **Build/Query Metric Consistency Guard**: Because child edges are partitioned using the build-time metric, `BkTreeIndex::search()` explicitly rejects queries whose `options.metric` differs from the build metric (`std::invalid_argument`) rather than silently breaking triangle pruning.

Matching candidates are passed to `asb::rank_candidates(candidates, options.top_k)`:
1. Lowest `edit_distance` ascending
2. Frequency availability (real frequency ahead of missing), then highest `frequency` descending
3. Lexicographical `term_utf8` ascending

---

## 4. Complexity Considerations

Let $N$ be the number of unique normalized nodes, $L$ be average word length in Unicode code points, and $k$ be `max_edit_distance`:
- **Build time**: Expected $O(N \log N \cdot L^2)$ distance work (exact runtime depends on corpus length/edit distribution).
- **Query time**: Sublinear in $N$ for small $k$ ($O(N^\alpha \cdot L^2)$ with $0 < \alpha < 1$ depending on metric entropy), degrading toward $O(N)$ as $k$ increases relative to typical word lengths.
- **Space**: $O(N \cdot L)$ for strings and tree node/edge storage.

---

## 5. Memory Statistics & Calculation

`IndexStatistics` reports **measured structural counts** (`entry_count`, `unique_normalized_count`, `node_count`, `tree_depth`, `edge_count`, `build_duration_ms`) and an **explicitly estimated heap footprint** (`memory_is_estimated = true`):

$$\text{bytes} = \text{sizeof}(\text{BkTreeIndex}) + \text{nodes.capacity}() \cdot \text{sizeof}(\text{Node}) + \sum_{\text{node}} \left(\text{cap}(\text{norm\_utf8}) + \text{cap}(\text{norm\_u32})\cdot 4 + \text{cap}(\text{variants})\cdot\text{sizeof}(\text{SurfaceVariant}) + \sum_v \text{cap}(v.\text{term\_utf8}) + \text{cap}(\text{children})\cdot\text{sizeof}(\text{Edge})\right)$$

Allocator metadata overhead and OS RSS granularity are not included in this structural estimate; peak RSS capture belongs to the dedicated benchmarking phase.

---

## 6. Known Limitations

- BK-Tree supports only `DistanceMetric` values satisfied during `build()`; switching metrics requires rebuilding the tree.
- Large `max_edit_distance` relative to Arabic root lengths ($3$–$5$ letters) naturally widens $[d - k, d + k]$ and reduces pruning selectivity.
- Multi-algorithm benchmarks comparing BK-Tree against SymSpell and Trie + Automaton are not yet available because those two algorithms remain unimplemented in Phase 05.
