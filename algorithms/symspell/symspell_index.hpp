#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

#include "asb/spell_index_interface.hpp"
#include "asb/types.hpp"

namespace asb::algorithms {

/**
 * SymSpell (Symmetric Delete) approximate string matching index over UTF-32 code points.
 *
 * Key properties:
 * - Symmetric-delete indexing: Precomputes deletion-only variants of normalized dictionary
 *   prefixes up to configured max_edit_distance and prefix_length during build().
 * - Unicode correctness: Operates strictly on decoded UTF-32 code points via utf8_to_u32
 *   and shared asb::TextNormalizer.
 * - Metric restriction: Supports DistanceMetric::Levenshtein only in Phase 06.
 *   Damerau-Levenshtein requests are explicitly rejected because standard deletion-only
 *   candidate generation does not guarantee completeness for unrestricted transpositions.
 * - Deterministic ranking: Delegates final candidate ordering and top-k truncation to
 *   asb::rank_candidates.
 */
class SymSpellIndex final : public ISpellCorrectionIndex {
public:
    static constexpr std::size_t kDefaultPrefixLength = 7U;

    struct SurfaceVariant {
        std::string term_utf8;
        std::optional<std::uint64_t> frequency;
    };

    struct TermEntry {
        std::string normalized_utf8;
        std::u32string normalized_u32;
        std::vector<SurfaceVariant> variants;
    };

    explicit SymSpellIndex(std::size_t prefix_length = kDefaultPrefixLength);

    AlgorithmMetadata metadata() const override;
    AlgorithmType algorithm_type() const noexcept override;
    std::string algorithm_name() const override;

    static bool is_metric_supported(DistanceMetric metric) noexcept;

    /**
     * Generate unique deletion-only variants for a UTF-32 term prefix up to
     * max_edit_distance deletions. Includes the 0-edit truncated prefix itself.
     * Returns an empty vector if input is empty.
     * Throws std::invalid_argument if prefix_length == 0.
     */
    static std::vector<std::u32string> generate_deletes(
        const std::u32string& codepoints,
        std::uint32_t max_edit_distance,
        std::size_t prefix_length = kDefaultPrefixLength);

    /**
     * UTF-8 convenience wrapper for generate_deletes (useful in tests and inspection).
     * Throws std::invalid_argument on malformed UTF-8 or prefix_length == 0.
     */
    static std::vector<std::string> generate_deletes_utf8(
        const std::string& utf8_input,
        std::uint32_t max_edit_distance,
        std::size_t prefix_length = kDefaultPrefixLength);

    std::size_t prefix_length() const noexcept;
    void set_prefix_length(std::size_t prefix_length);

    void build(
        const std::vector<DictionaryEntry>& dictionary,
        std::uint32_t max_edit_distance,
        DistanceMetric metric,
        const NormalizationConfig& normalization = {}) override;

    void build(
        const std::vector<DictionaryEntry>& dictionary,
        std::uint32_t max_edit_distance,
        DistanceMetric metric,
        const NormalizationConfig& normalization,
        std::size_t prefix_length);

    SearchResult search(
        const std::string& query_utf8,
        const SearchOptions& options) const override;

    void clear() noexcept override;
    IndexStatistics statistics() const noexcept override;
    std::size_t memory_usage_bytes() const noexcept override;
    std::size_t entry_count() const noexcept override;

    /**
     * Number of unique normalized candidate terms evaluated during the most recent search().
     */
    std::size_t last_search_candidates_evaluated() const noexcept;

private:
    std::size_t prefix_length_ = kDefaultPrefixLength;
    std::uint32_t configured_max_edit_distance_ = 2U;
    DistanceMetric metric_ = DistanceMetric::Levenshtein;
    NormalizationConfig normalization_{};

    std::vector<TermEntry> terms_{};
    std::unordered_map<std::string, std::size_t> normalized_to_term_id_{};
    std::unordered_map<std::u32string, std::vector<std::uint32_t>> deletes_{};

    std::size_t inserted_entry_count_ = 0U;
    std::size_t delete_association_count_ = 0U;
    std::size_t max_bucket_size_ = 0U;
    std::size_t generated_delete_variants_ = 0U;
    double build_duration_ms_ = 0.0;
    bool has_frequency_data_ = false;
    bool is_built_ = false;
    mutable std::size_t last_search_candidates_evaluated_ = 0U;
};

}  // namespace asb::algorithms
