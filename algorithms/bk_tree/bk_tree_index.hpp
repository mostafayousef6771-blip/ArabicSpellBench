#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "asb/spell_index_interface.hpp"
#include "asb/types.hpp"

namespace asb {
class TextNormalizer;
}  // namespace asb

namespace asb::algorithms {

/**
 * Burkhard-Keller (BK-Tree) metric space index for Arabic approximate string matching.
 *
 * Key properties:
 * - Metric validity: Verified for DistanceMetric::Levenshtein and DistanceMetric::DamerauLevenshtein
 *   (Unrestricted Lowrance-Wagner variant, which satisfies the metric triangle inequality).
 * - Triangle-inequality pruning: At each visited node with distance d = d(node, query),
 *   only child edges e in [max(0, d - k), d + k] are traversed.
 * - Normalization decoupling: Uses asb::TextNormalizer per NormalizationConfig while
 *   preserving original surface forms and frequencies separately per normalized key.
 * - Deterministic ranking: Delegates ordering and top-k truncation to asb::rank_candidates.
 */
class BkTreeIndex final : public ISpellCorrectionIndex {
public:
    struct SurfaceVariant {
        std::string term_utf8;
        std::optional<std::uint64_t> frequency;
    };

    struct Node {
        std::string normalized_utf8;
        std::u32string normalized_u32;
        std::vector<SurfaceVariant> variants;
        // (edge_edit_distance, child_node_index)
        std::vector<std::pair<std::uint32_t, std::size_t>> children;
    };

    BkTreeIndex() = default;

    AlgorithmMetadata metadata() const override;
    AlgorithmType algorithm_type() const noexcept override;
    std::string algorithm_name() const override;

    /**
     * Validate whether a DistanceMetric satisfies the metric axioms (including
     * triangle inequality) required for safe BK-Tree pruning.
     */
    static bool is_metric_valid_for_pruning(DistanceMetric metric) noexcept;

    /**
     * Build the BK-Tree from a complete dictionary. Replaces any prior index state.
     * Throws std::invalid_argument on unsupported metrics or malformed UTF-8 terms.
     */
    void build(
        const std::vector<DictionaryEntry>& dictionary,
        std::uint32_t max_edit_distance,
        DistanceMetric metric,
        const NormalizationConfig& normalization = {}) override;

    /**
     * Configure an empty tree for incremental insertion() calls.
     * Throws std::invalid_argument if metric is invalid for BK-Tree pruning.
     */
    void configure(
        std::uint32_t max_edit_distance,
        DistanceMetric metric,
        const NormalizationConfig& normalization = {});

    /**
     * Insert a single dictionary entry into the BK-Tree.
     * Returns true if inserted or merged into an existing normalized node;
     * returns false if the entry is empty or normalizes to an empty string.
     * Throws std::invalid_argument on malformed UTF-8.
     */
    bool insert(const DictionaryEntry& entry);

    /**
     * Perform triangle-inequality pruned radius search and return deterministically ranked results.
     * Throws std::invalid_argument on malformed UTF-8 or if options.metric differs from the
     * metric used to partition tree child edges during build/configure.
     */
    SearchResult search(
        const std::string& query_utf8,
        const SearchOptions& options) const override;

    void clear() noexcept override;
    IndexStatistics statistics() const noexcept override;
    std::size_t memory_usage_bytes() const noexcept override;
    std::size_t entry_count() const noexcept override;

    /**
     * Number of BK-Tree nodes inspected during the most recent search() call.
     * Useful for verifying metric-tree pruning behavior in tests.
     */
    std::size_t last_search_nodes_visited() const noexcept;

private:
    std::vector<Node> nodes_{};
    NormalizationConfig normalization_{};
    DistanceMetric metric_ = DistanceMetric::Levenshtein;
    std::uint32_t configured_max_edit_distance_ = 2U;
    std::size_t inserted_entry_count_ = 0U;
    std::size_t unique_surface_count_ = 0U;
    std::size_t tree_depth_ = 0U;
    std::size_t edge_count_ = 0U;
    double build_duration_ms_ = 0.0;
    bool has_frequency_data_ = false;
    bool is_built_ = false;
    mutable std::size_t last_search_nodes_visited_ = 0U;

    bool insert_with_normalizer(
        const DictionaryEntry& entry,
        const TextNormalizer& normalizer);

    std::uint32_t compute_node_distance(
        const std::u32string& lhs,
        const std::u32string& rhs) const;
};

}  // namespace asb::algorithms
