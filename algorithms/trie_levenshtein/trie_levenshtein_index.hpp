#pragma once

#include <cstddef>
#include <cstdint>
#include <limits>
#include <optional>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "asb/spell_index_interface.hpp"
#include "asb/types.hpp"

namespace asb {
class TextNormalizer;
}  // namespace asb

namespace asb::algorithms {

/**
 * Lazy deterministic Levenshtein Automaton parameterized by a target query (UTF-32
 * code points) and maximum edit distance k.
 *
 * State representation:
 * - A state corresponds to a Levenshtein DP frontier row s[0..m] of length m + 1
 *   (where m = query.size()), with every value capped at k + 1.
 * - Characteristic equivalence partitioning: alphabet code points are partitioned
 *   into class 0 (code point absent from query) and classes 1..U (distinct query
 *   code points), making all transitions memoizable in a compact flat DFA table.
 * - A state is live iff min_j s[j] <= k, and accepting iff s[m] <= k (with exact
 *   edit distance s[m]).
 */
class LevenshteinAutomaton {
public:
    using StateId = std::uint32_t;
    static constexpr StateId kInvalidState = std::numeric_limits<StateId>::max();

    LevenshteinAutomaton(
        const std::u32string& query_u32,
        std::uint32_t max_edit_distance);

    StateId initial_state() const noexcept;
    std::uint32_t max_edit_distance() const noexcept;
    std::size_t query_length() const noexcept;

    /**
     * Transition from state_id on Unicode code point ch, computing and caching
     * the successor DFA state lazily if unseen.
     */
    StateId step(StateId state_id, char32_t ch);

    bool is_live(StateId state_id) const noexcept;
    bool is_accepting(StateId state_id) const noexcept;
    std::uint32_t distance(StateId state_id) const noexcept;
    const std::vector<std::uint32_t>& state_vector(StateId state_id) const;
    std::size_t materialized_state_count() const noexcept;

private:
    struct StateHash {
        std::size_t operator()(const std::vector<std::uint32_t>& vec) const noexcept;
    };

    std::u32string query_u32_{};
    std::uint32_t max_edit_distance_ = 0U;
    std::uint32_t cap_ = 1U;
    std::size_t alphabet_stride_ = 1U;

    // Maps each distinct codepoint in query_u32_ to a 1-based class id [1..U]; absent => 0.
    std::unordered_map<char32_t, std::uint32_t> char_classes_{};
    std::vector<char32_t> class_representative_{};

    std::vector<std::vector<std::uint32_t>> states_{};
    std::vector<std::uint8_t> state_live_{};
    std::vector<std::uint8_t> state_accepting_{};
    std::vector<std::uint32_t> state_distances_{};
    std::vector<StateId> transition_table_{};
    std::unordered_map<std::vector<std::uint32_t>, StateId, StateHash> state_intern_{};

    std::uint32_t classify(char32_t ch) const noexcept;
    StateId intern_state(std::vector<std::uint32_t> vec);
};

/**
 * Unicode-aware Prefix Trie combined with a Levenshtein Automaton for
 * Arabic approximate string matching.
 *
 * Key properties:
 * - Trie transitions strictly follow decoded Unicode code points (char32_t),
 *   never raw UTF-8 bytes.
 * - Preserves original dictionary surface forms and optional frequency metadata
 *   at terminal nodes without fabricating missing frequencies.
 * - Search traverses the Trie synchronously with the Levenshtein Automaton,
 *   pruning entire subtrees immediately whenever an automaton state becomes dead.
 * - Metric restriction: Supports DistanceMetric::Levenshtein only.
 *   Damerau-Levenshtein requests are explicitly rejected because standard
 *   character-by-character Levenshtein automaton frontiers do not model
 *   unrestricted adjacent/non-adjacent transpositions.
 * - Deterministic ranking: Delegates final candidate sorting and top-k
 *   truncation to asb::rank_candidates.
 */
class TrieLevenshteinIndex final : public ISpellCorrectionIndex {
public:
    struct SurfaceVariant {
        std::string term_utf8;
        std::optional<std::uint64_t> frequency;
    };

    struct TrieNode {
        // Sorted (codepoint, child_node_index) for compact storage and binary-search/ordered iteration.
        std::vector<std::pair<char32_t, std::uint32_t>> children{};
        bool is_terminal = false;
        std::string normalized_utf8{};
        std::vector<SurfaceVariant> variants{};

        std::optional<std::uint32_t> find_child(char32_t cp) const noexcept;
    };

    TrieLevenshteinIndex() = default;

    AlgorithmMetadata metadata() const override;
    AlgorithmType algorithm_type() const noexcept override;
    std::string algorithm_name() const override;

    static bool is_metric_supported(DistanceMetric metric) noexcept;

    void configure(
        std::uint32_t max_edit_distance,
        DistanceMetric metric,
        const NormalizationConfig& normalization = {});

    void build(
        const std::vector<DictionaryEntry>& dictionary,
        std::uint32_t max_edit_distance,
        DistanceMetric metric,
        const NormalizationConfig& normalization = {}) override;

    bool insert(const DictionaryEntry& entry);

    SearchResult search(
        const std::string& query_utf8,
        const SearchOptions& options) const override;

    void clear() noexcept override;
    IndexStatistics statistics() const noexcept override;
    std::size_t memory_usage_bytes() const noexcept override;
    std::size_t entry_count() const noexcept override;

    std::size_t last_search_states_visited() const noexcept;
    std::size_t last_search_transitions_evaluated() const noexcept;
    std::size_t last_search_branches_pruned() const noexcept;

private:
    std::vector<TrieNode> nodes_{};
    NormalizationConfig normalization_{};
    DistanceMetric metric_ = DistanceMetric::Levenshtein;
    std::uint32_t configured_max_edit_distance_ = 2U;

    std::size_t inserted_entry_count_ = 0U;
    std::size_t unique_normalized_count_ = 0U;
    std::size_t edge_count_ = 0U;
    std::size_t max_depth_ = 0U;
    double build_duration_ms_ = 0.0;
    bool has_frequency_data_ = false;
    bool is_built_ = false;

    mutable std::size_t last_search_states_visited_ = 0U;
    mutable std::size_t last_search_transitions_evaluated_ = 0U;
    mutable std::size_t last_search_branches_pruned_ = 0U;

    bool insert_with_normalizer(
        const DictionaryEntry& entry,
        const TextNormalizer& normalizer);
};

}  // namespace asb::algorithms
