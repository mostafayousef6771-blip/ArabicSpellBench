#include <gtest/gtest.h>

#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

#include "asb/candidate_ranking.hpp"
#include "asb/edit_distance.hpp"
#include "asb/text_normalizer.hpp"
#include "asb/utf8_arabic.hpp"
#include "bk_tree/bk_tree_index.hpp"

namespace {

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

    // Deduplicate identical term_utf8 keeping best available frequency, matching BK-Tree.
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

}  // namespace

TEST(BkTreeTest, EmptyAndSingleWordDictionaries) {
    asb::algorithms::BkTreeIndex tree;
    tree.build({}, 2U, asb::DistanceMetric::Levenshtein);
    EXPECT_TRUE(tree.statistics().is_built);
    EXPECT_EQ(tree.entry_count(), 0U);
    EXPECT_EQ(tree.statistics().node_count, 0U);
    EXPECT_EQ(tree.statistics().tree_depth, 0U);
    EXPECT_EQ(tree.statistics().edge_count, 0U);

    asb::SearchOptions opts;
    opts.max_edit_distance = 2U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    const auto empty_res = tree.search(u8"كتاب", opts);
    EXPECT_TRUE(empty_res.candidates.empty());

    tree.build({{u8"كتاب", 100}}, 2U, asb::DistanceMetric::Levenshtein);
    EXPECT_EQ(tree.entry_count(), 1U);
    EXPECT_EQ(tree.statistics().node_count, 1U);
    EXPECT_EQ(tree.statistics().tree_depth, 1U);
    EXPECT_EQ(tree.statistics().edge_count, 0U);
    EXPECT_GT(tree.memory_usage_bytes(), 0U);

    const auto exact = tree.search(u8"كتاب", opts);
    ASSERT_EQ(exact.candidates.size(), 1U);
    EXPECT_EQ(exact.candidates[0].term_utf8, u8"كتاب");
    EXPECT_EQ(exact.candidates[0].edit_distance, 0U);
    EXPECT_EQ(exact.candidates[0].frequency, std::optional<std::uint64_t>(100));
}

TEST(BkTreeTest, ExactOneMultipleAndNoMatchBoundaries) {
    const std::vector<asb::DictionaryEntry> dict = {
        {u8"كتاب", 500},
        {u8"كاتب", 300},
        {u8"مكتبة", 150},
        {u8"جامعة", std::nullopt},
        {u8"مدرسة", 400},
        {u8"Arabic", 200},
    };

    asb::algorithms::BkTreeIndex tree;
    tree.build(dict, 2U, asb::DistanceMetric::Levenshtein);

    asb::SearchOptions opts;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.top_k = 10U;

    // Boundary k=0: exact match only
    opts.max_edit_distance = 0U;
    const auto exact = tree.search(u8"كتاب", opts);
    ASSERT_EQ(exact.candidates.size(), 1U);
    EXPECT_EQ(exact.candidates[0].term_utf8, u8"كتاب");

    // One-edit-distance match: "كتف" vs "كتاب" (dist 2) vs "كتب"
    tree.insert({u8"كتب", 600});
    opts.max_edit_distance = 1U;
    const auto one_edit = tree.search(u8"كتف", opts);
    ASSERT_EQ(one_edit.candidates.size(), 1U);
    EXPECT_EQ(one_edit.candidates[0].term_utf8, u8"كتب");
    EXPECT_EQ(one_edit.candidates[0].edit_distance, 1U);

    // Mixed Arabic/English query
    opts.max_edit_distance = 1U;
    const auto eng = tree.search("Arabc", opts);
    ASSERT_EQ(eng.candidates.size(), 1U);
    EXPECT_EQ(eng.candidates[0].term_utf8, "Arabic");
    EXPECT_EQ(eng.candidates[0].edit_distance, 1U);

    // No match within k=1 for unrelated word
    const auto none = tree.search(u8"برمجة", opts);
    EXPECT_TRUE(none.candidates.empty());
}

