#include "asb/cli.hpp"

#include <algorithm>
#include <cerrno>
#include <cstdlib>
#include <iomanip>
#include <limits>
#include <memory>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "asb/benchmark_runner.hpp"
#include "asb/dictionary_loader.hpp"
#include "asb/edit_distance.hpp"
#include "asb/json_utils.hpp"
#include "asb/text_normalizer.hpp"
#include "asb/types.hpp"
#include "asb/utf8_arabic.hpp"
#include "bk_tree/bk_tree_index.hpp"
#include "symspell/symspell_index.hpp"
#include "trie_levenshtein/trie_levenshtein_index.hpp"

namespace asb {
namespace {

void print_usage(std::ostream& out) {
    out << "ArabicSpellBench C++17 Engine CLI (v" << ASB_ENGINE_VERSION << " - " << ASB_ENGINE_PHASE << ")\n"
        << "Usage:\n"
        << "  arabic_spell_bench_cli --health\n"
        << "  arabic_spell_bench_cli --version\n"
        << "  arabic_spell_bench_cli --normalize [--text <utf8>] [normalization options]\n"
        << "  arabic_spell_bench_cli --distance [--source <utf8>] [--target <utf8>] [--metric <m>] [--max-distance <N>]\n"
        << "  arabic_spell_bench_cli --run --algorithm <bk_tree|symspell|trie_levenshtein> --dictionary <path> --query <utf8> [options]\n"
        << "    Run Options:\n"
        << "      --algorithm <bk_tree|symspell|trie_levenshtein>  (default: bk_tree)\n"
        << "      --dictionary <path>                              (.jsonl, .csv, .tsv, .txt)\n"
        << "      --query <utf8>                                   (repeatable for batch queries)\n"
        << "      --max-distance <N>                               (default: 2)\n"
        << "      --prefix-length <N>                              (SymSpell prefix length, default: 7)\n"
        << "      --metric <levenshtein|damerau_levenshtein>       (default: levenshtein)\n"
        << "      --top-k <N>                                      (default: 5)\n"
        << "      --normalize-query / --no-normalize-query         (default: true)\n"
        << "      --unicode-norm <NFC|NFKC|NFD|NFKD|none>          (default: NFC)\n"
        << "      --normalize-alif / --no-normalize-alif           (default: false)\n"
        << "      --normalize-alif-maqsura / --no-normalize-alif-maqsura (default: false)\n"
        << "      --normalize-ta-marbuta / --no-normalize-ta-marbuta     (default: false)\n"
        << "      --strip-diacritics / --no-strip-diacritics             (default: false)\n"
        << "      --strip-tatweel / --no-strip-tatweel                   (default: true)\n"
        << "      --normalize-whitespace / --no-normalize-whitespace     (default: true)\n"
        << "  arabic_spell_bench_cli --benchmark --algorithm <alg> --dictionary <path> --queries-file <path> [options]\n"
        << "    Benchmark Options:\n"
        << "      --warmup-runs <N>                                (default: 2)\n"
        << "      --measured-trials <N>                            (default: 5)\n"
        << "      --include-predictions / --no-include-predictions (default: true)\n"
        << "  arabic_spell_bench_cli --help\n";
}

bool parse_unicode_form(const std::string& raw, UnicodeNormalizationForm& out_form) {
    if (raw == "none" || raw == "NONE" || raw == "null") {
        out_form = UnicodeNormalizationForm::None;
        return true;
    }
    if (raw == "NFC" || raw == "nfc") {
        out_form = UnicodeNormalizationForm::NFC;
        return true;
    }
    if (raw == "NFKC" || raw == "nfkc") {
        out_form = UnicodeNormalizationForm::NFKC;
        return true;
    }
    if (raw == "NFD" || raw == "nfd") {
        out_form = UnicodeNormalizationForm::NFD;
        return true;
    }
    if (raw == "NFKD" || raw == "nfkd") {
        out_form = UnicodeNormalizationForm::NFKD;
        return true;
    }
    return false;
}

bool parse_bool_literal(const std::string& raw, bool& out_value) {
    if (raw == "true" || raw == "1" || raw == "yes") {
        out_value = true;
        return true;
    }
    if (raw == "false" || raw == "0" || raw == "no") {
        out_value = false;
        return true;
    }
    return false;
}

bool parse_uint32_strict(const std::string& raw, std::uint32_t& out_value) {
    if (raw.empty() || raw[0] == '-' || raw[0] == '+') {
        return false;
    }
    errno = 0;
    char* end_ptr = nullptr;
    const unsigned long parsed = std::strtoul(raw.c_str(), &end_ptr, 10);
    if (errno == ERANGE || end_ptr == raw.c_str() || *end_ptr != '\0') {
        return false;
    }
    if (parsed > std::numeric_limits<std::uint32_t>::max()) {
        return false;
    }
    out_value = static_cast<std::uint32_t>(parsed);
    return true;
}

bool match_bool_flag(
    const std::string& arg,
    const std::string& positive_flag,
    const std::string& negative_flag,
    bool& target_field,
    bool& matched_valid) {
    matched_valid = true;
    if (arg == positive_flag) {
        target_field = true;
        return true;
    }
    if (arg == negative_flag) {
        target_field = false;
        return true;
    }
    const std::string prefix = positive_flag + "=";
    if (arg.rfind(prefix, 0) == 0) {
        bool val = false;
        if (parse_bool_literal(arg.substr(prefix.size()), val)) {
            target_field = val;
        } else {
            matched_valid = false;
        }
        return true;
    }
    return false;
}

bool parse_normalization_option(
    int argc,
    const char* const* argv,
    int& idx,
    NormalizationConfig& config,
    bool& handled,
    std::ostream& err) {
    handled = false;
    const std::string arg = argv[idx];

    if (arg == "--unicode-norm") {
        handled = true;
        if (idx + 1 >= argc || !parse_unicode_form(argv[idx + 1], config.unicode_normalization)) {
            err << json::format_error(
                "INVALID_ARGUMENT",
                "--unicode-norm must be one of: NFC, NFKC, NFD, NFKD, none.")
                << "\n";
            return false;
        }
        ++idx;
        return true;
    }
    if (arg.rfind("--unicode-norm=", 0) == 0) {
        handled = true;
        if (!parse_unicode_form(arg.substr(15), config.unicode_normalization)) {
            err << json::format_error(
                "INVALID_ARGUMENT",
                "--unicode-norm must be one of: NFC, NFKC, NFD, NFKD, none.")
                << "\n";
            return false;
        }
        return true;
    }

    bool valid_bool = true;
    if (match_bool_flag(arg, "--normalize-alif", "--no-normalize-alif", config.normalize_alif, valid_bool) ||
        match_bool_flag(arg, "--normalize-alif-maqsura", "--no-normalize-alif-maqsura", config.normalize_alif_maqsura, valid_bool) ||
        match_bool_flag(arg, "--normalize-ta-marbuta", "--no-normalize-ta-marbuta", config.normalize_ta_marbuta, valid_bool) ||
        match_bool_flag(arg, "--strip-diacritics", "--no-strip-diacritics", config.strip_diacritics, valid_bool) ||
        match_bool_flag(arg, "--strip-tatweel", "--no-strip-tatweel", config.strip_tatweel, valid_bool) ||
        match_bool_flag(arg, "--normalize-whitespace", "--no-normalize-whitespace", config.normalize_whitespace, valid_bool)) {
        handled = true;
        if (!valid_bool) {
            err << json::format_error(
                "INVALID_ARGUMENT",
                "Boolean flag expects true/false or 1/0: " + arg)
                << "\n";
            return false;
        }
        return true;
    }

    return true;
}

bool parse_metric_value(const std::string& val, DistanceMetric& out_metric) {
    if (val == "levenshtein") {
        out_metric = DistanceMetric::Levenshtein;
        return true;
    }
    if (val == "damerau_levenshtein") {
        out_metric = DistanceMetric::DamerauLevenshtein;
        return true;
    }
    return false;
}

double compute_similarity_score(
    const std::string& norm_query_utf8,
    const std::string& norm_term_utf8,
    std::uint32_t edit_distance) {
    const std::size_t q_len = utf8_codepoint_length(norm_query_utf8);
    const std::size_t t_len = utf8_codepoint_length(norm_term_utf8);
    const std::size_t max_len = std::max(q_len, t_len);
    if (max_len == 0U) {
        return 1.0;
    }
    const double raw = 1.0 - (static_cast<double>(edit_distance) / static_cast<double>(max_len));
    return std::max(0.0, raw);
}

void write_candidates_json(std::ostream& out, const SearchResult& result) {
    out << "[";
    for (std::size_t i = 0U; i < result.candidates.size(); ++i) {
        if (i > 0U) {
            out << ",";
        }
        const auto& cand = result.candidates[i];
        const double sim = compute_similarity_score(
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

std::string build_compiler_info() {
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

std::string build_optimization_flags() {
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

int handle_health(std::ostream& out) {
    out << "{"
        << "\"status\":\"ok\","
        << "\"engine\":" << json::quote(ASB_ENGINE_NAME) << ","
        << "\"version\":" << json::quote(ASB_ENGINE_VERSION) << ","
        << "\"cpp_standard\":" << __cplusplus << ","
        << "\"compiler\":" << json::quote(build_compiler_info()) << ","
        << "\"optimization_flags\":" << json::quote(build_optimization_flags()) << ","
        << "\"phase\":" << json::quote(ASB_ENGINE_PHASE) << ","
        << "\"algorithms_implemented\":true,"
        << "\"implemented_algorithms\":[\"bk_tree\",\"symspell\",\"trie_levenshtein\"],"
        << "\"algorithms\":{"
        << "\"bk_tree\":true,"
        << "\"symspell\":true,"
        << "\"trie_levenshtein\":true"
        << "},"
        << "\"capabilities\":{"
        << "\"utf8_codepoint_codec\":true,"
        << "\"arabic_normalization\":true,"
        << "\"levenshtein_distance\":true,"
        << "\"damerau_levenshtein_distance\":true,"
        << "\"damerau_levenshtein_variant\":\"unrestricted_lowrance_wagner\","
        << "\"candidate_ranking\":true,"
        << "\"core_index_interface\":true,"
        << "\"bk_tree_search\":true,"
        << "\"symspell_search\":true,"
        << "\"trie_levenshtein_search\":true,"
        << "\"benchmark_mode\":true"
        << "}"
        << "}\n";
    return 0;
}

int handle_version(std::ostream& out) {
    out << "{"
        << "\"engine\":" << json::quote(ASB_ENGINE_NAME) << ","
        << "\"version\":" << json::quote(ASB_ENGINE_VERSION) << ","
        << "\"cpp_standard\":" << __cplusplus << ","
        << "\"compiler\":" << json::quote(build_compiler_info()) << ","
        << "\"optimization_flags\":" << json::quote(build_optimization_flags()) << ","
        << "\"phase\":" << json::quote(ASB_ENGINE_PHASE) << ","
        << "\"algorithms_implemented\":true,"
        << "\"algorithms\":{"
        << "\"bk_tree\":true,"
        << "\"symspell\":true,"
        << "\"trie_levenshtein\":true"
        << "}"
        << "}\n";
    return 0;
}

int handle_normalize(
    int argc,
    const char* const* argv,
    std::ostream& out,
    std::ostream& err) {
    NormalizationConfig config{};
    bool has_text = false;
    std::string text;

    for (int i = 2; i < argc; ++i) {
        const std::string arg = argv[i];

        if (arg == "--text") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--text requires a value.") << "\n";
                return 1;
            }
            text = argv[++i];
            has_text = true;
            continue;
        }
        if (arg.rfind("--text=", 0) == 0) {
            text = arg.substr(7);
            has_text = true;
            continue;
        }

        bool norm_handled = false;
        if (!parse_normalization_option(argc, argv, i, config, norm_handled, err)) {
            return 1;
        }
        if (norm_handled) {
            continue;
        }

        if (!arg.empty() && arg[0] != '-' && !has_text) {
            text = arg;
            has_text = true;
            continue;
        }

        err << json::format_error("UNKNOWN_OPTION", "Unrecognized option for --normalize: " + arg)
            << "\n";
        return 1;
    }

    if (!has_text) {
        err << json::format_error(
            "MISSING_ARGUMENT",
            "--normalize requires --text <utf8> or a positional text argument.")
            << "\n";
        return 1;
    }

    try {
        const TextNormalizer normalizer(config);
        const NormalizedText res = normalizer.normalize_detailed(text);

        out << "{"
            << "\"original\":" << json::quote(res.original_utf8) << ","
            << "\"normalized\":" << json::quote(res.normalized_utf8) << ","
            << "\"original_codepoint_length\":" << res.original_codepoint_length << ","
            << "\"normalized_codepoint_length\":" << res.normalized_codepoint_length << ","
            << "\"contains_arabic\":" << json::boolean(res.contains_arabic) << ","
            << "\"config\":{"
            << "\"unicode_normalization\":" << json::quote(to_string(config.unicode_normalization)) << ","
            << "\"normalize_alif\":" << json::boolean(config.normalize_alif) << ","
            << "\"normalize_alif_maqsura\":" << json::boolean(config.normalize_alif_maqsura) << ","
            << "\"normalize_ta_marbuta\":" << json::boolean(config.normalize_ta_marbuta) << ","
            << "\"strip_diacritics\":" << json::boolean(config.strip_diacritics) << ","
            << "\"strip_tatweel\":" << json::boolean(config.strip_tatweel) << ","
            << "\"normalize_whitespace\":" << json::boolean(config.normalize_whitespace)
            << "}"
            << "}\n";
        return 0;
    } catch (const std::invalid_argument& exc) {
        err << json::format_error("INVALID_UTF8", exc.what()) << "\n";
        return 1;
    }
}

int handle_distance(
    int argc,
    const char* const* argv,
    std::ostream& out,
    std::ostream& err) {
    bool has_source = false;
    bool has_target = false;
    std::string source;
    std::string target;
    DistanceMetric metric = DistanceMetric::Levenshtein;
    std::optional<std::uint32_t> max_distance = std::nullopt;

    for (int i = 2; i < argc; ++i) {
        const std::string arg = argv[i];

        if (arg == "--source") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--source requires a value.") << "\n";
                return 1;
            }
            source = argv[++i];
            has_source = true;
            continue;
        }
        if (arg.rfind("--source=", 0) == 0) {
            source = arg.substr(9);
            has_source = true;
            continue;
        }

        if (arg == "--target") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--target requires a value.") << "\n";
                return 1;
            }
            target = argv[++i];
            has_target = true;
            continue;
        }
        if (arg.rfind("--target=", 0) == 0) {
            target = arg.substr(9);
            has_target = true;
            continue;
        }

        if (arg == "--metric") {
            if (i + 1 >= argc || !parse_metric_value(argv[i + 1], metric)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--metric must be 'levenshtein' or 'damerau_levenshtein'.")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--metric=", 0) == 0) {
            if (!parse_metric_value(arg.substr(9), metric)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--metric must be 'levenshtein' or 'damerau_levenshtein'.")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--max-distance") {
            std::uint32_t parsed = 0;
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], parsed)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--max-distance requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            max_distance = parsed;
            ++i;
            continue;
        }
        if (arg.rfind("--max-distance=", 0) == 0) {
            std::uint32_t parsed = 0;
            if (!parse_uint32_strict(arg.substr(15), parsed)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--max-distance requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            max_distance = parsed;
            continue;
        }

        if (!arg.empty() && arg[0] != '-') {
            if (!has_source) {
                source = arg;
                has_source = true;
                continue;
            }
            if (!has_target) {
                target = arg;
                has_target = true;
                continue;
            }
        }

        err << json::format_error("UNKNOWN_OPTION", "Unrecognized option for --distance: " + arg)
            << "\n";
        return 1;
    }

