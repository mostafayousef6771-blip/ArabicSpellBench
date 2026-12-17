
#include <gtest/gtest.h>

#include <optional>
#include <stdexcept>
#include <string>
#include <unordered_set>
#include <vector>

#include "asb/candidate_ranking.hpp"
#include "asb/edit_distance.hpp"
#include "asb/text_normalizer.hpp"
#include "asb/types.hpp"
#include "asb/utf8_arabic.hpp"
#include "symspell/symspell_index.hpp"

namespace {

std::vector<asb::Candidate> brute_force_levenshtein_oracle(
    const std::vector<asb::DictionaryEntry>& dictionary,
    const std::string& query_utf8,
    const asb::SearchOptions& options,
    const asb::NormalizationConfig& index_norm) {
    const asb::TextNormalizer idx_normalizer(index_norm);
    const asb::TextNormalizer q_normalizer(options.normalization);

    const std::u32string query_u32 = options.normalize_query
        ? q_normalizer.normalize_codepoints(asb::utf8_to_u32(query_utf8))
        : asb::utf8_to_u32(query_utf8);
    if (query_u32.empty()) {
        return {};
    }

    std::vector<asb::DictionaryEntry> deduped;
    for (const auto& entry : dictionary) {
        const std::u32string raw_u32 = asb::utf8_to_u32(entry.term_utf8);
        if (raw_u32.empty()) {
            continue;
        }
        const std::u32string norm_u32 = idx_normalizer.normalize_codepoints(raw_u32);
        if (norm_u32.empty()) {
            continue;
        }
        bool updated = false;
        for (auto& existing : deduped) {
            if (existing.term_utf8 == entry.term_utf8) {
                if (entry.frequency.has_value() &&
                    (!existing.frequency.has_value() ||
                     *entry.frequency > *existing.frequency)) {
                    existing.frequency = entry.frequency;
                }
                updated = true;
                break;
            }
        }
        if (!updated) {
            deduped.push_back(entry);
        }
    }

    std::vector<asb::Candidate> candidates;
    for (const auto& entry : deduped) {
        const std::u32string norm_u32 =
            idx_normalizer.normalize_codepoints(asb::utf8_to_u32(entry.term_utf8));
        const auto dist = asb::levenshtein_distance_bounded(
            norm_u32,
            query_u32,
            options.max_edit_distance);
        if (dist.has_value()) {
            candidates.push_back(asb::Candidate{
                entry.term_utf8,
                asb::u32_to_utf8(norm_u32),
                *dist,
                entry.frequency,
            });
        }
    }

    asb::rank_candidates(candidates, options.top_k);
    return candidates;
}

}  // namespace

