
#include "asb/benchmark_runner.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <memory>
#include <numeric>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <psapi.h>
#endif

#if defined(__unix__) || defined(__APPLE__)
#include <sys/resource.h>
#endif

#include "asb/dictionary_loader.hpp"
#include "asb/json_utils.hpp"
#include "asb/timer.hpp"
#include "asb/utf8_arabic.hpp"
#include "bk_tree/bk_tree_index.hpp"
#include "symspell/symspell_index.hpp"
#include "trie_levenshtein/trie_levenshtein_index.hpp"

namespace asb {
namespace {

std::string trim_ws(const std::string& s) {
    std::size_t start = 0U;
    while (start < s.size() &&
           (s[start] == ' ' || s[start] == '\t' || s[start] == '\r' || s[start] == '\n')) {
        ++start;
    }
    std::size_t end = s.size();
    while (end > start &&
           (s[end - 1U] == ' ' || s[end - 1U] == '\t' ||
            s[end - 1U] == '\r' || s[end - 1U] == '\n')) {
        --end;
    }
    return s.substr(start, end - start);
}

std::string to_lower_ascii(std::string s) {
    for (char& ch : s) {
        ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    }
    return s;
}

std::string file_ext_lower(const std::string& path) {
    const std::size_t slash = path.find_last_of("/\\");
    const std::size_t dot = path.find_last_of('.');
    if (dot == std::string::npos || (slash != std::string::npos && dot < slash)) {
        return "";
    }
    return to_lower_ascii(path.substr(dot));
}

bool skip_ws(const std::string& s, std::size_t& pos) {
    while (pos < s.size() &&
           (s[pos] == ' ' || s[pos] == '\t' || s[pos] == '\r' || s[pos] == '\n')) {
        ++pos;
    }
    return pos < s.size();
}

std::string parse_json_str(const std::string& s, std::size_t& pos) {
    if (pos >= s.size() || s[pos] != '"') {
        throw std::invalid_argument("Expected JSON string opening quote");
    }
    ++pos;
    std::string result;
    while (pos < s.size()) {
        const char ch = s[pos++];
        if (ch == '"') {
            return result;
        }
        if (ch == '\\') {
            if (pos >= s.size()) {
                throw std::invalid_argument("Unterminated escape in JSON string");
            }
            const char esc = s[pos++];
            switch (esc) {
                case '"': result.push_back('"'); break;
                case '\\': result.push_back('\\'); break;
                case '/': result.push_back('/'); break;
                case 'b': result.push_back('\b'); break;
                case 'f': result.push_back('\f'); break;
                case 'n': result.push_back('\n'); break;
                case 'r': result.push_back('\r'); break;
                case 't': result.push_back('\t'); break;
                case 'u': {
                    if (pos + 4U > s.size()) {
                        throw std::invalid_argument("Truncated \\uXXXX escape in JSON");
                    }
                    const std::string hex = s.substr(pos, 4U);
                    pos += 4U;
                    char* end_ptr = nullptr;
                    const unsigned long code = std::strtoul(hex.c_str(), &end_ptr, 16);
                    if (end_ptr != hex.c_str() + 4) {
                        throw std::invalid_argument("Invalid \\uXXXX hex escape in JSON");
                    }
                    auto cp = static_cast<char32_t>(code);
                    if (cp >= 0xD800U && cp <= 0xDBFFU) {
                        if (pos + 6U <= s.size() && s[pos] == '\\' && s[pos + 1U] == 'u') {
                            const std::string low_hex = s.substr(pos + 2U, 4U);
                            char* low_end = nullptr;
                            const unsigned long low_code =
                                std::strtoul(low_hex.c_str(), &low_end, 16);
                            if (low_end == low_hex.c_str() + 4 &&
                                low_code >= 0xDC00UL && low_code <= 0xDFFFUL) {
                                pos += 6U;
                                cp = 0x10000U +
                                     (((cp - 0xD800U) << 10U) |
                                      (static_cast<char32_t>(low_code) - 0xDC00U));
                            }
                        }
                    }
                    result += u32_to_utf8(std::u32string(1U, cp));
                    break;
                }
                default:
                    throw std::invalid_argument("Unsupported JSON escape");
            }
        } else {
            result.push_back(ch);
        }
    }
    throw std::invalid_argument("Unterminated JSON string");
}

void skip_json_val(const std::string& s, std::size_t& pos) {
    if (!skip_ws(s, pos)) {
        throw std::invalid_argument("Unexpected end of JSON value");
    }
    const char ch = s[pos];
    if (ch == '"') {
        (void)parse_json_str(s, pos);
        return;
    }
    if (ch == '{' || ch == '[') {
        const char open = ch;
        const char close = (open == '{') ? '}' : ']';
        int depth = 0;
        while (pos < s.size()) {
            const char cur = s[pos];
            if (cur == '"') {
                (void)parse_json_str(s, pos);
                continue;
            }
            if (cur == open) {
                ++depth;
            } else if (cur == close) {
                --depth;
                ++pos;
                if (depth == 0) {
                    return;
                }
                continue;
            }
            ++pos;
        }
        throw std::invalid_argument("Unterminated JSON container");
    }
    while (pos < s.size() && s[pos] != ',' && s[pos] != '}' && s[pos] != ']' &&
           s[pos] != ' ' && s[pos] != '\t' && s[pos] != '\r' && s[pos] != '\n') {
        ++pos;
    }
}

std::string parse_query_jsonl_line(const std::string& line, std::size_t line_no) {
    std::size_t pos = 0U;
    if (!skip_ws(line, pos) || line[pos] != '{') {
        throw std::invalid_argument(
            "Malformed query JSONL record at line " + std::to_string(line_no));
    }
    ++pos;

    std::optional<std::string> incorrect_word;
    std::optional<std::string> query_val;
    std::optional<std::string> word_val;

    while (skip_ws(line, pos)) {
        if (line[pos] == '}') {
            ++pos;
            break;
        }
        const std::string key = parse_json_str(line, pos);
        if (!skip_ws(line, pos) || line[pos] != ':') {
            throw std::invalid_argument(
                "Malformed JSONL separator in query file at line " + std::to_string(line_no));
        }
        ++pos;
        if (!skip_ws(line, pos)) {
            throw std::invalid_argument(
                "Missing JSONL value in query file at line " + std::to_string(line_no));
        }

        if ((key == "incorrect_word" || key == "query" || key == "word") && line[pos] == '"') {
            const std::string parsed = parse_json_str(line, pos);
            if (key == "incorrect_word") {
                incorrect_word = parsed;
            } else if (key == "query") {
                query_val = parsed;
            } else {
                word_val = parsed;
            }
        } else {
            skip_json_val(line, pos);
        }

        if (!skip_ws(line, pos)) {
            throw std::invalid_argument(
                "Unterminated query JSONL object at line " + std::to_string(line_no));
        }
        if (line[pos] == ',') {
            ++pos;
            continue;
        }
        if (line[pos] == '}') {
            ++pos;
            break;
        }
        throw std::invalid_argument(
            "Unexpected token in query JSONL object at line " + std::to_string(line_no));
    }

    if (incorrect_word.has_value() && !trim_ws(*incorrect_word).empty()) {
        return trim_ws(*incorrect_word);
    }
    if (query_val.has_value() && !trim_ws(*query_val).empty()) {
        return trim_ws(*query_val);
    }
    if (word_val.has_value() && !trim_ws(*word_val).empty()) {
        return trim_ws(*word_val);
    }
    throw std::invalid_argument(
        "Query JSONL object missing 'incorrect_word', 'query', or 'word' at line " +
        std::to_string(line_no));
}

std::vector<std::string> split_csv_line(const std::string& line, char delim) {
    std::vector<std::string> cols;
    std::string cur;
    bool in_quotes = false;
    for (std::size_t i = 0U; i < line.size(); ++i) {
        const char ch = line[i];
        if (ch == '"') {
            if (in_quotes && i + 1U < line.size() && line[i + 1U] == '"') {
                cur.push_back('"');
                ++i;
            } else {
                in_quotes = !in_quotes;
            }
        } else if (ch == delim && !in_quotes) {
            cols.push_back(cur);
            cur.clear();
        } else {
            cur.push_back(ch);
        }
    }
    cols.push_back(cur);
    return cols;
}

struct LatencySummaryStats {
    double min_ms = 0.0;
    double p25_ms = 0.0;
    double median_ms = 0.0;
    double mean_ms = 0.0;
    double p75_ms = 0.0;
    double iqr_ms = 0.0;
    double p95_ms = 0.0;
    double p99_ms = 0.0;
    double max_ms = 0.0;
    double std_ms = 0.0;
};

double percentile_sorted(const std::vector<double>& sorted, double fraction) {
    if (sorted.empty()) {
        return 0.0;
    }
    if (sorted.size() == 1U) {
        return sorted.front();
    }
    const double idx = fraction * static_cast<double>(sorted.size() - 1U);
    const std::size_t lo = static_cast<std::size_t>(std::floor(idx));
    const std::size_t hi = static_cast<std::size_t>(std::ceil(idx));
    const double weight = idx - static_cast<double>(lo);
    return sorted[lo] * (1.0 - weight) + sorted[hi] * weight;
}

LatencySummaryStats summarize_latencies(std::vector<double> values) {
    LatencySummaryStats s;
    if (values.empty()) {
        return s;
    }
    std::sort(values.begin(), values.end());
    s.min_ms = values.front();
    s.max_ms = values.back();
    s.p25_ms = percentile_sorted(values, 0.25);
    s.median_ms = percentile_sorted(values, 0.50);
    s.p75_ms = percentile_sorted(values, 0.75);
    s.iqr_ms = s.p75_ms - s.p25_ms;
    s.p95_ms = percentile_sorted(values, 0.95);
    s.p99_ms = percentile_sorted(values, 0.99);

    const double sum = std::accumulate(values.begin(), values.end(), 0.0);
    s.mean_ms = sum / static_cast<double>(values.size());

    double sq_diff_sum = 0.0;
    for (const double v : values) {
        const double diff = v - s.mean_ms;
        sq_diff_sum += diff * diff;
    }
    const double denom = (values.size() > 1U)
        ? static_cast<double>(values.size() - 1U)
        : 1.0;
    s.std_ms = std::sqrt(sq_diff_sum / denom);
    return s;
}

double compute_similarity(
    const std::string& norm_query_utf8,
    const std::string& norm_term_utf8,
    std::uint32_t edit_distance) {
    const std::size_t q_len = utf8_codepoint_length(norm_query_utf8);
    const std::size_t t_len = utf8_codepoint_length(norm_term_utf8);
    const std::size_t max_len = std::max(q_len, t_len);
    if (max_len == 0U) {
        return 1.0;
    }
    return std::max(
        0.0,
        1.0 - (static_cast<double>(edit_distance) / static_cast<double>(max_len)));
}

void write_candidates(std::ostream& out, const SearchResult& result) {
    out << "[";
    for (std::size_t i = 0U; i < result.candidates.size(); ++i) {
        if (i > 0U) {
            out << ",";
        }
        const auto& cand = result.candidates[i];
        const double sim = compute_similarity(
            result.normalized_query_utf8,
            cand.normalized_term_utf8,
            cand.edit_distance);
        out << "{"
            << "\"term\":" << json::quote(cand.term_utf8) << ","
            << "\"normalized_term\":" << json::quote(cand.normalized_term_utf8) << ","
            << "\"edit_distance\":" << cand.edit_distance << ",";
        if (cand.frequency.has_value()) {
            out << "\"frequency\":" << *cand.frequency << ",";
        } else {
            out << "\"frequency\":null,";
        }
        out << "\"similarity_score\":" << std::fixed << std::setprecision(6) << sim
            << "}";
    }
    out << "]";
}

struct TrialMetrics {
    std::uint32_t trial_index = 0;
    double total_batch_ms = 0.0;
    LatencySummaryStats stats{};
    double throughput_qps = 0.0;
    std::size_t states_visited = 0;
    std::size_t transitions_evaluated = 0;
    std::size_t branches_pruned = 0;
};

std::string detect_compiler_label() {
#if defined(__clang__)
    std::ostringstream oss;
    oss << "Clang " << __clang_major__ << "." << __clang_minor__ << "." << __clang_patchlevel__;
    return oss.str();
#elif defined(__GNUC__)
    std::ostringstream oss;
    oss << "GCC " << __GNUC__ << "." << __GNUC_MINOR__ << "." << __GNUC_PATCHLEVEL__;
    return oss.str();
#elif defined(_MSC_VER)
    std::ostringstream oss;
    oss << "MSVC " << _MSC_VER;
    return oss.str();
#else
    return "unknown";
#endif
}

std::string detect_optimization_label() {
#if defined(ASB_OPT_FLAGS)
    return ASB_OPT_FLAGS;
#elif defined(_MSC_VER)
#  if defined(NDEBUG)
    return "/O2";
#  else
    return "/Od";
#  endif
#elif defined(__OPTIMIZE__)
    return "-O2_or_higher";
#else
    return "-O0";
#endif
}

}  // namespace

std::vector<std::string> load_queries_file(const std::string& file_path) {
    std::ifstream in(file_path, std::ios::binary);
    if (!in.is_open()) {
        throw std::runtime_error("Unable to open queries file: " + file_path);
    }

    std::ostringstream buffer;
    buffer << in.rdbuf();
    std::string raw_content = buffer.str();
    if (has_utf8_bom(raw_content)) {
        raw_content = strip_utf8_bom(raw_content);
    }
    (void)utf8_to_u32(raw_content);

    const std::string ext = file_ext_lower(file_path);
    std::istringstream stream(raw_content);
    std::string line;
    std::size_t line_no = 0U;
    std::size_t query_col = 0U;
    bool checked_header = false;
    std::vector<std::string> queries;

    while (std::getline(stream, line)) {
        ++line_no;
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        const std::string trimmed = trim_ws(line);
        if (trimmed.empty()) {
            continue;
        }

        if (ext == ".jsonl") {
            queries.push_back(parse_query_jsonl_line(trimmed, line_no));
            continue;
        }

        if (ext == ".csv" || ext == ".tsv") {
            const char delim = (ext == ".tsv") ? '\t' : ',';
            const std::vector<std::string> cols = split_csv_line(line, delim);
            if (!checked_header) {
                checked_header = true;
                bool header_detected = false;
                for (std::size_t i = 0U; i < cols.size(); ++i) {
                    const std::string h = to_lower_ascii(trim_ws(cols[i]));
                    if (h == "incorrect_word" || h == "query" || h == "word" || h == "term") {
                        query_col = i;
                        header_detected = true;
                        break;
                    }
                }
                if (header_detected) {
                    continue;
                }
            }
            if (query_col < cols.size()) {
                const std::string val = trim_ws(cols[query_col]);
                if (!val.empty()) {
                    queries.push_back(val);
                }
            }
            continue;
        }

        queries.push_back(trimmed);
    }

    if (queries.empty()) {
        throw std::invalid_argument("Queries file contains no valid non-empty queries.");
    }
    return queries;
}

std::uint64_t capture_process_peak_rss_bytes() noexcept {
#if defined(_WIN32)
    PROCESS_MEMORY_COUNTERS_EX counters{};
    counters.cb = sizeof(counters);

    if (GetProcessMemoryInfo(
            GetCurrentProcess(),
            reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&counters),
            sizeof(counters))) {
        return static_cast<std::uint64_t>(counters.PeakWorkingSetSize);
    }

#elif defined(__unix__) || defined(__APPLE__)
    struct rusage ru{};
    if (getrusage(RUSAGE_SELF, &ru) == 0 && ru.ru_maxrss > 0) {
#if defined(__APPLE__)
        return static_cast<std::uint64_t>(ru.ru_maxrss);
#else
        return static_cast<std::uint64_t>(ru.ru_maxrss) * 1024ULL;
#endif
    }
#endif
    return 0ULL;
}

