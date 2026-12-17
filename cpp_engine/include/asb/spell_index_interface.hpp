#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "asb/types.hpp"

namespace asb {

/**
 * Abstract interface implemented by all approximate string matching indices
 * in ArabicSpellBench (BK-Tree, SymSpell, Trie + Levenshtein Automaton).
 */
class ISpellCorrectionIndex {
public:
    virtual ~ISpellCorrectionIndex() = default;

    virtual AlgorithmMetadata metadata() const = 0;
    virtual AlgorithmType algorithm_type() const noexcept = 0;
    virtual std::string algorithm_name() const = 0;

    /**
     * Build the index from dictionary entries (with optional frequency values).
     */
    virtual void build(
        const std::vector<DictionaryEntry>& dictionary,
        std::uint32_t max_edit_distance,
        DistanceMetric metric,
        const NormalizationConfig& normalization = {}) = 0;

    /**
     * Query ranked correction candidates within the configured SearchOptions.
     */
    virtual SearchResult search(
        const std::string& query_utf8,
        const SearchOptions& options) const = 0;

    /**
     * Remove all indexed state and release memory.
     */
    virtual void clear() noexcept = 0;

    /**
     * Return current structural & configuration statistics for the index.
     */
    virtual IndexStatistics statistics() const noexcept = 0;

    /**
     * Estimated heap memory footprint of the index structure in bytes.
     */
    virtual std::size_t memory_usage_bytes() const noexcept = 0;

    /**
     * Number of indexed dictionary entries.
     */
    virtual std::size_t entry_count() const noexcept = 0;
};

/**
 * Return metadata descriptors for all three planned algorithms.
 */
inline std::vector<AlgorithmMetadata> planned_algorithm_metadata() {
    return {
        AlgorithmMetadata{
            AlgorithmType::BkTree,
            "bk_tree",
            "BK-Tree",
            true,
            "ready",
            {DistanceMetric::Levenshtein, DistanceMetric::DamerauLevenshtein},
            "Implemented with triangle-inequality pruning over UTF-32 code points.",
        },
        AlgorithmMetadata{
            AlgorithmType::SymSpell,
            "symspell",
            "SymSpell",
            true,
            "ready",
            {DistanceMetric::Levenshtein},
            "Implemented using symmetric-delete indexing over UTF-32 code points with configurable prefix length (Levenshtein only).",
        },
        AlgorithmMetadata{
            AlgorithmType::TrieLevenshtein,
            "trie_levenshtein",
            "Trie + Levenshtein Automaton",
            true,
            "ready",
            {DistanceMetric::Levenshtein},
            "Implemented with Unicode codepoint Prefix Trie and lazy deterministic Levenshtein Automaton pruning (Levenshtein only).",
        },
    };
}

}  // namespace asb