TEST(SymSpellDeleteGenerationTest, HandlesEdgeCasesUnicodeAndPrefixTruncation) {
    using asb::algorithms::SymSpellIndex;

    // Empty input
    EXPECT_TRUE(SymSpellIndex::generate_deletes_utf8("", 2U, 7U).empty());

    // Single character with k=0 and k=1
    auto single_k0 = SymSpellIndex::generate_deletes_utf8(u8"أ", 0U, 7U);
    EXPECT_EQ(single_k0, (std::vector<std::string>{u8"أ"}));

    auto single_k1 = SymSpellIndex::generate_deletes_utf8(u8"أ", 1U, 7U);
    std::unordered_set<std::string> single_set(single_k1.begin(), single_k1.end());
    EXPECT_EQ(single_set.size(), 2U);
    EXPECT_TRUE(single_set.count(u8"أ") == 1U);
    EXPECT_TRUE(single_set.count("") == 1U);

    // Multi-character Arabic string with k=0 and k=1
    auto ar_k0 = SymSpellIndex::generate_deletes_utf8(u8"كتاب", 0U, 7U);
    EXPECT_EQ(ar_k0, (std::vector<std::string>{u8"كتاب"}));

    auto ar_k1 = SymSpellIndex::generate_deletes_utf8(u8"كتاب", 1U, 7U);
    std::unordered_set<std::string> ar_k1_set(ar_k1.begin(), ar_k1.end());
    EXPECT_EQ(ar_k1_set.size(), 5U);  // كتاب + 4 single-char deletes
    EXPECT_TRUE(ar_k1_set.count(u8"كتب") == 1U);
    EXPECT_TRUE(ar_k1_set.count(u8"تاب") == 1U);
    EXPECT_TRUE(ar_k1_set.count(u8"كاب") == 1U);
    EXPECT_TRUE(ar_k1_set.count(u8"كتا") == 1U);

    // Prefix truncation: word of length 6 truncated to prefix_length=3
    auto pref3 = SymSpellIndex::generate_deletes_utf8(u8"الكتاب", 1U, 3U);
    std::unordered_set<std::string> pref3_set(pref3.begin(), pref3.end());
    EXPECT_EQ(pref3_set.size(), 4U);  // الك + لك, اك, ال
    EXPECT_TRUE(pref3_set.count(u8"الك") == 1U);
    EXPECT_TRUE(pref3_set.count(u8"لك") == 1U);

    // Duplicate delete variants from repeated characters must be deduplicated
    auto rep = SymSpellIndex::generate_deletes_utf8(u8"ممم", 2U, 7U);
    std::unordered_set<std::string> rep_set(rep.begin(), rep.end());
    EXPECT_EQ(rep.size(), rep_set.size());
    EXPECT_EQ(rep_set.size(), 3U);  // ممم, مم, م

    // Mixed Arabic/English and invalid prefix_length / UTF-8
    auto mixed = SymSpellIndex::generate_deletes_utf8(u8"AكB", 1U, 7U);
    std::unordered_set<std::string> mixed_set(mixed.begin(), mixed.end());
    EXPECT_TRUE(mixed_set.count(u8"AB") == 1U);
    EXPECT_TRUE(mixed_set.count(u8"Aك") == 1U);

    EXPECT_THROW(SymSpellIndex::generate_deletes_utf8(u8"كتاب", 1U, 0U), std::invalid_argument);
    EXPECT_THROW(SymSpellIndex::generate_deletes_utf8("\xFF\xFE", 1U, 7U), std::invalid_argument);
}

TEST(SymSpellIndexBuildAndClearTest, HandlesEmptyDuplicatesFrequenciesAndRebuild) {
    asb::algorithms::SymSpellIndex index(7U);

    // Empty dictionary
    index.build({}, 2U, asb::DistanceMetric::Levenshtein);
    auto stats = index.statistics();
    EXPECT_TRUE(stats.is_built);
    EXPECT_EQ(stats.entry_count, 0U);
    EXPECT_EQ(stats.unique_normalized_count, 0U);
    EXPECT_EQ(stats.delete_key_count, 0U);
    EXPECT_EQ(stats.delete_association_count, 0U);
    EXPECT_EQ(stats.max_bucket_size, 0U);
    EXPECT_FALSE(stats.has_frequency_data);

    // Single entry with missing frequency
    index.build({{u8"مكتبة", std::nullopt}}, 1U, asb::DistanceMetric::Levenshtein);
    stats = index.statistics();
    EXPECT_EQ(stats.entry_count, 1U);
    EXPECT_EQ(stats.unique_normalized_count, 1U);
    EXPECT_EQ(stats.delete_key_count, 6U);
    EXPECT_EQ(stats.delete_association_count, 6U);
    EXPECT_EQ(stats.max_bucket_size, 1U);
    EXPECT_FALSE(stats.has_frequency_data);

    // Duplicate surface forms & normalized collision under Arabic normalization
    asb::NormalizationConfig norm;
    norm.normalize_alif = true;
    norm.strip_diacritics = true;
    norm.normalize_ta_marbuta = true;
    const std::vector<asb::DictionaryEntry> dict = {
        {u8"أَحْمَد", 100},
        {u8"احمد", 50},
        {u8"أَحْمَد", 300},
        {u8"مدرسة", std::nullopt},
        {u8"مدرسه", 90},
    };
    index.build(dict, 2U, asb::DistanceMetric::Levenshtein, norm, 7U);
    stats = index.statistics();
    EXPECT_EQ(stats.entry_count, 5U);
    EXPECT_EQ(stats.unique_normalized_count, 2U);
    EXPECT_TRUE(stats.has_frequency_data);
    EXPECT_TRUE(stats.memory_is_estimated);
    EXPECT_GT(stats.memory_usage_bytes, sizeof(index));

    asb::SearchOptions opts;
    opts.max_edit_distance = 1U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.normalize_query = true;
    opts.normalization = norm;
    opts.top_k = 5U;

    const auto res = index.search(u8"إحمد", opts);
    ASSERT_EQ(res.candidates.size(), 2U);
    EXPECT_EQ(res.candidates[0].term_utf8, u8"أَحْمَد");
    EXPECT_EQ(res.candidates[0].frequency, std::optional<std::uint64_t>(300));
    EXPECT_EQ(res.candidates[1].term_utf8, u8"احمد");
    EXPECT_EQ(res.candidates[1].frequency, std::optional<std::uint64_t>(50));

    // Clear and rebuild
    index.clear();
    EXPECT_EQ(index.entry_count(), 0U);
    EXPECT_EQ(index.statistics().delete_key_count, 0U);
    EXPECT_FALSE(index.statistics().is_built);

    index.build({{u8"جامعة", 75}}, 1U, asb::DistanceMetric::Levenshtein);
    EXPECT_EQ(index.entry_count(), 1U);
    EXPECT_EQ(index.search(u8"جامعه", opts).candidates.size(), 1U);
}

