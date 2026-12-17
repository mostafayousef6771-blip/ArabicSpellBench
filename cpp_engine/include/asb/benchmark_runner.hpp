#pragma once

#include <cstdint>
#include <ostream>
#include <string>
#include <vector>

#include "asb/types.hpp"

namespace asb {

struct CppBenchmarkRequest {
    AlgorithmType algorithm = AlgorithmType::BkTree;
    std::string dictionary_path;
    std::string queries_file;
    std::uint32_t max_edit_distance = 2;
    std::uint32_t prefix_length = 7;
    DistanceMetric metric = DistanceMetric::Levenshtein;
    std::uint32_t top_k = 5;
    std::uint32_t warmup_runs = 2;
    std::uint32_t measured_trials = 5;
    bool normalize_query = true;
    bool include_predictions = true;
    NormalizationConfig normalization{};
};

/**
 * Load benchmark query strings from a UTF-8 file (.jsonl, .csv, .tsv, or .txt).
 *
 * - .jsonl: Extracts "incorrect_word", falling back to "query" or "word".
 * - .csv / .tsv: Extracts "incorrect_word"/"query"/"word" column or column 0.
 * - .txt: One query token/phrase per non-empty line.
 */
std::vector<std::string> load_queries_file(const std::string& file_path);

/**
 * Capture process Peak RSS in bytes using OS resource usage counters when available.
 */
std::uint64_t capture_process_peak_rss_bytes() noexcept;

/**
 * Execute a reproducible C++17 benchmark run (dictionary load -> index build ->
 * warmup passes -> measured trials -> latency/memory/predictions JSON emission).
 */
int execute_cpp_benchmark(
    const CppBenchmarkRequest& request,
    std::ostream& out,
    std::ostream& err);

}  // namespace asb