    if (!has_source || !has_target) {
        err << json::format_error(
            "MISSING_ARGUMENT",
            "--distance requires both --source and --target (or two positional strings).")
            << "\n";
        return 1;
    }

    try {
        const std::u32string src_cp = utf8_to_u32(source);
        const std::u32string dst_cp = utf8_to_u32(target);
        const std::optional<std::uint32_t> dist =
            compute_edit_distance(src_cp, dst_cp, metric, max_distance);

        const char* variant = (metric == DistanceMetric::Levenshtein)
            ? "standard_dp"
            : "unrestricted_lowrance_wagner";

        out << "{"
            << "\"source\":" << json::quote(source) << ","
            << "\"target\":" << json::quote(target) << ","
            << "\"source_codepoints\":" << src_cp.size() << ","
            << "\"target_codepoints\":" << dst_cp.size() << ","
            << "\"metric\":" << json::quote(to_string(metric)) << ","
            << "\"variant\":" << json::quote(variant) << ",";

        if (dist.has_value()) {
            out << "\"distance\":" << *dist << ","
                << "\"within_max_distance\":true,";
        } else {
            out << "\"distance\":null,"
                << "\"within_max_distance\":false,";
        }

        if (max_distance.has_value()) {
            out << "\"max_distance\":" << *max_distance;
        } else {
            out << "\"max_distance\":null";
        }
        out << "}\n";
        return 0;
    } catch (const std::invalid_argument& exc) {
        err << json::format_error("INVALID_UTF8", exc.what()) << "\n";
        return 1;
    }
}

int handle_run(
    int argc,
    const char* const* argv,
    std::ostream& out,
    std::ostream& err) {
    std::string algorithm = "bk_tree";
    std::string dictionary_path;
    std::vector<std::string> queries;
    std::uint32_t max_distance = 2U;
    std::uint32_t prefix_length = static_cast<std::uint32_t>(
        algorithms::SymSpellIndex::kDefaultPrefixLength);
    std::uint32_t top_k = 5U;
    DistanceMetric metric = DistanceMetric::Levenshtein;
    bool normalize_query = true;
    NormalizationConfig normalization{};

    for (int i = 2; i < argc; ++i) {
        const std::string arg = argv[i];

        if (arg == "--algorithm") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--algorithm requires a value.") << "\n";
                return 1;
            }
            algorithm = argv[++i];
            continue;
        }
        if (arg.rfind("--algorithm=", 0) == 0) {
            algorithm = arg.substr(12);
            continue;
        }