TEST(SymSpellSearchTest, RejectsDamerauLevenshteinAndRespectsBounds) {
    asb::algorithms::SymSpellIndex index(7U);
    const std::vector<asb::DictionaryEntry> dict = {
        {u8"كتاب", 120},
        {u8"كتب", 90},
    };

    EXPECT_THROW(
        index.build(dict, 2U, asb::DistanceMetric::DamerauLevenshtein),
        std::invalid_argument);

    index.build(dict, 1U, asb::DistanceMetric::Levenshtein);

    asb::SearchOptions dl_opts;
    dl_opts.metric = asb::DistanceMetric::DamerauLevenshtein;
    dl_opts.max_edit_distance = 1U;
    EXPECT_THROW((void)index.search(u8"كبت", dl_opts), std::invalid_argument);

    asb::SearchOptions too_wide;
    too_wide.metric = asb::DistanceMetric::Levenshtein;
    too_wide.max_edit_distance = 2U;
    EXPECT_THROW((void)index.search(u8"كتاب", too_wide), std::invalid_argument);

    asb::SearchOptions no_match;
    no_match.metric = asb::DistanceMetric::Levenshtein;
    no_match.max_edit_distance = 1U;
    EXPECT_TRUE(index.search(u8"الجامعة", no_match).candidates.empty());
}

TEST(SymSpellOracleParityTest, MatchesBruteForceAcrossDistancesPrefixesAndNormalizations) {
    const std::vector<std::vector<asb::DictionaryEntry>> dictionaries = {
        {
            {u8"كتب", 100},
            {u8"كبت", 90},
            {u8"كتاب", 500},
            {u8"كاتب", 300},
            {u8"مكتوب", 200},
            {u8"مكتبة", 400},
            {u8"مدرسة", 350},
            {u8"جامعة", std::nullopt},
            {u8"الجمهورية", 60},
            {u8"خوارزمية", 75},
            {u8"Arabic", 120},
            {u8"Algorithm", 140},
            {u8"SpellBench", 60},
            {u8"أ", 45},
            {u8"ب", 30},
        },
        {
            {u8"إِدَارَة", 80},
            {u8"اداره", 40},
            {u8"مُسْتَشْفَى", 220},
            {u8"مستشفي", 180},
            {u8"سـلـمـى", 95},
            {u8"سلمى", 110},
        },
    };

    const std::vector<std::string> queries = {
        u8"كتاب",
        u8"كتااب",
        u8"كبت",
        u8"مكتبه",
        u8"جامعه",
        u8"الجمهوريه",
        u8"ادارة",
        u8"مستشفي",
        u8"سلمي",
        u8"ت",
        u8"Arabc",
        u8"Algorthm",
        u8"غيرموجود",
    };

    asb::NormalizationConfig norm_none;
    asb::NormalizationConfig norm_arabic;
    norm_arabic.normalize_alif = true;
    norm_arabic.normalize_alif_maqsura = true;
    norm_arabic.normalize_ta_marbuta = true;
    norm_arabic.strip_diacritics = true;

    for (const auto& dict : dictionaries) {
        for (const auto& norm : {norm_none, norm_arabic}) {
            for (const std::size_t prefix_len : {std::size_t(2), std::size_t(4), std::size_t(7), std::size_t(15)}) {
                asb::algorithms::SymSpellIndex index(prefix_len);
                index.build(dict, 3U, asb::DistanceMetric::Levenshtein, norm, prefix_len);

                for (std::uint32_t k = 0U; k <= 3U; ++k) {
                    for (const auto& query : queries) {
                        asb::SearchOptions opts;
                        opts.max_edit_distance = k;
                        opts.metric = asb::DistanceMetric::Levenshtein;
                        opts.top_k = 10U;
                        opts.normalize_query = true;
                        opts.normalization = norm;

                        const auto sym_res = index.search(query, opts);
                        const auto oracle = brute_force_levenshtein_oracle(dict, query, opts, norm);

                        ASSERT_EQ(sym_res.candidates.size(), oracle.size())
                            << "prefix_len=" << prefix_len << " k=" << k << " query=" << query;
                        for (std::size_t i = 0U; i < oracle.size(); ++i) {
                            EXPECT_EQ(sym_res.candidates[i].term_utf8, oracle[i].term_utf8);
                            EXPECT_EQ(sym_res.candidates[i].edit_distance, oracle[i].edit_distance);
                            EXPECT_EQ(sym_res.candidates[i].frequency, oracle[i].frequency);
                        }
                    }
                }
            }
        }
    }
}