TEST(BkTreeTest, DuplicateTermsAndNormalizedVariantsWithArabicNormalization) {
    asb::NormalizationConfig norm;
    norm.normalize_alif = true;
    norm.strip_diacritics = true;
    norm.normalize_ta_marbuta = true;

    const std::vector<asb::DictionaryEntry> dict = {
        {u8"أَحْمَد", 100},
        {u8"احمد", 50},
        {u8"أَحْمَد", 250},  // exact duplicate with higher frequency
        {u8"مدرسة", std::nullopt},
        {u8"مدرسه", 80},
    };

    asb::algorithms::BkTreeIndex tree;
    tree.build(dict, 2U, asb::DistanceMetric::Levenshtein, norm);

    // 5 inserted entries -> 2 unique normalized nodes (احمد, مدرسه)
    EXPECT_EQ(tree.entry_count(), 5U);
    EXPECT_EQ(tree.statistics().unique_normalized_count, 2U);

    asb::SearchOptions opts;
    opts.max_edit_distance = 1U;
    opts.normalize_query = true;
    opts.normalization = norm;
    opts.top_k = 10U;

    const auto res = tree.search(u8"إحمد", opts);
    ASSERT_EQ(res.candidates.size(), 2U);
    // Both variants have d=0 after Alif normalization; higher merged freq (250) comes first
    EXPECT_EQ(res.candidates[0].term_utf8, u8"أَحْمَد");
    EXPECT_EQ(res.candidates[0].frequency, std::optional<std::uint64_t>(250));
    EXPECT_EQ(res.candidates[1].term_utf8, u8"احمد");
    EXPECT_EQ(res.candidates[1].frequency, std::optional<std::uint64_t>(50));
}

TEST(BkTreeTest, MatchesBruteForceOracleAcrossMetricsAndThresholds) {
    const std::vector<asb::DictionaryEntry> dict = {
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
        {u8"Arabic", 120},
        {u8"Algorithm", 140},
        {u8"SpellBench", 60},
    };

    const std::vector<std::string> queries = {
        u8"كبت",
        u8"كتااب",
        u8"مكتبه",
        u8"جامعه",
        u8"Arabc",
        u8"غيرموجود",
    };

    for (const auto metric :
         {asb::DistanceMetric::Levenshtein, asb::DistanceMetric::DamerauLevenshtein}) {
        asb::algorithms::BkTreeIndex tree;
        tree.build(dict, 3U, metric);

        for (std::uint32_t max_d = 0U; max_d <= 3U; ++max_d) {
            for (const auto& q : queries) {
                asb::SearchOptions opts;
                opts.max_edit_distance = max_d;
                opts.metric = metric;
                opts.top_k = 5U;

                const auto bk_res = tree.search(q, opts);
                const auto oracle = brute_force_oracle(dict, q, opts, {});

                ASSERT_EQ(bk_res.candidates.size(), oracle.size());
                for (std::size_t i = 0U; i < oracle.size(); ++i) {
                    EXPECT_EQ(bk_res.candidates[i].term_utf8, oracle[i].term_utf8);
                    EXPECT_EQ(bk_res.candidates[i].edit_distance, oracle[i].edit_distance);
                    EXPECT_EQ(bk_res.candidates[i].frequency, oracle[i].frequency);
                }
            }
        }
    }
}

TEST(BkTreeTest, ClearRebuildStatisticsAndInvalidInputSafety) {
    asb::algorithms::BkTreeIndex tree;
    tree.build({{u8"كتاب", 10}, {u8"قلم", 20}, {u8"مدرسة", 30}}, 2U, asb::DistanceMetric::Levenshtein);
    const auto stats = tree.statistics();
    EXPECT_TRUE(stats.is_built);
    EXPECT_EQ(stats.node_count, 3U);
    EXPECT_EQ(stats.edge_count, 2U);
    EXPECT_GE(stats.tree_depth, 2U);
    EXPECT_TRUE(stats.memory_is_estimated);
    EXPECT_FALSE(stats.memory_calculation_notes.empty());
    EXPECT_GE(stats.build_duration_ms, 0.0);

    // Reject metric mismatch between build and search to protect pruning correctness
    asb::SearchOptions mismatched;
    mismatched.metric = asb::DistanceMetric::DamerauLevenshtein;
    EXPECT_THROW(tree.search(u8"كتاب", mismatched), std::invalid_argument);

    // Reject malformed UTF-8
    asb::SearchOptions valid_opts;
    EXPECT_THROW(tree.search("\xFF\xFE", valid_opts), std::invalid_argument);
    EXPECT_THROW(tree.insert({"\xFF", 1}), std::invalid_argument);

    tree.clear();
    EXPECT_EQ(tree.entry_count(), 0U);
    EXPECT_EQ(tree.statistics().node_count, 0U);
    EXPECT_FALSE(tree.statistics().is_built);

    // Rebuild cleanly after clear
    tree.build({{u8"جديد", 1}}, 1U, asb::DistanceMetric::DamerauLevenshtein);
    EXPECT_EQ(tree.entry_count(), 1U);
    asb::SearchOptions dl_opts;
    dl_opts.max_edit_distance = 1U;
    dl_opts.metric = asb::DistanceMetric::DamerauLevenshtein;
    const auto rebuilt = tree.search(u8"جيد", dl_opts);
    ASSERT_EQ(rebuilt.candidates.size(), 1U);
}