        if (arg == "--dictionary") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--dictionary requires a file path.") << "\n";
                return 1;
            }
            dictionary_path = argv[++i];
            continue;
        }
        if (arg.rfind("--dictionary=", 0) == 0) {
            dictionary_path = arg.substr(13);
            continue;
        }

        if (arg == "--query") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--query requires a string value.") << "\n";
                return 1;
            }
            queries.emplace_back(argv[++i]);
            continue;
        }
        if (arg.rfind("--query=", 0) == 0) {
            queries.emplace_back(arg.substr(8));
            continue;
        }

        if (arg == "--max-distance") {
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], max_distance)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--max-distance requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--max-distance=", 0) == 0) {
            if (!parse_uint32_strict(arg.substr(15), max_distance)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--max-distance requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--prefix-length") {
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], prefix_length) ||
                prefix_length == 0U) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--prefix-length requires a positive integer (>= 1).")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--prefix-length=", 0) == 0) {
            if (!parse_uint32_strict(arg.substr(16), prefix_length) ||
                prefix_length == 0U) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--prefix-length requires a positive integer (>= 1).")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--top-k") {
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], top_k)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--top-k requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--top-k=", 0) == 0) {
            if (!parse_uint32_strict(arg.substr(8), top_k)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--top-k requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--metric") {
            if (i + 1 >= argc || !parse_metric_value(argv[i + 1], metric)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--metric must be 'levenshtein' or 'damerau_levenshtein'.")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--metric=", 0) == 0) {
            if (!parse_metric_value(arg.substr(9), metric)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--metric must be 'levenshtein' or 'damerau_levenshtein'.")
                    << "\n";
                return 1;
            }
            continue;
        }

        bool valid_bool = true;
        if (match_bool_flag(arg, "--normalize-query", "--no-normalize-query", normalize_query, valid_bool)) {
            if (!valid_bool) {
                err << json::format_error("INVALID_ARGUMENT", "Invalid boolean flag: " + arg) << "\n";
                return 1;
            }
            continue;
        }

        bool norm_handled = false;
        if (!parse_normalization_option(argc, argv, i, normalization, norm_handled, err)) {
            return 1;
        }
        if (norm_handled) {
            continue;
        }

        err << json::format_error("UNKNOWN_OPTION", "Unrecognized option for --run: " + arg) << "\n";
        return 1;
    }

    if (algorithm != "bk_tree" && algorithm != "symspell" && algorithm != "trie_levenshtein") {
        err << json::format_error(
            "INVALID_ARGUMENT",
            "Unknown algorithm '" + algorithm +
                "'. Supported algorithms: bk_tree, symspell, trie_levenshtein.")
            << "\n";
        return 1;
    }

    if (algorithm == "symspell" && !algorithms::SymSpellIndex::is_metric_supported(metric)) {
        err << json::format_error(
            "UNSUPPORTED_METRIC",
            "SymSpell supports only 'levenshtein' distance; "
            "'damerau_levenshtein' is rejected because symmetric-delete candidate generation "
            "does not guarantee completeness for unrestricted transpositions.")
            << "\n";
        return 1;
    }

    if (algorithm == "trie_levenshtein" &&
        !algorithms::TrieLevenshteinIndex::is_metric_supported(metric)) {
        err << json::format_error(
            "UNSUPPORTED_METRIC",
            "Trie + Levenshtein Automaton supports only 'levenshtein' distance; "
            "'damerau_levenshtein' is rejected because standard Levenshtein automaton "
            "transitions do not model transpositions.")
            << "\n";
        return 1;
    }

    if (dictionary_path.empty()) {
        err << json::format_error(
            "MISSING_ARGUMENT",
            "--run requires --dictionary <path>.")
            << "\n";
        return 1;
    }
    if (queries.empty()) {
        err << json::format_error(
            "MISSING_ARGUMENT",
            "--run requires at least one --query <utf8>.")
            << "\n";
        return 1;
    }

    try {
        const DictionaryLoadReport loaded = load_dictionary_file(dictionary_path);
        std::unique_ptr<ISpellCorrectionIndex> index;
        if (algorithm == "symspell") {
            auto sym = std::make_unique<algorithms::SymSpellIndex>(
                static_cast<std::size_t>(prefix_length));
            sym->build(
                loaded.entries,
                max_distance,
                metric,
                normalization,
                static_cast<std::size_t>(prefix_length));
            index = std::move(sym);
        } else if (algorithm == "trie_levenshtein") {
            auto trie = std::make_unique<algorithms::TrieLevenshteinIndex>();
            trie->build(loaded.entries, max_distance, metric, normalization);
            index = std::move(trie);
        } else {
            auto bk = std::make_unique<algorithms::BkTreeIndex>();
            bk->build(loaded.entries, max_distance, metric, normalization);
            index = std::move(bk);
        }

        const IndexStatistics stats = index->statistics();

        SearchOptions search_opts;
        search_opts.max_edit_distance = max_distance;
        search_opts.metric = metric;
        search_opts.top_k = top_k;
        search_opts.normalize_query = normalize_query;
        search_opts.normalization = normalization;

        std::vector<SearchResult> results;
        results.reserve(queries.size());
        for (const auto& q : queries) {
            results.push_back(index->search(q, search_opts));
        }

        const auto& first = results.front();
        double total_query_us = 0.0;
        for (const auto& r : results) {
            total_query_us += r.elapsed_microseconds;
        }

        out << std::fixed << std::setprecision(4)
            << "{"
            << "\"status\":\"ok\","
            << "\"algorithm\":" << json::quote(algorithm) << ","
            << "\"metric\":" << json::quote(to_string(metric)) << ","
            << "\"query\":" << json::quote(first.query_utf8) << ","
            << "\"normalized_query\":" << json::quote(first.normalized_query_utf8) << ","
            << "\"max_edit_distance\":" << max_distance << ",";
        if (algorithm == "symspell") {
            out << "\"prefix_length\":" << stats.prefix_length << ",";
        }
        out << "\"top_k\":" << top_k << ","
            << "\"elapsed_microseconds\":" << total_query_us << ","
            << "\"candidates\":";
        write_candidates_json(out, first);

        out << ",\"results\":[";
        for (std::size_t i = 0U; i < results.size(); ++i) {
            if (i > 0U) {
                out << ",";
            }
            const auto& r = results[i];
            out << "{"
                << "\"query\":" << json::quote(r.query_utf8) << ","
                << "\"normalized_query\":" << json::quote(r.normalized_query_utf8) << ","
                << "\"elapsed_microseconds\":" << std::fixed << std::setprecision(4)
                << r.elapsed_microseconds << ","
                << "\"states_visited\":" << r.states_visited << ","
                << "\"transitions_evaluated\":" << r.transitions_evaluated << ","
                << "\"branches_pruned\":" << r.branches_pruned << ","
                << "\"candidates\":";
            write_candidates_json(out, r);
            out << "}";
        }
        out << "]";

        out << ",\"index_statistics\":{"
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
            << "\"build_duration_ms\":" << std::fixed << std::setprecision(4)
            << stats.build_duration_ms << ","
            << "\"has_frequency_data\":" << json::boolean(stats.has_frequency_data) << ","
            << "\"is_built\":" << json::boolean(stats.is_built)
            << "}"
            << "}\n";
        return 0;
    } catch (const std::invalid_argument& exc) {
        err << json::format_error("INVALID_INPUT", exc.what()) << "\n";
        return 1;
    } catch (const std::runtime_error& exc) {
        err << json::format_error("DICTIONARY_LOAD_ERROR", exc.what()) << "\n";
        return 1;
    }
}

