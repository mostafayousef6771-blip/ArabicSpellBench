# SymSpell Implementation (`algorithms/symspell/`)

## 1. Symmetric-Delete Concept

The **SymSpell** (`SymSpellIndex`) algorithm precomputes **deletion-only** variants of dictionary prefixes during index construction rather than generating insertions, substitutions, and transpositions at query time. Because any Levenshtein edit between a query $Q$ and dictionary term $D$ of cost $\le k$ deletes at most $k$ characters from $D$ and at most $k$ characters from $Q$ to reach a shared subsequence, searching only requires deleting $\le k$ characters from the query prefix and probing a hash table.

---

## 2. Delete Generation & Prefix Truncation

- All delete generation operates on **decoded Unicode code points** (`std::u32string` via `asb::utf8_to_u32`), never raw UTF-8 byte offsets.
- Each normalized dictionary term or query $w$ is first truncated to its configurable prefix of length $P$ (`prefix_length`, default `7`, minimum `1`).
- `SymSpellIndex::generate_deletes(...)` enumerates combinations of $0 \dots k$ deletions (`max_edit_distance`) in strictly monotonic index order (`start_pos`) combined with per-term hash deduplication (`std::unordered_set<std::u32string>`), ensuring:
  - No permutation duplicates (e.g., deleting index $0$ then $1$ vs. $1$ then $0$).
  - No repeated-character collisions (e.g., Arabic repeated letters such as `"ممم"`).
  - Inclusion of the `0`-edit truncated prefix itself and `""` when $|prefix| \le k$, guaranteeing completeness against full Levenshtein search for any $P \ge 1$ and $k \ge 0$.

---

## 3. Data Structures & Duplicate Handling

- `terms_` (`std::vector<TermEntry>`): Contiguous store of unique normalized dictionary terms (`normalized_utf8`, `normalized_u32`, and preserved `SurfaceVariant` entries containing original surface `term_utf8` and optional `frequency`).
- `normalized_to_term_id_`: Maps unique normalized UTF-8 forms to a compact `uint32_t` index into `terms_`. Duplicate surface variants merge cleanly without fabricating missing frequencies.
- `deletes_` (`std::unordered_map<std::u32string, std::vector<std::uint32_t>>`): Maps each unique UTF-32 delete key directly to deduplicated `uint32_t` term indices.
- Distinct statistics tracked cleanly:
  - `entry_count`: Total valid dictionary records processed.
  - `unique_normalized_count`: Unique normalized terms (`terms_.size()`).
  - `delete_key_count`: Distinct delete keys in `deletes_` (`deletes_.size()`).
  - `delete_association_count`: Total `(delete_key -> term_id)` associations across all buckets.
  - `max_bucket_size`: Largest bucket size in `deletes_`.
  - `generated_delete_variants`: Total deduplicated per-term delete variants generated across unique normalized terms.

---

## 4. Nine-Stage Search Pipeline

`SymSpellIndex::search(query_utf8, options)` executes deterministically without brute-force dictionary scanning:

1. Validate metric (`DistanceMetric::Levenshtein` only) and verify `options.max_edit_distance <= configured_max_edit_distance_`.
2. Decode UTF-8 query to UTF-32 and optionally apply `asb::TextNormalizer` (`options.normalization`).
3. Generate unique query delete variants up to `options.max_edit_distance` within `prefix_length`.
4. Probe `deletes_` for each query delete key to collect matching `term_id`s.
5. Deduplicate candidate `term_id`s via an $O(|\text{terms}|)$ byte visited array (`seen_term`).
6. Verify each unique candidate using `asb::levenshtein_distance_bounded(term.normalized_u32, query_u32, options.max_edit_distance)`.
7. Discard any candidate exceeding `options.max_edit_distance`.
8. Expand surviving `SurfaceVariant` surface strings and rank deterministically via `asb::rank_candidates(...)`.
9. Truncate to `options.top_k` and record elapsed microseconds.

---

## 5. Distance Metric Limitation

**SymSpell supports `DistanceMetric::Levenshtein` only in Phase 06.**

Requests specifying `DistanceMetric::DamerauLevenshtein` are explicitly rejected at the C++ index layer (`std::invalid_argument`), CLI (`UNSUPPORTED_METRIC`, exit code `1`), and FastAPI endpoint (HTTP `422 UNSUPPORTED_METRIC`).

**Rationale:** Standard deletion-only candidate generation intersects single-character deletion subsequences. Under adjacent transposition (and unrestricted Lowrance-Wagner multi-edit transpositions), a transposition of distance $1$ requires deleting **2** characters from both strings (cost-1 edit needing 2 deletes per side), so 1-delete candidate sets do not guarantee completeness without extended transposition-aware delete rules or increased delete depth.

---

## 6. Complexity & Memory Estimation

- **Index Build Time**: $O\left(N_{\text{unique}} \cdot \sum_{i=0}^{k} \binom{\min(L, P)}{i}\right)$
- **Query Lookup Time**: $O\left(\sum_{i=0}^{k} \binom{\min(L_q, P)}{i}\right)$ hash lookups + bounded Levenshtein verification over deduplicated hits.
- **Memory Estimation (`memory_is_estimated = true`)**:
  Computed deterministically from container capacities and hash-table structure:
  `sizeof(*this)` + `terms_.capacity() * sizeof(TermEntry)` + UTF-8/`u32string` buffers + `SurfaceVariant` capacities + `bucket_count() * sizeof(void*)` + per-node overhead + key/bucket capacities.
