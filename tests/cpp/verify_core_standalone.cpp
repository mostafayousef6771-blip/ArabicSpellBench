#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <unordered_set>
#include <vector>

#include "asb/candidate_ranking.hpp"
#include "asb/cli.hpp"
#include "asb/dictionary_loader.hpp"
#include "asb/edit_distance.hpp"
#include "asb/spell_index_interface.hpp"
#include "asb/text_normalizer.hpp"
#include "asb/utf8_arabic.hpp"
#include "bk_tree/bk_tree_index.hpp"
#include "symspell/symspell_index.hpp"
#include "trie_levenshtein/trie_levenshtein_index.hpp"

namespace {

int g_passed = 0;
int g_failed = 0;

void require(bool cond, const std::string& name, const std::string& detail = "") {
    if (cond) {
        ++g_passed;
    } else {
        ++g_failed;
        std::cerr << "[FAIL] " << name;
        if (!detail.empty()) {
            std::cerr << ": " << detail;
        }
        std::cerr << "\n";
    }
}

template <typename Fn>
void require_throws_invalid_arg(Fn&& fn, const std::string& name) {
    try {
        fn();
        require(false, name, "Expected std::invalid_argument but no exception thrown");
    } catch (const std::invalid_argument&) {
        require(true, name);
    }
}

template <typename Fn>
void require_throws_logic_error(Fn&& fn, const std::string& name) {
    try {
        fn();
        require(false, name, "Expected std::logic_error but no exception thrown");
    } catch (const std::logic_error&) {
        require(true, name);
    }
}

std::vector<asb::Candidate> brute_force_oracle(
    const std::vector<asb::DictionaryEntry>& dict,
    const std::string& query_utf8,
    const asb::SearchOptions& options,
    const asb::NormalizationConfig& index_norm) {
    const asb::TextNormalizer idx_norm(index_norm);
    const asb::TextNormalizer q_norm(options.normalization);

    const std::u32string q_u32 = options.normalize_query
        ? q_norm.normalize_codepoints(asb::utf8_to_u32(query_utf8))
        : asb::utf8_to_u32(query_utf8);
    if (q_u32.empty()) {
        return {};
    }

    std::vector<asb::DictionaryEntry> dedup;
    for (const auto& entry : dict) {
        const auto raw_u32 = asb::utf8_to_u32(entry.term_utf8);
        if (raw_u32.empty() || idx_norm.normalize_codepoints(raw_u32).empty()) {
            continue;
        }
        bool found = false;
        for (auto& existing : dedup) {
            if (existing.term_utf8 == entry.term_utf8) {
                found = true;
                if (entry.frequency.has_value() &&
                    (!existing.frequency.has_value() ||
                     *entry.frequency > *existing.frequency)) {
                    existing.frequency = entry.frequency;
                }
                break;
            }
        }
        if (!found) {
            dedup.push_back(entry);
        }
    }

    std::vector<asb::Candidate> matches;
    for (const auto& entry : dedup) {
        const std::u32string norm_u32 =
            idx_norm.normalize_codepoints(asb::utf8_to_u32(entry.term_utf8));
        const auto dist = asb::compute_edit_distance(
            norm_u32, q_u32, options.metric, options.max_edit_distance);
        if (dist.has_value()) {
            matches.push_back(asb::Candidate{
                entry.term_utf8,
                asb::u32_to_utf8(norm_u32),
                *dist,
                entry.frequency,
            });
        }
    }
    asb::rank_candidates(matches, options.top_k);
    return matches;
}

void test_utf8_and_arabic() {
    const std::string arabic = u8"العَرَبِيَّة";
    const std::u32string cps = asb::utf8_to_u32(arabic);
    require(asb::u32_to_utf8(cps) == arabic, "utf8_roundtrip_arabic");
    require(asb::is_arabic_codepoint(cps.front()), "is_arabic_codepoint");
    require(asb::contains_arabic_letters(arabic), "contains_arabic_letters_true");
    require(!asb::contains_arabic_letters("ArabicSpellBench"), "contains_arabic_letters_false");
    require(asb::utf8_to_u32("").empty(), "utf8_empty_string");
    require(asb::utf8_codepoint_length(u8"كتاب") == 4U, "utf8_codepoint_length");

    require_throws_invalid_arg([] { (void)asb::utf8_to_u32("\xFF\xFE"); }, "utf8_bad_lead");
    require_throws_invalid_arg([] { (void)asb::utf8_to_u32("\xD8"); }, "utf8_truncated");
    require_throws_invalid_arg([] { (void)asb::utf8_to_u32("\xC0\xAF"); }, "utf8_overlong");
    require_throws_invalid_arg([] { (void)asb::utf8_to_u32("\xED\xA0\x80"); }, "utf8_surrogate");

    const std::string bom_text = std::string("\xEF\xBB\xBF") + u8"مرحبا";
    require(asb::has_utf8_bom(bom_text) && asb::strip_utf8_bom(bom_text) == u8"مرحبا", "utf8_bom");
}

void test_normalization_and_distances() {
    asb::TextNormalizer def_norm;
    require(def_norm.normalize(u8"  أَحـمَد  إبراهيم  ") == u8"أَحمَد إبراهيم", "norm_default_python_parity");

    asb::NormalizationConfig c_all;
    c_all.normalize_alif = true;
    c_all.normalize_alif_maqsura = true;
    c_all.normalize_ta_marbuta = true;
    c_all.strip_diacritics = true;
    require(asb::normalize_arabic_text(u8"أَحْمَدُ عَلَى المَكْتَبَةِ", c_all) == u8"احمد علي المكتبه", "norm_combined");

    require(asb::levenshtein_distance(u8"كتب", u8"كبت") == 2U, "lev_transposition_2");
    require(asb::damerau_levenshtein_distance(u8"كتب", u8"كبت") == 1U, "dl_transposition_1");
    require(asb::damerau_levenshtein_distance("ca", "abc") == 2U, "dl_unrestricted_lowrance_wagner");
}

void test_bk_tree_full() {
    asb::algorithms::BkTreeIndex tree;
    tree.build({}, 2U, asb::DistanceMetric::Levenshtein);
    require(tree.statistics().is_built && tree.statistics().node_count == 0U, "bktree_empty_dict");

    asb::SearchOptions opts;
    opts.max_edit_distance = 2U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.top_k = 10U;
    require(tree.search(u8"كتاب", opts).candidates.empty(), "bktree_empty_search");

    // Single word + missing frequency preservation
    tree.build({{u8"كتاب", std::nullopt}}, 2U, asb::DistanceMetric::Levenshtein);
    auto single = tree.search(u8"كتااب", opts);
    require(single.candidates.size() == 1U &&
            single.candidates[0].term_utf8 == u8"كتاب" &&
            !single.candidates[0].frequency.has_value() &&
            !tree.statistics().has_frequency_data,
            "bktree_single_no_freq");


    opts.top_k = 0U;
    const auto zero_top_k = tree.search(single.candidates[0].term_utf8, opts);
    require(zero_top_k.candidates.empty() && zero_top_k.states_visited == 0U, "bktree_top_k_zero_no_traversal");
    opts.top_k = 10U;

    // Duplicate surface & normalized variants under Arabic normalization
    asb::NormalizationConfig norm;
    norm.normalize_alif = true;
    norm.strip_diacritics = true;
    norm.normalize_ta_marbuta = true;
    const std::vector<asb::DictionaryEntry> arabic_dict = {
        {u8"أَحْمَد", 100},
        {u8"احمد", 50},
        {u8"أَحْمَد", 250},
        {u8"مدرسة", std::nullopt},
        {u8"مدرسه", 80},
    };
    tree.build(arabic_dict, 2U, asb::DistanceMetric::Levenshtein, norm);
    require(tree.entry_count() == 5U && tree.statistics().unique_normalized_count == 2U,
            "bktree_duplicate_normalized_nodes");

    asb::SearchOptions norm_opts;
    norm_opts.max_edit_distance = 1U;
    norm_opts.normalize_query = true;
    norm_opts.normalization = norm;
    norm_opts.top_k = 10U;
    auto ar_res = tree.search(u8"إحمد", norm_opts);
    require(ar_res.candidates.size() == 2U &&
            ar_res.candidates[0].term_utf8 == u8"أَحْمَد" &&
            ar_res.candidates[0].frequency == std::optional<std::uint64_t>(250) &&
            ar_res.candidates[1].term_utf8 == u8"احمد",
            "bktree_arabic_normalized_lookup_and_ranking");

    // Brute-force oracle parity across both metrics and thresholds 0..3 + pruning proof
    const std::vector<asb::DictionaryEntry> oracle_dict = {
        {u8"كتب", 100},
        {u8"كبت", 90},
        {u8"كتاب", 500},
        {u8"كاتب", 300},
        {u8"مكتوب", 200},
        {u8"مكتبة", 400},
        {u8"مدرسة", 350},
        {u8"جامعة", std::nullopt},
        {u8"تعليم", 220},
        {u8"علم", 180},
        {u8"برمجة", 150},
        {u8"خوارزمية", 75},
        {u8"الجمهورية", 60},
        {u8"Arabic", 120},
        {u8"Algorithm", 140},
        {u8"SpellBench", 60},
    };
    const std::vector<std::string> queries = {
        u8"كبت", u8"كتااب", u8"مكتبه", u8"جامعه", u8"Arabc", u8"غيرموجود",
    };

    bool all_oracle_match = true;
    bool observed_pruning = false;
    for (const auto metric :
         {asb::DistanceMetric::Levenshtein, asb::DistanceMetric::DamerauLevenshtein}) {
        tree.build(oracle_dict, 3U, metric);
        for (std::uint32_t max_d = 0U; max_d <= 3U; ++max_d) {
            for (const auto& q : queries) {
                asb::SearchOptions q_opts;
                q_opts.max_edit_distance = max_d;
                q_opts.metric = metric;
                q_opts.top_k = 5U;

                const auto bk_res = tree.search(q, q_opts);
                if (max_d <= 1U && tree.last_search_nodes_visited() < tree.statistics().node_count) {
                    observed_pruning = true;
                }
                const auto oracle = brute_force_oracle(oracle_dict, q, q_opts, {});
                if (bk_res.candidates.size() != oracle.size()) {
                    all_oracle_match = false;
                } else {
                    for (std::size_t i = 0U; i < oracle.size(); ++i) {
                        if (bk_res.candidates[i].term_utf8 != oracle[i].term_utf8 ||
                            bk_res.candidates[i].edit_distance != oracle[i].edit_distance ||
                            bk_res.candidates[i].frequency != oracle[i].frequency) {
                            all_oracle_match = false;
                        }
                    }
                }
            }
        }
    }
    require(all_oracle_match, "bktree_brute_force_oracle_parity");
    require(observed_pruning, "bktree_triangle_inequality_pruned_nodes");

    // Metric mismatch safety + invalid UTF-8 + clear & rebuild
    tree.build(oracle_dict, 2U, asb::DistanceMetric::Levenshtein);
    asb::SearchOptions mismatched;
    mismatched.metric = asb::DistanceMetric::DamerauLevenshtein;
    require_throws_invalid_arg([&] { (void)tree.search(u8"كتاب", mismatched); }, "bktree_rejects_metric_mismatch");
    require_throws_invalid_arg([&] { (void)tree.search("\xFF", opts); }, "bktree_rejects_invalid_utf8_query");
    require_throws_invalid_arg([&] { (void)tree.insert({"\xFF", 1}); }, "bktree_rejects_invalid_utf8_insert");

    const auto stats_before_clear = tree.statistics();
    require(stats_before_clear.memory_usage_bytes > sizeof(tree) &&
            stats_before_clear.edge_count == stats_before_clear.node_count - 1U &&
            stats_before_clear.tree_depth >= 2U,
            "bktree_stats_and_memory_estimate");

    tree.clear();
    require(tree.entry_count() == 0U && tree.statistics().node_count == 0U && !tree.statistics().is_built,
            "bktree_clear_resets");

    // Upper-bound saturation regression test (UINT32_MAX & overflow boundary)
    {
        const std::vector<asb::DictionaryEntry> overflow_dict = {
            {u8"كتب", 100},
            {u8"قلم", 200},
            {u8"خوارزمية", 300},
        };
        tree.build(overflow_dict, 2U, asb::DistanceMetric::Levenshtein);
        const std::uint32_t max_u32 = std::numeric_limits<std::uint32_t>::max();
        bool overflow_ok = true;
        for (const std::uint32_t k : {max_u32, max_u32 - 2U}) {
            asb::SearchOptions ov_opts;
            ov_opts.max_edit_distance = k;
            ov_opts.metric = asb::DistanceMetric::Levenshtein;
            ov_opts.top_k = 10U;
            const auto ov_res = tree.search(u8"شضطظع", ov_opts);
            if (ov_res.candidates.size() != overflow_dict.size() ||
                tree.last_search_nodes_visited() != tree.statistics().node_count) {
                overflow_ok = false;
            }
        }
        asb::SearchOptions norm_opts;
        norm_opts.max_edit_distance = 1U;
        norm_opts.metric = asb::DistanceMetric::Levenshtein;
        norm_opts.top_k = 10U;
        const auto norm_res = tree.search(u8"قلد", norm_opts);
        if (norm_res.candidates.size() != 1U || norm_res.candidates[0].term_utf8 != u8"قلم") {
            overflow_ok = false;
        }
        require(overflow_ok, "bktree_upper_bound_uint32_saturation");
        tree.clear();
    }

    // Verify all three engines report implemented via ISpellCorrectionIndex
    asb::algorithms::SymSpellIndex sym;
    asb::algorithms::TrieLevenshteinIndex trie;
    require(tree.metadata().implemented && sym.metadata().implemented && trie.metadata().implemented,
            "phase07_algorithm_flags");
}

void test_symspell_full() {
    using asb::algorithms::SymSpellIndex;

    // Delete generation edge cases
    require(SymSpellIndex::generate_deletes_utf8("", 2U, 7U).empty(), "symspell_del_empty");
    const auto s_k0 = SymSpellIndex::generate_deletes_utf8(u8"كتاب", 0U, 7U);
    require(s_k0.size() == 1U && s_k0[0] == u8"كتاب", "symspell_del_k0");

    const auto s_single = SymSpellIndex::generate_deletes_utf8(u8"أ", 1U, 7U);
    const std::unordered_set<std::string> s_single_set(s_single.begin(), s_single.end());
    require(s_single_set.size() == 2U && s_single_set.count(u8"أ") == 1U && s_single_set.count("") == 1U,
            "symspell_del_single_char");

    const auto s_pref = SymSpellIndex::generate_deletes_utf8(u8"الكتاب", 1U, 3U);
    const std::unordered_set<std::string> s_pref_set(s_pref.begin(), s_pref.end());
    require(s_pref_set.size() == 4U && s_pref_set.count(u8"الك") == 1U && s_pref_set.count(u8"لك") == 1U,
            "symspell_del_prefix_trunc");

    const auto s_rep = SymSpellIndex::generate_deletes_utf8(u8"ممم", 2U, 7U);
    const std::unordered_set<std::string> s_rep_set(s_rep.begin(), s_rep.end());
    require(s_rep.size() == s_rep_set.size() && s_rep.size() == 3U, "symspell_del_dedup_repeated");

    const auto s_mixed = SymSpellIndex::generate_deletes_utf8(u8"AكB", 1U, 7U);
    const std::unordered_set<std::string> s_mixed_set(s_mixed.begin(), s_mixed.end());
    require(s_mixed_set.count(u8"AB") == 1U && s_mixed_set.count(u8"Aك") == 1U, "symspell_del_mixed");

    require_throws_invalid_arg([] { (void)SymSpellIndex::generate_deletes_utf8(u8"كتاب", 1U, 0U); },
                               "symspell_del_zero_prefix_throws");
    require_throws_invalid_arg([] { (void)SymSpellIndex::generate_deletes_utf8("\xFF\xFE", 1U, 7U); },
                               "symspell_del_invalid_utf8_throws");

    // Empty and single-entry index without frequency
    SymSpellIndex index(7U);
    index.build({}, 2U, asb::DistanceMetric::Levenshtein);
    auto st_empty = index.statistics();
    require(st_empty.is_built && st_empty.delete_key_count == 0U && st_empty.delete_association_count == 0U,
            "symspell_empty_build");

    asb::SearchOptions opts;
    opts.max_edit_distance = 1U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.top_k = 10U;
    require(index.search(u8"كتاب", opts).candidates.empty(), "symspell_empty_search");

    index.build({{u8"كتاب", std::nullopt}}, 1U, asb::DistanceMetric::Levenshtein);
    auto single_res = index.search(u8"كتااب", opts);
    require(single_res.candidates.size() == 1U &&
            single_res.candidates[0].term_utf8 == u8"كتاب" &&
            !single_res.candidates[0].frequency.has_value() &&
            !index.statistics().has_frequency_data,
            "symspell_single_no_freq");


    opts.top_k = 0U;
    const auto zero_top_k = index.search(single_res.candidates[0].term_utf8, opts);
    require(zero_top_k.candidates.empty() && index.last_search_candidates_evaluated() == 0U, "symspell_top_k_zero_no_candidates");
    opts.top_k = 10U;

    // Duplicate surface & normalized variants under Arabic normalization
    asb::NormalizationConfig norm;
    norm.normalize_alif = true;
    norm.normalize_alif_maqsura = true;
    norm.normalize_ta_marbuta = true;
    norm.strip_diacritics = true;
    const std::vector<asb::DictionaryEntry> arabic_dict = {
        {u8"أَحْمَد", 100},
        {u8"احمد", 50},
        {u8"أَحْمَد", 250},
        {u8"مدرسة", std::nullopt},
        {u8"مدرسه", 80},
        {u8"مستشفى", 140},
    };
    index.build(arabic_dict, 2U, asb::DistanceMetric::Levenshtein, norm, 7U);
    const auto ar_stats = index.statistics();
    require(ar_stats.entry_count == 6U &&
            ar_stats.unique_normalized_count == 3U &&
            ar_stats.delete_key_count > 0U &&
            ar_stats.delete_association_count == ar_stats.generated_delete_variants &&
            ar_stats.max_bucket_size >= 1U &&
            ar_stats.memory_is_estimated &&
            ar_stats.memory_usage_bytes > sizeof(index),
            "symspell_stats_and_arabic_dedup");

    asb::SearchOptions ar_opts;
    ar_opts.max_edit_distance = 1U;
    ar_opts.metric = asb::DistanceMetric::Levenshtein;
    ar_opts.normalize_query = true;
    ar_opts.normalization = norm;
    ar_opts.top_k = 10U;
    const auto ar_res = index.search(u8"إحمد", ar_opts);
    require(ar_res.candidates.size() == 2U &&
            ar_res.candidates[0].term_utf8 == u8"أَحْمَد" &&
            ar_res.candidates[0].frequency == std::optional<std::uint64_t>(250) &&
            ar_res.candidates[1].term_utf8 == u8"احمد",
            "symspell_arabic_norm_ranking");

    // Explicit Damerau-Levenshtein and search-radius > build-radius rejections
    require_throws_invalid_arg([&] {
        index.build(arabic_dict, 2U, asb::DistanceMetric::DamerauLevenshtein);
    }, "symspell_rejects_dl_build");

    asb::SearchOptions dl_opts = ar_opts;
    dl_opts.metric = asb::DistanceMetric::DamerauLevenshtein;
    require_throws_invalid_arg([&] { (void)index.search(u8"احمد", dl_opts); }, "symspell_rejects_dl_search");

    asb::SearchOptions too_wide = ar_opts;
    too_wide.max_edit_distance = 3U;
    require_throws_invalid_arg([&] { (void)index.search(u8"احمد", too_wide); }, "symspell_rejects_excess_radius");
    require_throws_invalid_arg([&] { (void)index.search("\xFF", ar_opts); }, "symspell_rejects_invalid_utf8");

    // Clear and rebuild check
    index.clear();
    require(index.entry_count() == 0U && !index.statistics().is_built && index.statistics().delete_key_count == 0U,
            "symspell_clear_resets");

    // Brute-force Levenshtein oracle parity across multiple dictionaries, edit distances 0..3, and prefix lengths
    const std::vector<asb::DictionaryEntry> oracle_dict = {
        {u8"كتب", 100},
        {u8"كبت", 90},
        {u8"كتاب", 500},
        {u8"كاتب", 300},
        {u8"مكتوب", 200},
        {u8"مكتبة", 400},
        {u8"مدرسة", 350},
        {u8"جامعة", std::nullopt},
        {u8"تعليم", 220},
        {u8"علم", 180},
        {u8"برمجة", 150},
        {u8"خوارزمية", 75},
        {u8"الجمهورية", 60},
        {u8"Arabic", 120},
        {u8"Algorithm", 140},
        {u8"SpellBench", 60},
        {u8"أ", 40},
        {u8"ب", 25},
    };
    const std::vector<std::string> queries = {
        u8"كتاب", u8"كبت", u8"كتااب", u8"مكتبه", u8"جامعه",
        u8"الجمهوريه", u8"ت", u8"Arabc", u8"Algorthm", u8"غيرموجود",
    };

    bool all_oracle_match = true;
    for (const auto& norm_cfg : {asb::NormalizationConfig{}, norm}) {
        for (const std::size_t p_len : {std::size_t(2), std::size_t(4), std::size_t(7), std::size_t(15)}) {
            index.build(oracle_dict, 3U, asb::DistanceMetric::Levenshtein, norm_cfg, p_len);
            for (std::uint32_t k = 0U; k <= 3U; ++k) {
                for (const auto& q : queries) {
                    asb::SearchOptions q_opts;
                    q_opts.max_edit_distance = k;
                    q_opts.metric = asb::DistanceMetric::Levenshtein;
                    q_opts.top_k = 10U;
                    q_opts.normalize_query = true;
                    q_opts.normalization = norm_cfg;

                    const auto sym_res = index.search(q, q_opts);
                    const auto oracle = brute_force_oracle(oracle_dict, q, q_opts, norm_cfg);
                    if (sym_res.candidates.size() != oracle.size()) {
                        all_oracle_match = false;
                        break;
                    }
                    for (std::size_t i = 0U; i < oracle.size(); ++i) {
                        if (sym_res.candidates[i].term_utf8 != oracle[i].term_utf8 ||
                            sym_res.candidates[i].edit_distance != oracle[i].edit_distance ||
                            sym_res.candidates[i].frequency != oracle[i].frequency) {
                            all_oracle_match = false;
                            break;
                        }
                    }
                }
            }
        }
    }
    require(all_oracle_match, "symspell_brute_force_oracle_parity_all_prefixes_and_distances");

    // Overlapping delete buckets & consecutive search deduplication check
    index.build({{u8"مممم", 500}, {u8"ممم", 300}, {u8"سلللم", 120}, {u8"سلم", 400}},
                2U, asb::DistanceMetric::Levenshtein);
    asb::SearchOptions dedup_opts;
    dedup_opts.max_edit_distance = 2U;
    dedup_opts.metric = asb::DistanceMetric::Levenshtein;
    dedup_opts.top_k = 10U;
    const auto d1 = index.search(u8"مممم", dedup_opts);
    const std::size_t eval1 = index.last_search_candidates_evaluated();
    const auto d2 = index.search(u8"سللم", dedup_opts);
    const std::size_t eval2 = index.last_search_candidates_evaluated();
    const auto d3 = index.search(u8"مممم", dedup_opts);
    require(d1.candidates.size() == 2U && eval1 == 2U &&
            d1.candidates[0].term_utf8 == u8"مممم" &&
            d1.candidates[1].term_utf8 == u8"ممم" &&
            d2.candidates.size() == 2U && eval2 == 2U &&
            d3.candidates.size() == 2U &&
            d3.candidates[0].term_utf8 == d1.candidates[0].term_utf8 &&
            d3.candidates[1].term_utf8 == d1.candidates[1].term_utf8,
            "symspell_dedup_overlapping_buckets_and_consecutive");
}

void test_trie_levenshtein_full() {
    using asb::algorithms::LevenshteinAutomaton;
    using asb::algorithms::TrieLevenshteinIndex;

    // Automaton empty query & dead-state transitions
    {
        LevenshteinAutomaton empty_aut(U"", 1U);
        const auto q0 = empty_aut.initial_state();
        require(empty_aut.is_live(q0) && empty_aut.is_accepting(q0) && empty_aut.distance(q0) == 0U,
                "trie_aut_empty_init");
        const auto q1 = empty_aut.step(q0, U'أ');
        require(empty_aut.is_live(q1) && empty_aut.is_accepting(q1) && empty_aut.distance(q1) == 1U,
                "trie_aut_empty_step1");
        const auto q2 = empty_aut.step(q1, U'ب');
        require(!empty_aut.is_live(q2) && !empty_aut.is_accepting(q2),
                "trie_aut_empty_step2_dead");
    }

    // Empty and single-entry index without frequency
    TrieLevenshteinIndex trie;
    trie.build({}, 2U, asb::DistanceMetric::Levenshtein);
    auto st_empty = trie.statistics();
    require(st_empty.is_built &&
            st_empty.entry_count == 0U &&
            st_empty.terminal_node_count == 0U &&
            st_empty.node_count == 1U &&
            st_empty.edge_count == 0U,
            "trie_empty_build");

    asb::SearchOptions opts;
    opts.max_edit_distance = 1U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.top_k = 10U;
    require(trie.search(u8"كتاب", opts).candidates.empty(), "trie_empty_search");
    require(trie.search("", opts).candidates.empty(), "trie_empty_query_search");

    trie.build({{u8"كتاب", std::nullopt}}, 1U, asb::DistanceMetric::Levenshtein);
    auto single_res = trie.search(u8"كتااب", opts);
    require(single_res.candidates.size() == 1U &&
            single_res.candidates[0].term_utf8 == u8"كتاب" &&
            !single_res.candidates[0].frequency.has_value() &&
            !trie.statistics().has_frequency_data,
            "trie_single_no_freq");


    opts.top_k = 0U;
    const auto zero_top_k = trie.search(single_res.candidates[0].term_utf8, opts);
    require(zero_top_k.candidates.empty() && zero_top_k.states_visited == 0U, "trie_top_k_zero_no_traversal");
    opts.top_k = 10U;

    // Duplicate surface & normalized variants under Arabic normalization
    asb::NormalizationConfig norm;
    norm.normalize_alif = true;
    norm.normalize_alif_maqsura = true;
    norm.normalize_ta_marbuta = true;
    norm.strip_diacritics = true;
    const std::vector<asb::DictionaryEntry> arabic_dict = {
        {u8"أَحْمَد", 100},
        {u8"احمد", 50},
        {u8"أَحْمَد", 250},
        {u8"مدرسة", std::nullopt},
        {u8"مدرسه", 80},
        {u8"مستشفى", 140},
    };
    trie.build(arabic_dict, 2U, asb::DistanceMetric::Levenshtein, norm);
    const auto ar_stats = trie.statistics();
    require(ar_stats.entry_count == 6U &&
            ar_stats.unique_normalized_count == 3U &&
            ar_stats.terminal_node_count == 3U &&
            ar_stats.node_count > 3U &&
            ar_stats.edge_count == ar_stats.node_count - 1U &&
            ar_stats.tree_depth >= 5U &&
            ar_stats.memory_is_estimated &&
            ar_stats.memory_usage_bytes > sizeof(trie),
            "trie_stats_and_arabic_dedup");

    asb::SearchOptions ar_opts;
    ar_opts.max_edit_distance = 1U;
    ar_opts.metric = asb::DistanceMetric::Levenshtein;
    ar_opts.normalize_query = true;
    ar_opts.normalization = norm;
    ar_opts.top_k = 10U;
    const auto ar_res = trie.search(u8"إحمد", ar_opts);
    require(ar_res.candidates.size() == 2U &&
            ar_res.candidates[0].term_utf8 == u8"أَحْمَد" &&
            ar_res.candidates[0].frequency == std::optional<std::uint64_t>(250) &&
            ar_res.candidates[1].term_utf8 == u8"احمد",
            "trie_arabic_norm_ranking");

    // Explicit Damerau-Levenshtein & invalid UTF-8 rejections
    require_throws_invalid_arg([&] {
        trie.build(arabic_dict, 2U, asb::DistanceMetric::DamerauLevenshtein);
    }, "trie_rejects_dl_build");

    asb::SearchOptions dl_opts = ar_opts;
    dl_opts.metric = asb::DistanceMetric::DamerauLevenshtein;
    require_throws_invalid_arg([&] { (void)trie.search(u8"احمد", dl_opts); }, "trie_rejects_dl_search");
    require_throws_invalid_arg([&] { (void)trie.search("\xFF", ar_opts); }, "trie_rejects_invalid_utf8");

    // Clear and rebuild check
    trie.clear();
    require(trie.entry_count() == 0U && !trie.statistics().is_built && trie.statistics().node_count == 0U,
            "trie_clear_resets");

    // Brute-force Levenshtein oracle + 3-way engine parity across distances 0..3 and normalizations
    const std::vector<asb::DictionaryEntry> oracle_dict = {
        {u8"كتب", 100},
        {u8"كبت", 90},
        {u8"كتاب", 500},
        {u8"كاتب", 300},
        {u8"مكتوب", 200},
        {u8"مكتبة", 400},
        {u8"مدرسة", 350},
        {u8"جامعة", std::nullopt},
        {u8"تعليم", 220},
        {u8"علم", 180},
        {u8"برمجة", 150},
        {u8"خوارزمية", 75},
        {u8"الجمهورية", 60},
        {u8"Arabic", 120},
        {u8"Algorithm", 140},
        {u8"SpellBench", 60},
        {u8"أ", 40},
        {u8"ب", 25},
    };
    const std::vector<std::string> queries = {
        u8"كتاب", u8"كبت", u8"كتااب", u8"مكتبه", u8"جامعه",
        u8"الجمهوريه", u8"ت", u8"Arabc", u8"Algorthm", u8"غيرموجود",
    };

    bool all_oracle_match = true;
    bool observed_pruning = false;
    for (const auto& norm_cfg : {asb::NormalizationConfig{}, norm}) {
        trie.build(oracle_dict, 3U, asb::DistanceMetric::Levenshtein, norm_cfg);
        asb::algorithms::BkTreeIndex bktree;
        asb::algorithms::SymSpellIndex symspell(7U);
        bktree.build(oracle_dict, 3U, asb::DistanceMetric::Levenshtein, norm_cfg);
        symspell.build(oracle_dict, 3U, asb::DistanceMetric::Levenshtein, norm_cfg, 7U);

        for (std::uint32_t k = 0U; k <= 3U; ++k) {
            for (const auto& q : queries) {
                asb::SearchOptions q_opts;
                q_opts.max_edit_distance = k;
                q_opts.metric = asb::DistanceMetric::Levenshtein;
                q_opts.top_k = 10U;
                q_opts.normalize_query = true;
                q_opts.normalization = norm_cfg;

                const auto trie_res = trie.search(q, q_opts);
                const auto bk_res = bktree.search(q, q_opts);
                const auto sym_res = symspell.search(q, q_opts);
                const auto oracle = brute_force_oracle(oracle_dict, q, q_opts, norm_cfg);

                if (k <= 1U &&
                    trie_res.states_visited < trie.statistics().node_count &&
                    trie_res.branches_pruned > 0U) {
                    observed_pruning = true;
                }

                if (trie_res.candidates.size() != oracle.size() ||
                    trie_res.candidates.size() != bk_res.candidates.size() ||
                    trie_res.candidates.size() != sym_res.candidates.size()) {
                    all_oracle_match = false;
                    break;
                }
                for (std::size_t i = 0U; i < oracle.size(); ++i) {
                    if (trie_res.candidates[i].term_utf8 != oracle[i].term_utf8 ||
                        trie_res.candidates[i].edit_distance != oracle[i].edit_distance ||
                        trie_res.candidates[i].frequency != oracle[i].frequency ||
                        trie_res.candidates[i].term_utf8 != bk_res.candidates[i].term_utf8 ||
                        trie_res.candidates[i].term_utf8 != sym_res.candidates[i].term_utf8) {
                        all_oracle_match = false;
                        break;
                    }
                }
            }
        }
    }
    require(all_oracle_match, "trie_brute_force_and_3way_oracle_parity");
    require(observed_pruning, "trie_automaton_pruned_branches");

    // Verify build() reused normalizer matches incremental configure()+insert() in BK-Tree and Trie
    {
        asb::NormalizationConfig custom_norm;
        custom_norm.normalize_alif = true;
        custom_norm.normalize_alif_maqsura = true;
        custom_norm.normalize_ta_marbuta = true;
        custom_norm.strip_diacritics = true;
        custom_norm.strip_tatweel = true;
        custom_norm.custom_char_map[U'ك'] = U'ک';

        const std::vector<asb::DictionaryEntry> custom_dict = {
            {u8"كِتَابٌ", 500},
            {u8"إِدَارَةـ", 200},
            {u8"\u0640", 99},
            {u8"مُسْتَشْفَى", 150},
        };

        asb::algorithms::BkTreeIndex bk_built, bk_inc;
        bk_built.build(custom_dict, 2U, asb::DistanceMetric::Levenshtein, custom_norm);
        bk_inc.configure(2U, asb::DistanceMetric::Levenshtein, custom_norm);

        asb::algorithms::TrieLevenshteinIndex tr_built, tr_inc;
        tr_built.build(custom_dict, 2U, asb::DistanceMetric::Levenshtein, custom_norm);
        tr_inc.configure(2U, asb::DistanceMetric::Levenshtein, custom_norm);

        for (const auto& entry : custom_dict) {
            (void)bk_inc.insert(entry);
            (void)tr_inc.insert(entry);
        }

        asb::SearchOptions c_opts;
        c_opts.max_edit_distance = 1U;
        c_opts.metric = asb::DistanceMetric::Levenshtein;
        c_opts.normalize_query = true;
        c_opts.normalization = custom_norm;
        c_opts.top_k = 10U;

        bool match = (bk_built.entry_count() == 3U && bk_inc.entry_count() == 3U &&
                      tr_built.entry_count() == 3U && tr_inc.entry_count() == 3U);
        for (const auto& q : {std::string(u8"کتاب"), std::string(u8"اداره"), std::string(u8"مستشفي")}) {
            const auto ba = bk_built.search(q, c_opts);
            const auto bb = bk_inc.search(q, c_opts);
            const auto ta = tr_built.search(q, c_opts);
            const auto tb = tr_inc.search(q, c_opts);
            if (ba.candidates.size() != bb.candidates.size() ||
                ta.candidates.size() != tb.candidates.size() ||
                ba.candidates.size() != ta.candidates.size()) {
                match = false;
                break;
            }
            for (std::size_t i = 0U; i < ba.candidates.size(); ++i) {
                if (ba.candidates[i].term_utf8 != bb.candidates[i].term_utf8 ||
                    ta.candidates[i].term_utf8 != tb.candidates[i].term_utf8 ||
                    ba.candidates[i].normalized_term_utf8 != ta.candidates[i].normalized_term_utf8) {
                    match = false;
                    break;
                }
            }
        }
        require(match, "bktree_and_trie_build_normalizer_reuse_parity");
    }
}

void test_cli() {
    auto call = [](const std::vector<std::string>& args) {
        std::vector<const char*> ptrs;
        for (const auto& a : args) ptrs.push_back(a.c_str());
        std::ostringstream out, err;
        int rc = asb::run_cli(static_cast<int>(ptrs.size()), ptrs.data(), out, err);
        return std::tuple<int, std::string, std::string>{rc, out.str(), err.str()};
    };

    {
        auto [rc, out, err] = call({"cli", "--health"});
        require(rc == 0 &&
                out.find("\"bk_tree\":true") != std::string::npos &&
                out.find("\"symspell\":true") != std::string::npos &&
                out.find("\"trie_levenshtein\":true") != std::string::npos &&
                out.find("\"compiler\":") != std::string::npos &&
                out.find("\"optimization_flags\":") != std::string::npos,
                "cli_health_flags_phase10");
    }
    {
        const std::string dict_path = "cpp_engine/build/test_standalone_dict.jsonl";
        {
            std::ofstream f(dict_path, std::ios::binary);
            f << u8"{\"word\":\"كتاب\",\"normalized_word\":\"كتاب\",\"frequency\":420}\n";
            f << u8"{\"word\":\"كتب\",\"normalized_word\":\"كتب\",\"frequency\":null}\n";
        }
        auto [rc_bk, out_bk, err_bk] = call({
            "cli",
            "--run",
            "--algorithm",
            "bk_tree",
            "--dictionary",
            dict_path,
            "--query",
            u8"كتااب",
            "--max-distance",
            "1",
            "--top-k",
            "5",
        });
        auto [rc_sym, out_sym, err_sym] = call({
            "cli",
            "--run",
            "--algorithm",
            "symspell",
            "--dictionary",
            dict_path,
            "--query",
            u8"كتااب",
            "--max-distance",
            "1",
            "--prefix-length",
            "6",
            "--top-k",
            "5",
        });
        auto [rc_trie, out_trie, err_trie] = call({
            "cli",
            "--run",
            "--algorithm",
            "trie_levenshtein",
            "--dictionary",
            dict_path,
            "--query",
            u8"كتااب",
            "--max-distance",
            "1",
            "--top-k",
            "5",
        });
        std::remove(dict_path.c_str());
        require(rc_bk == 0 &&
                out_bk.find("\"status\":\"ok\"") != std::string::npos &&
                out_bk.find(u8"\"term\":\"كتاب\"") != std::string::npos &&
                out_bk.find("\"frequency\":420") != std::string::npos,
                "cli_run_bktree");
        require(rc_sym == 0 &&
                out_sym.find("\"algorithm\":\"symspell\"") != std::string::npos &&
                out_sym.find("\"prefix_length\":6") != std::string::npos &&
                out_sym.find(u8"\"term\":\"كتاب\"") != std::string::npos &&
                out_sym.find("\"delete_key_count\":") != std::string::npos,
                "cli_run_symspell");
        require(rc_trie == 0 &&
                out_trie.find("\"algorithm\":\"trie_levenshtein\"") != std::string::npos &&
                out_trie.find(u8"\"term\":\"كتاب\"") != std::string::npos &&
                out_trie.find("\"terminal_node_count\":2") != std::string::npos &&
                out_trie.find("\"states_visited\":") != std::string::npos,
                "cli_run_trie_levenshtein");
    }
    {
        auto [rc, out, err] = call({
            "cli",
            "--run",
            "--algorithm",
            "symspell",
            "--metric",
            "damerau_levenshtein",
        });
        require(rc == 1 && err.find("UNSUPPORTED_METRIC") != std::string::npos, "cli_run_symspell_rejects_dl");
    }
    {
        auto [rc, out, err] = call({
            "cli",
            "--run",
            "--algorithm",
            "trie_levenshtein",
            "--metric",
            "damerau_levenshtein",
        });
        require(rc == 1 && err.find("UNSUPPORTED_METRIC") != std::string::npos, "cli_run_trie_rejects_dl");
    }
    {
        const std::string dict_path = "cpp_engine/build/test_bench_dict.jsonl";
        const std::string queries_path = "cpp_engine/build/test_bench_queries.jsonl";
        {
            std::ofstream f(dict_path, std::ios::binary);
            f << u8"{\"word\":\"كتاب\",\"normalized_word\":\"كتاب\",\"frequency\":420}\n";
            f << u8"{\"word\":\"مدرسة\",\"normalized_word\":\"مدرسة\",\"frequency\":180}\n";
        }
        {
            std::ofstream q(queries_path, std::ios::binary);
            q << u8"{\"incorrect_word\":\"كتااب\",\"correct_word\":\"كتاب\"}\n";
            q << u8"{\"incorrect_word\":\"مدرست\",\"correct_word\":\"مدرسة\"}\n";
        }
        for (const char* alg : {"bk_tree", "symspell", "trie_levenshtein"}) {
            auto [rc, out, err] = call({
                "cli",
                "--benchmark",
                "--algorithm",
                alg,
                "--dictionary",
                dict_path,
                "--queries-file",
                queries_path,
                "--max-distance",
                "1",
                "--warmup-runs",
                "1",
                "--measured-trials",
                "2",
                "--top-k",
                "5",
            });
            require(rc == 0 &&
                    out.find("\"mode\":\"benchmark\"") != std::string::npos &&
                    out.find("\"compiler\":") != std::string::npos &&
                    out.find("\"optimization_flags\":") != std::string::npos &&
                    out.find("\"latency_summary_ms\":") != std::string::npos &&
                    out.find("\"measured_trials\":2") != std::string::npos &&
                    out.find("\"query_count\":2") != std::string::npos &&
                    out.find("\"predictions\":") != std::string::npos,
                    std::string("cli_benchmark_") + alg);
        }
        auto [rc_dl, out_dl, err_dl] = call({
            "cli",
            "--benchmark",
            "--algorithm",
            "symspell",
            "--dictionary",
            dict_path,
            "--queries-file",
            queries_path,
            "--metric",
            "damerau_levenshtein",
        });
        std::remove(dict_path.c_str());
        std::remove(queries_path.c_str());
        require(rc_dl == 1 && err_dl.find("UNSUPPORTED_METRIC") != std::string::npos,
                "cli_benchmark_symspell_rejects_dl");
    }
}

}  // namespace

int main() {
    test_utf8_and_arabic();
    test_normalization_and_distances();
    test_bk_tree_full();
    test_symspell_full();
    test_trie_levenshtein_full();
    test_cli();

    std::cout << "Standalone C++ Core + BK-Tree + SymSpell + Trie Automaton Checks: "
              << g_passed << " passed, " << g_failed << " failed.\n";
    return (g_failed == 0) ? EXIT_SUCCESS : EXIT_FAILURE;
}