TEST(SymSpellSearchTest, DeduplicatesOverlappingDeleteBucketsAndConsecutiveSearches) {
    asb::algorithms::SymSpellIndex index(7U);
    // Empty dictionary search remains safe and empty.
    index.build({}, 2U, asb::DistanceMetric::Levenshtein);
    asb::SearchOptions empty_opts;
    empty_opts.max_edit_distance = 2U;
    EXPECT_TRUE(index.search(u8"كتاب", empty_opts).candidates.empty());
    EXPECT_EQ(index.last_search_candidates_evaluated(), 0U);

    // Terms with repeated letters share multiple delete keys with similar queries
    // (e.g. "ممم" and "مممم" share delete keys "ممم", "مم", "م").
    const std::vector<asb::DictionaryEntry> dict = {
        {u8"مممم", 500},
        {u8"ممم", 300},
        {u8"سلللم", 120},
        {u8"سلم", 400},
    };
    index.build(dict, 2U, asb::DistanceMetric::Levenshtein);

    asb::SearchOptions opts;
    opts.max_edit_distance = 2U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.top_k = 10U;

    const auto first = index.search(u8"مممم", opts);
    ASSERT_EQ(first.candidates.size(), 2U);
    EXPECT_EQ(first.candidates[0].term_utf8, u8"مممم");
    EXPECT_EQ(first.candidates[0].edit_distance, 0U);
    EXPECT_EQ(first.candidates[1].term_utf8, u8"ممم");
    EXPECT_EQ(first.candidates[1].edit_distance, 1U);
    EXPECT_EQ(index.last_search_candidates_evaluated(), 2U);

    // Multiple consecutive searches with different queries do not leak or corrupt state.
    const auto second = index.search(u8"سللم", opts);
    ASSERT_EQ(second.candidates.size(), 2U);
    EXPECT_EQ(second.candidates[0].term_utf8, u8"سلم");
    EXPECT_EQ(second.candidates[0].edit_distance, 1U);
    EXPECT_EQ(second.candidates[1].term_utf8, u8"سلللم");
    EXPECT_EQ(second.candidates[1].edit_distance, 1U);
    EXPECT_EQ(index.last_search_candidates_evaluated(), 2U);

    const auto repeat_first = index.search(u8"مممم", opts);
    ASSERT_EQ(repeat_first.candidates.size(), first.candidates.size());
    for (std::size_t i = 0U; i < first.candidates.size(); ++i) {
        EXPECT_EQ(repeat_first.candidates[i].term_utf8, first.candidates[i].term_utf8);
        EXPECT_EQ(repeat_first.candidates[i].edit_distance, first.candidates[i].edit_distance);
        EXPECT_EQ(repeat_first.candidates[i].frequency, first.candidates[i].frequency);
    }
}
