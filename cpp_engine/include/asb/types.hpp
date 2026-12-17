#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

namespace asb {

enum class AlgorithmType {
    BkTree,
    SymSpell,
    TrieLevenshtein
};

enum class DistanceMetric {
    Levenshtein,
    DamerauLevenshtein
};

// Backward-compatible alias preserved from Phase 01 scaffolding.
using EditDistanceMetric = DistanceMetric;

enum class UnicodeNormalizationForm {
    None,
    NFC,
    NFKC,
    NFD,
    NFKD
};

/**
 * Configurable Arabic orthographic normalization profile.
 * Defaults mirror backend/app/services/dataset_pipeline/normalizer.py
 * (NormalizationOptions / ArabicNormalizationProfile).
 */
struct NormalizationConfig {
    UnicodeNormalizationForm unicode_normalization = UnicodeNormalizationForm::NFC;
    bool normalize_alif = false;
    bool normalize_alif_maqsura = false;
    bool normalize_ta_marbuta = false;
    bool strip_diacritics = false;
    bool strip_tatweel = true;
    bool normalize_whitespace = true;
    // Optional extensible per-codepoint replacement rules applied after core rules.
    std::unordered_map<char32_t, char32_t> custom_char_map{};
};

// Backward-compatible alias preserved from Phase 01 scaffolding.
using ArabicNormalizationConfig = NormalizationConfig;

struct NormalizedText {
    std::string original_utf8;
    std::string normalized_utf8;
    std::size_t original_codepoint_length = 0;
    std::size_t normalized_codepoint_length = 0;
    bool contains_arabic = false;
};

struct DictionaryEntry {
    std::string term_utf8;
    // Absent when corpus lacks frequency metadata; never fabricated as 0.
    std::optional<std::uint64_t> frequency = std::nullopt;
};

struct Candidate {
    std::string term_utf8;
    std::string normalized_term_utf8;
    std::uint32_t edit_distance = 0;
    // Absent when frequency information is unavailable in the source corpus.
    std::optional<std::uint64_t> frequency = std::nullopt;
};

// Backward-compatible alias preserved from Phase 01 scaffolding.
using CandidateMatch = Candidate;

struct SearchOptions {
    std::uint32_t max_edit_distance = 2;
    DistanceMetric metric = DistanceMetric::Levenshtein;
    std::uint32_t top_k = 5;
    bool normalize_query = false;
    NormalizationConfig normalization{};
};

struct SearchResult {
    std::string query_utf8;
    std::string normalized_query_utf8;
    AlgorithmType algorithm = AlgorithmType::BkTree;
    DistanceMetric metric = DistanceMetric::Levenshtein;
    std::uint32_t max_edit_distance = 2;
    std::vector<Candidate> candidates;
    double elapsed_microseconds = 0.0;
    std::size_t states_visited = 0;
    std::size_t transitions_evaluated = 0;
    std::size_t branches_pruned = 0;
};

struct IndexStatistics {
    std::size_t entry_count = 0;
    std::size_t unique_normalized_count = 0;
    std::size_t node_count = 0;
    std::size_t tree_depth = 0;
    std::size_t edge_count = 0;
    std::size_t terminal_node_count = 0;
    std::size_t prefix_length = 0;
    std::size_t delete_key_count = 0;
    std::size_t delete_association_count = 0;
    std::size_t max_bucket_size = 0;
    std::size_t generated_delete_variants = 0;
    std::size_t memory_usage_bytes = 0;
    bool memory_is_estimated = true;
    std::string memory_calculation_notes;
    double build_duration_ms = 0.0;
    std::uint32_t max_edit_distance = 0;
    DistanceMetric metric = DistanceMetric::Levenshtein;
    bool has_frequency_data = false;
    bool is_built = false;
};

struct AlgorithmMetadata {
    AlgorithmType type = AlgorithmType::BkTree;
    std::string id;
    std::string display_name;
    bool implemented = false;
    std::string phase_status = "not_implemented";
    std::vector<DistanceMetric> supported_metrics;
    std::string notes;
};

struct BenchmarkConfig {
    std::string experiment_id;
    AlgorithmType algorithm = AlgorithmType::BkTree;
    DistanceMetric metric = DistanceMetric::Levenshtein;
    std::uint32_t max_edit_distance = 2;
    std::uint32_t top_k = 5;
    std::uint32_t warmup_runs = 2;
    std::uint32_t measured_trials = 5;
    std::uint64_t random_seed = 42;
    NormalizationConfig normalization{};
};

struct QueryBenchmarkRecord {
    std::string query_utf8;
    std::vector<Candidate> candidates;
    double elapsed_microseconds = 0.0;
};

inline const char* to_string(AlgorithmType alg) noexcept {
    switch (alg) {
        case AlgorithmType::BkTree:
            return "bk_tree";
        case AlgorithmType::SymSpell:
            return "symspell";
        case AlgorithmType::TrieLevenshtein:
            return "trie_levenshtein";
    }
    return "unknown";
}

inline const char* to_string(DistanceMetric metric) noexcept {
    switch (metric) {
        case DistanceMetric::Levenshtein:
            return "levenshtein";
        case DistanceMetric::DamerauLevenshtein:
            return "damerau_levenshtein";
    }
    return "unknown";
}

inline const char* to_string(UnicodeNormalizationForm form) noexcept {
    switch (form) {
        case UnicodeNormalizationForm::None:
            return "none";
        case UnicodeNormalizationForm::NFC:
            return "NFC";
        case UnicodeNormalizationForm::NFKC:
            return "NFKC";
        case UnicodeNormalizationForm::NFD:
            return "NFD";
        case UnicodeNormalizationForm::NFKD:
            return "NFKD";
    }
    return "unknown";
}

}  // namespace asb