int handle_benchmark(
    int argc,
    const char* const* argv,
    std::ostream& out,
    std::ostream& err) {
    std::string algorithm = "bk_tree";
    CppBenchmarkRequest req{};
    req.prefix_length = static_cast<std::uint32_t>(
        algorithms::SymSpellIndex::kDefaultPrefixLength);

    for (int i = 2; i < argc; ++i) {
        const std::string arg = argv[i];

        if (arg == "--algorithm") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--algorithm requires a value.") << "\n";
                return 1;
            }
            algorithm = argv[++i];
            continue;
        }
        if (arg.rfind("--algorithm=", 0) == 0) {
            algorithm = arg.substr(12);
            continue;
        }

        if (arg == "--dictionary") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--dictionary requires a file path.") << "\n";
                return 1;
            }
            req.dictionary_path = argv[++i];
            continue;
        }
        if (arg.rfind("--dictionary=", 0) == 0) {
            req.dictionary_path = arg.substr(13);
            continue;
        }

        if (arg == "--queries-file") {
            if (i + 1 >= argc) {
                err << json::format_error("MISSING_ARGUMENT", "--queries-file requires a file path.") << "\n";
                return 1;
            }
            req.queries_file = argv[++i];
            continue;
        }
        if (arg.rfind("--queries-file=", 0) == 0) {
            req.queries_file = arg.substr(15);
            continue;
        }

        if (arg == "--max-distance") {
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], req.max_edit_distance)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--max-distance requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--max-distance=", 0) == 0) {
            if (!parse_uint32_strict(arg.substr(15), req.max_edit_distance)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--max-distance requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--prefix-length") {
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], req.prefix_length) ||
                req.prefix_length == 0U) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--prefix-length requires a positive integer (>= 1).")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--prefix-length=", 0) == 0) {
            if (!parse_uint32_strict(arg.substr(16), req.prefix_length) ||
                req.prefix_length == 0U) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--prefix-length requires a positive integer (>= 1).")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--top-k") {
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], req.top_k)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--top-k requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--top-k=", 0) == 0) {
            if (!parse_uint32_strict(arg.substr(8), req.top_k)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--top-k requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--warmup-runs") {
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], req.warmup_runs)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--warmup-runs requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--warmup-runs=", 0) == 0) {
            if (!parse_uint32_strict(arg.substr(14), req.warmup_runs)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--warmup-runs requires a non-negative integer.")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--measured-trials") {
            if (i + 1 >= argc || !parse_uint32_strict(argv[i + 1], req.measured_trials) ||
                req.measured_trials == 0U) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--measured-trials requires a positive integer (>= 1).")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--measured-trials=", 0) == 0) {
            if (!parse_uint32_strict(arg.substr(18), req.measured_trials) ||
                req.measured_trials == 0U) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--measured-trials requires a positive integer (>= 1).")
                    << "\n";
                return 1;
            }
            continue;
        }

        if (arg == "--metric") {
            if (i + 1 >= argc || !parse_metric_value(argv[i + 1], req.metric)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--metric must be 'levenshtein' or 'damerau_levenshtein'.")
                    << "\n";
                return 1;
            }
            ++i;
            continue;
        }
        if (arg.rfind("--metric=", 0) == 0) {
            if (!parse_metric_value(arg.substr(9), req.metric)) {
                err << json::format_error(
                    "INVALID_ARGUMENT",
                    "--metric must be 'levenshtein' or 'damerau_levenshtein'.")
                    << "\n";
                return 1;
            }
            continue;
        }

        bool valid_bool = true;
        if (match_bool_flag(arg, "--normalize-query", "--no-normalize-query", req.normalize_query, valid_bool) ||
            match_bool_flag(arg, "--include-predictions", "--no-include-predictions", req.include_predictions, valid_bool)) {
            if (!valid_bool) {
                err << json::format_error("INVALID_ARGUMENT", "Invalid boolean flag: " + arg) << "\n";
                return 1;
            }
            continue;
        }

        bool norm_handled = false;
        if (!parse_normalization_option(argc, argv, i, req.normalization, norm_handled, err)) {
            return 1;
        }
        if (norm_handled) {
            continue;
        }

        err << json::format_error("UNKNOWN_OPTION", "Unrecognized option for --benchmark: " + arg)
            << "\n";
        return 1;
    }

    if (algorithm == "bk_tree") {
        req.algorithm = AlgorithmType::BkTree;
    } else if (algorithm == "symspell") {
        req.algorithm = AlgorithmType::SymSpell;
    } else if (algorithm == "trie_levenshtein") {
        req.algorithm = AlgorithmType::TrieLevenshtein;
    } else {
        err << json::format_error(
            "INVALID_ARGUMENT",
            "Unknown algorithm '" + algorithm +
                "'. Supported algorithms: bk_tree, symspell, trie_levenshtein.")
            << "\n";
        return 1;
    }

    if (req.dictionary_path.empty()) {
        err << json::format_error(
            "MISSING_ARGUMENT",
            "--benchmark requires --dictionary <path>.")
            << "\n";
        return 1;
    }
    if (req.queries_file.empty()) {
        err << json::format_error(
            "MISSING_ARGUMENT",
            "--benchmark requires --queries-file <path>.")
            << "\n";
        return 1;
    }

    return execute_cpp_benchmark(req, out, err);
}

}  // namespace

int run_cli(int argc, const char* const* argv, std::ostream& out, std::ostream& err) {
    if (argc <= 1) {
        print_usage(out);
        return 0;
    }

    const std::string cmd = argv[1];

    if (cmd == "--health") {
        return handle_health(out);
    }
    if (cmd == "--version") {
        return handle_version(out);
    }
    if (cmd == "--normalize") {
        return handle_normalize(argc, argv, out, err);
    }
    if (cmd == "--distance") {
        return handle_distance(argc, argv, out, err);
    }
    if (cmd == "--run") {
        return handle_run(argc, argv, out, err);
    }
    if (cmd == "--benchmark") {
        return handle_benchmark(argc, argv, out, err);
    }
    if (cmd == "--help" || cmd == "-h") {
        print_usage(out);
        return 0;
    }

    err << json::format_error("UNKNOWN_COMMAND", "Unknown CLI command: " + cmd) << "\n";
    return 1;
}

}  // namespace asb