int execute_cpp_benchmark(
    const CppBenchmarkRequest& request,
    std::ostream& out,
    std::ostream& err) {
    if (request.measured_trials == 0U) {
        err << json::format_error(
            "INVALID_ARGUMENT",
            "--measured-trials must be at least 1.")
            << "\n";
        return 1;
    }

    if (request.algorithm == AlgorithmType::SymSpell &&
        !algorithms::SymSpellIndex::is_metric_supported(request.metric)) {
        err << json::format_error(
            "UNSUPPORTED_METRIC",
            "SymSpell supports only 'levenshtein' distance; "
            "symmetric-delete candidate generation does not guarantee completeness for "
            "unrestricted transpositions.")
            << "\n";
        return 1;
    }

    if (request.algorithm == AlgorithmType::TrieLevenshtein &&
        !algorithms::TrieLevenshteinIndex::is_metric_supported(request.metric)) {
        err << json::format_error(
            "UNSUPPORTED_METRIC",
            "Trie + Levenshtein Automaton supports only 'levenshtein' distance; "
            "standard Levenshtein automaton transitions do not model transpositions.")
            << "\n";
        return 1;
    }

    try {
        const DictionaryLoadReport loaded = load_dictionary_file(request.dictionary_path);
        const std::vector<std::string> queries = load_queries_file(request.queries_file);

        std::unique_ptr<ISpellCorrectionIndex> index;
        if (request.algorithm == AlgorithmType::SymSpell) {
            auto sym = std::make_unique<algorithms::SymSpellIndex>(
                static_cast<std::size_t>(request.prefix_length));
            sym->build(
                loaded.entries,
                request.max_edit_distance,
                request.metric,
                request.normalization,
                static_cast<std::size_t>(request.prefix_length));
            index = std::move(sym);
        } else if (request.algorithm == AlgorithmType::TrieLevenshtein) {
            auto trie = std::make_unique<algorithms::TrieLevenshteinIndex>();
            trie->build(
                loaded.entries,
                request.max_edit_distance,
                request.metric,
                request.normalization);
            index = std::move(trie);
        } else {
            auto bk = std::make_unique<algorithms::BkTreeIndex>();
            bk->build(
                loaded.entries,
                request.max_edit_distance,
                request.metric,
                request.normalization);
            index = std::move(bk);
        }

        const IndexStatistics stats = index->statistics();

        SearchOptions search_opts;
        search_opts.max_edit_distance = request.max_edit_distance;
        search_opts.metric = request.metric;
        search_opts.top_k = request.top_k;
        search_opts.normalize_query = request.normalize_query;
        search_opts.normalization = request.normalization;

        for (std::uint32_t w = 0U; w < request.warmup_runs; ++w) {
            for (const auto& q : queries) {
                (void)index->search(q, search_opts);
            }
        }

        std::vector<TrialMetrics> trials;
        trials.reserve(request.measured_trials);

        std::vector<double> pooled_query_ms;
        pooled_query_ms.reserve(
            static_cast<std::size_t>(request.measured_trials) * queries.size());

        std::vector<double> per_query_sum_ms(queries.size(), 0.0);
        std::vector<SearchResult> last_trial_results;
        last_trial_results.reserve(queries.size());

        for (std::uint32_t t = 0U; t < request.measured_trials; ++t) {
            TrialMetrics tm;
            tm.trial_index = t;
            std::vector<double> trial_latencies_ms;
            trial_latencies_ms.reserve(queries.size());
            const bool capture_final = (t + 1U == request.measured_trials);
            if (capture_final) {
                last_trial_results.clear();
            }

            ScopedTimer batch_timer;
            for (std::size_t qi = 0U; qi < queries.size(); ++qi) {
                SearchResult res = index->search(queries[qi], search_opts);
                const double q_ms = res.elapsed_microseconds / 1000.0;
                trial_latencies_ms.push_back(q_ms);
                pooled_query_ms.push_back(q_ms);
                per_query_sum_ms[qi] += q_ms;
                tm.states_visited += res.states_visited;
                tm.transitions_evaluated += res.transitions_evaluated;
                tm.branches_pruned += res.branches_pruned;
                if (capture_final) {
                    last_trial_results.push_back(std::move(res));
                }
            }
            tm.total_batch_ms = batch_timer.elapsed_milliseconds();
            tm.stats = summarize_latencies(trial_latencies_ms);
            tm.throughput_qps = (tm.total_batch_ms > 0.0)
                ? (static_cast<double>(queries.size()) / (tm.total_batch_ms / 1000.0))
                : 0.0;
            trials.push_back(std::move(tm));
        }

        const LatencySummaryStats pooled_stats = summarize_latencies(pooled_query_ms);
        double batch_sum_ms = 0.0;
        for (const auto& tm : trials) {
            batch_sum_ms += tm.total_batch_ms;
        }
        const double mean_batch_ms = batch_sum_ms / static_cast<double>(trials.size());
        const double overall_qps = (mean_batch_ms > 0.0)
            ? (static_cast<double>(queries.size()) / (mean_batch_ms / 1000.0))
            : 0.0;

        const std::uint64_t peak_rss_bytes = capture_process_peak_rss_bytes();

        out << std::fixed << std::setprecision(6)
            << "{"
            << "\"status\":\"ok\","
            << "\"mode\":\"benchmark\","
            << "\"compiler\":" << json::quote(detect_compiler_label()) << ","
            << "\"optimization_flags\":" << json::quote(detect_optimization_label()) << ","
            << "\"algorithm\":" << json::quote(to_string(request.algorithm)) << ","
            << "\"metric\":" << json::quote(to_string(request.metric)) << ","
            << "\"max_edit_distance\":" << request.max_edit_distance << ",";
        if (request.algorithm == AlgorithmType::SymSpell) {
            out << "\"prefix_length\":" << stats.prefix_length << ",";
        }
        out << "\"top_k\":" << request.top_k << ","
            << "\"warmup_runs\":" << request.warmup_runs << ","
            << "\"measured_trials\":" << request.measured_trials << ","
            << "\"dictionary_entries_loaded\":" << loaded.entries.size() << ","
            << "\"query_count\":" << queries.size() << ",";

        out << "\"index_statistics\":{"
            << "\"entry_count\":" << stats.entry_count << ","
            << "\"unique_normalized_count\":" << stats.unique_normalized_count << ","
            << "\"node_count\":" << stats.node_count << ","
            << "\"tree_depth\":" << stats.tree_depth << ","
            << "\"edge_count\":" << stats.edge_count << ","
            << "\"terminal_node_count\":" << stats.terminal_node_count << ","
            << "\"prefix_length\":" << stats.prefix_length << ","
            << "\"delete_key_count\":" << stats.delete_key_count << ","
            << "\"delete_association_count\":" << stats.delete_association_count << ","
            << "\"max_bucket_size\":" << stats.max_bucket_size << ","
            << "\"generated_delete_variants\":" << stats.generated_delete_variants << ","
            << "\"memory_usage_bytes\":" << stats.memory_usage_bytes << ","
            << "\"memory_is_estimated\":" << json::boolean(stats.memory_is_estimated) << ","
            << "\"memory_calculation_notes\":" << json::quote(stats.memory_calculation_notes) << ","
            << "\"build_duration_ms\":" << stats.build_duration_ms << ","
            << "\"has_frequency_data\":" << json::boolean(stats.has_frequency_data) << ","
            << "\"is_built\":" << json::boolean(stats.is_built)
            << "},";

        out << "\"memory\":{"
            << "\"index_heap_bytes\":" << stats.memory_usage_bytes << ","
            << "\"peak_rss_bytes\":" << peak_rss_bytes << ","
            << "\"memory_is_estimated\":" << json::boolean(stats.memory_is_estimated)
            << "},";

        out << "\"latency_summary_ms\":{"
            << "\"index_build_ms\":" << stats.build_duration_ms << ","
            << "\"min_query_ms\":" << pooled_stats.min_ms << ","
            << "\"p25_query_ms\":" << pooled_stats.p25_ms << ","
            << "\"median_query_ms\":" << pooled_stats.median_ms << ","
            << "\"mean_query_ms\":" << pooled_stats.mean_ms << ","
            << "\"p75_query_ms\":" << pooled_stats.p75_ms << ","
            << "\"iqr_query_ms\":" << pooled_stats.iqr_ms << ","
            << "\"p95_query_ms\":" << pooled_stats.p95_ms << ","
            << "\"p99_query_ms\":" << pooled_stats.p99_ms << ","
            << "\"max_query_ms\":" << pooled_stats.max_ms << ","
            << "\"std_query_ms\":" << pooled_stats.std_ms << ","
            << "\"mean_batch_ms\":" << mean_batch_ms << ","
            << "\"throughput_qps\":" << std::setprecision(2) << overall_qps
            << std::setprecision(6) << "},";

        out << "\"trials\":[";
        for (std::size_t i = 0U; i < trials.size(); ++i) {
            if (i > 0U) {
                out << ",";
            }
            const auto& tm = trials[i];
            out << "{"
                << "\"trial_index\":" << tm.trial_index << ","
                << "\"total_batch_ms\":" << tm.total_batch_ms << ","
                << "\"min_query_ms\":" << tm.stats.min_ms << ","
                << "\"median_query_ms\":" << tm.stats.median_ms << ","
                << "\"mean_query_ms\":" << tm.stats.mean_ms << ","
                << "\"p95_query_ms\":" << tm.stats.p95_ms << ","
                << "\"p99_query_ms\":" << tm.stats.p99_ms << ","
                << "\"max_query_ms\":" << tm.stats.max_ms << ","
                << "\"throughput_qps\":" << std::setprecision(2) << tm.throughput_qps
                << std::setprecision(6) << ","
                << "\"states_visited\":" << tm.states_visited << ","
                << "\"transitions_evaluated\":" << tm.transitions_evaluated << ","
                << "\"branches_pruned\":" << tm.branches_pruned
                << "}";
        }
        out << "],";

        out << "\"per_query_mean_ms\":[";
        for (std::size_t qi = 0U; qi < queries.size(); ++qi) {
            if (qi > 0U) {
                out << ",";
            }
            out << (per_query_sum_ms[qi] / static_cast<double>(request.measured_trials));
        }
        out << "]";

        if (request.include_predictions) {
            out << ",\"predictions\":[";
            for (std::size_t qi = 0U; qi < last_trial_results.size(); ++qi) {
                if (qi > 0U) {
                    out << ",";
                }
                const auto& r = last_trial_results[qi];
                const double q_mean_ms =
                    per_query_sum_ms[qi] / static_cast<double>(request.measured_trials);
                out << "{"
                    << "\"query\":" << json::quote(r.query_utf8) << ","
                    << "\"normalized_query\":" << json::quote(r.normalized_query_utf8) << ","
                    << "\"mean_elapsed_ms\":" << q_mean_ms << ","
                    << "\"states_visited\":" << r.states_visited << ","
                    << "\"transitions_evaluated\":" << r.transitions_evaluated << ","
                    << "\"branches_pruned\":" << r.branches_pruned << ","
                    << "\"candidates\":";
                write_candidates(out, r);
                out << "}";
            }
            out << "]";
        }

        out << "}\n";
        return 0;
    } catch (const std::invalid_argument& exc) {
        err << json::format_error("INVALID_INPUT", exc.what()) << "\n";
        return 1;
    } catch (const std::runtime_error& exc) {
        err << json::format_error("BENCHMARK_IO_ERROR", exc.what()) << "\n";
        return 1;
    }
}

}  // namespace asb