TEST(BkTreeTest, UpperBoundSaturationPreventsUint32OverflowPruning) {
    const std::vector<asb::DictionaryEntry> dict = {
        {u8"كتب", 100},       // root
        {u8"قلم", 200},       // edge from root = 3
        {u8"خوارزمية", 300},  // edge from root = 7
    };

    asb::algorithms::BkTreeIndex tree;
    tree.build(dict, 2U, asb::DistanceMetric::Levenshtein);

    // Query with d(root, query) = 5: for k = UINT32_MAX or k = UINT32_MAX - 2,
    // d + k overflows uint32_t if unsaturated and would wrongly prune edges >= 3.
    const std::uint32_t max_u32 = std::numeric_limits<std::uint32_t>::max();
    for (const std::uint32_t k : {max_u32, max_u32 - 2U}) {
        asb::SearchOptions opts;
        opts.max_edit_distance = k;
        opts.metric = asb::DistanceMetric::Levenshtein;
        opts.top_k = 10U;

        const auto res = tree.search(u8"شضطظع", opts);
        ASSERT_EQ(res.candidates.size(), dict.size());
        EXPECT_EQ(tree.last_search_nodes_visited(), tree.statistics().node_count);
    }

    // Normal distances continue to prune and return exact matches.
    asb::SearchOptions normal_opts;
    normal_opts.max_edit_distance = 1U;
    normal_opts.metric = asb::DistanceMetric::Levenshtein;
    normal_opts.top_k = 10U;
    const auto normal_res = tree.search(u8"قلد", normal_opts);
    ASSERT_EQ(normal_res.candidates.size(), 1U);
    EXPECT_EQ(normal_res.candidates[0].term_utf8, u8"قلم");
    EXPECT_EQ(normal_res.candidates[0].edit_distance, 1U);
}

TEST(BkTreeTest, BuildAndIncrementalInsertProduceIdenticalNormalizedResults) {
    asb::NormalizationConfig norm;
    norm.normalize_alif = true;
    norm.normalize_alif_maqsura = true;
    norm.normalize_ta_marbuta = true;
    norm.strip_diacritics = true;
    norm.strip_tatweel = true;
    norm.custom_char_map[U'ك'] = U'ک';

    const std::vector<asb::DictionaryEntry> dict = {
        {u8"كِتَابٌ", 500},
        {u8"إِدَارَةـ", 200},
        {u8"\u0640", 99},  // normalizes to empty -> ignored by both paths
        {u8"مُسْتَشْفَى", 150},
    };

    asb::algorithms::BkTreeIndex built_tree;
    built_tree.build(dict, 2U, asb::DistanceMetric::Levenshtein, norm);

    asb::algorithms::BkTreeIndex inc_tree;
    inc_tree.configure(2U, asb::DistanceMetric::Levenshtein, norm);
    for (const auto& entry : dict) {
        (void)inc_tree.insert(entry);
    }

    EXPECT_EQ(built_tree.entry_count(), 3U);
    EXPECT_EQ(inc_tree.entry_count(), built_tree.entry_count());
    EXPECT_EQ(inc_tree.statistics().unique_normalized_count,
              built_tree.statistics().unique_normalized_count);

    asb::SearchOptions opts;
    opts.max_edit_distance = 1U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.normalize_query = true;
    opts.normalization = norm;
    opts.top_k = 10U;

    for (const auto& q : {std::string(u8"کتاب"), std::string(u8"اداره"), std::string(u8"مستشفي")}) {
        const auto a = built_tree.search(q, opts);
        const auto b = inc_tree.search(q, opts);
        ASSERT_EQ(a.candidates.size(), b.candidates.size());
        for (std::size_t i = 0U; i < a.candidates.size(); ++i) {
            EXPECT_EQ(a.candidates[i].term_utf8, b.candidates[i].term_utf8);
            EXPECT_EQ(a.candidates[i].normalized_term_utf8, b.candidates[i].normalized_term_utf8);
            EXPECT_EQ(a.candidates[i].edit_distance, b.candidates[i].edit_distance);
            EXPECT_EQ(a.candidates[i].frequency, b.candidates[i].frequency);
        }
    }
}
