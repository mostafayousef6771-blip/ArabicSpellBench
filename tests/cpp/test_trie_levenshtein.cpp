#include <gtest/gtest.h>

#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

#include "asb/candidate_ranking.hpp"
#include "asb/edit_distance.hpp"
#include "asb/text_normalizer.hpp"
#include "asb/types.hpp"
#include "asb/utf8_arabic.hpp"
#include "bk_tree/bk_tree_index.hpp"
#include "symspell/symspell_index.hpp"
#include "trie_levenshtein/trie_levenshtein_index.hpp"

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

TEST(LevenshteinAutomatonTest, TracksStatesTransitionsAndDeadBranchPruning) {
    using asb::algorithms::LevenshteinAutomaton;

    // Empty target vs query length 2 with k=1: initial state is [0,1,2] (live, not accepting).
    {
        LevenshteinAutomaton empty_aut(U"", 1U);
        const auto q0 = empty_aut.initial_state();
        EXPECT_TRUE(empty_aut.is_live(q0));
        EXPECT_TRUE(empty_aut.is_accepting(q0));
        EXPECT_EQ(empty_aut.distance(q0), 0U);
        const auto q1 = empty_aut.step(q0, U'ك');
        EXPECT_TRUE(empty_aut.is_live(q1));
        EXPECT_TRUE(empty_aut.is_accepting(q1));
        EXPECT_EQ(empty_aut.distance(q1), 1U);
        const auto q2 = empty_aut.step(q1, U'ت');
        EXPECT_FALSE(empty_aut.is_live(q2));
        EXPECT_FALSE(empty_aut.is_accepting(q2));
    }

    // Arabic word "كتاب" with max_edit_distance=1.
    const std::u32string query = asb::utf8_to_u32(u8"كتاب");
    LevenshteinAutomaton aut(query, 1U);

    auto state = aut.initial_state();
    EXPECT_TRUE(aut.is_live(state));
    EXPECT_FALSE(aut.is_accepting(state));

    // Stepping exact prefix ك -> ت -> ا -> ب ends at accepting distance 0.
    for (const char32_t cp : query) {
        state = aut.step(state, cp);
        EXPECT_TRUE(aut.is_live(state));
    }
    EXPECT_TRUE(aut.is_accepting(state));
    EXPECT_EQ(aut.distance(state), 0U);

    // Stepping mismatched characters beyond edit budget kills the automaton branch.
    auto dead = aut.initial_state();
    for (const char32_t cp : asb::utf8_to_u32(u8"شضط")) {
        dead = aut.step(dead, cp);
    }
    EXPECT_FALSE(aut.is_live(dead));
    EXPECT_FALSE(aut.is_accepting(dead));
}

TEST(TrieLevenshteinBuildTest, HandlesEmptyDuplicatesMissingFrequenciesAndClearRebuild) {
    asb::algorithms::TrieLevenshteinIndex trie;

    // Empty dictionary build & search
    trie.build({}, 2U, asb::DistanceMetric::Levenshtein);
    auto st = trie.statistics();
    EXPECT_TRUE(st.is_built);
    EXPECT_EQ(st.entry_count, 0U);
    EXPECT_EQ(st.unique_normalized_count, 0U);
    EXPECT_EQ(st.terminal_node_count, 0U);
    EXPECT_EQ(st.node_count, 1U);  // Root node only
    EXPECT_EQ(st.edge_count, 0U);
    EXPECT_FALSE(st.has_frequency_data);

    asb::SearchOptions opts;
    opts.max_edit_distance = 1U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.top_k = 10U;
    EXPECT_TRUE(trie.search(u8"كتاب", opts).candidates.empty());

    // Single entry with missing frequency
    trie.build({{u8"مكتبة", std::nullopt}}, 1U, asb::DistanceMetric::Levenshtein);
    st = trie.statistics();
    EXPECT_EQ(st.entry_count, 1U);
    EXPECT_EQ(st.unique_normalized_count, 1U);
    EXPECT_EQ(st.terminal_node_count, 1U);
    EXPECT_EQ(st.node_count, 6U);  // root + 5 UTF-32 letters
    EXPECT_EQ(st.edge_count, 5U);
    EXPECT_EQ(st.tree_depth, 5U);
    EXPECT_FALSE(st.has_frequency_data);

    const auto single_res = trie.search(u8"مكتبه", opts);
    ASSERT_EQ(single_res.candidates.size(), 1U);
    EXPECT_EQ(single_res.candidates[0].term_utf8, u8"مكتبة");
    EXPECT_FALSE(single_res.candidates[0].frequency.has_value());

    // Duplicate surface forms and normalized collision under Arabic normalization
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
    trie.build(dict, 2U, asb::DistanceMetric::Levenshtein, norm);
    st = trie.statistics();
    EXPECT_EQ(st.entry_count, 5U);
    EXPECT_EQ(st.unique_normalized_count, 2U);
    EXPECT_EQ(st.terminal_node_count, 2U);
    EXPECT_TRUE(st.has_frequency_data);
    EXPECT_TRUE(st.memory_is_estimated);
    EXPECT_GT(st.memory_usage_bytes, sizeof(trie));

    asb::SearchOptions ar_opts;
    ar_opts.max_edit_distance = 1U;
    ar_opts.metric = asb::DistanceMetric::Levenshtein;
    ar_opts.normalize_query = true;
    ar_opts.normalization = norm;
    ar_opts.top_k = 5U;

    const auto res = trie.search(u8"إحمد", ar_opts);
    ASSERT_EQ(res.candidates.size(), 2U);
    EXPECT_EQ(res.candidates[0].term_utf8, u8"أَحْمَد");
    EXPECT_EQ(res.candidates[0].frequency, std::optional<std::uint64_t>(300));
    EXPECT_EQ(res.candidates[1].term_utf8, u8"احمد");
    EXPECT_EQ(res.candidates[1].frequency, std::optional<std::uint64_t>(50));

    // Clear and rebuild
    trie.clear();
    EXPECT_EQ(trie.entry_count(), 0U);
    EXPECT_EQ(trie.statistics().node_count, 0U);
    EXPECT_FALSE(trie.statistics().is_built);

    trie.build({{u8"جامعة", 75}}, 1U, asb::DistanceMetric::Levenshtein);
    EXPECT_EQ(trie.entry_count(), 1U);
    EXPECT_EQ(trie.search(u8"جامعه", ar_opts).candidates.size(), 1U);
}

TEST(TrieLevenshteinSearchTest, RejectsDamerauLevenshteinInvalidUtf8AndPrunesBranches) {
    asb::algorithms::TrieLevenshteinIndex trie;
    const std::vector<asb::DictionaryEntry> dict = {
        {u8"كتاب", 400},
        {u8"كاتب", 300},
        {u8"مكتبة", 350},
        {u8"مدرسة", 250},
        {u8"جامعة", 200},
        {u8"خوارزمية", 150},
        {u8"الجمهورية", 120},
        {u8"مستشفى", 180},
        {u8"برمجة", 220},
        {u8"Arabic", 100},
        {u8"Algorithm", 110},
    };

    EXPECT_THROW(
        trie.build(dict, 2U, asb::DistanceMetric::DamerauLevenshtein),
        std::invalid_argument);

    trie.build(dict, 2U, asb::DistanceMetric::Levenshtein);

    asb::SearchOptions dl_opts;
    dl_opts.metric = asb::DistanceMetric::DamerauLevenshtein;
    dl_opts.max_edit_distance = 1U;
    EXPECT_THROW((void)trie.search(u8"كتب", dl_opts), std::invalid_argument);

    asb::SearchOptions invalid_opts;
    EXPECT_THROW((void)trie.search("\xFF", invalid_opts), std::invalid_argument);

    // Pruning check: searching exact k=0 visits far fewer nodes than total Trie node_count.
    asb::SearchOptions k0_opts;
    k0_opts.max_edit_distance = 0U;
    k0_opts.metric = asb::DistanceMetric::Levenshtein;
    const auto k0_res = trie.search(u8"كتاب", k0_opts);
    ASSERT_EQ(k0_res.candidates.size(), 1U);
    EXPECT_EQ(k0_res.candidates[0].term_utf8, u8"كتاب");
    EXPECT_LT(k0_res.states_visited, trie.statistics().node_count);
    EXPECT_GT(k0_res.branches_pruned, 0U);
}

TEST(TrieLevenshteinOracleParityTest, MatchesBruteForceAndOtherEnginesAcrossDistancesAndNormalizations) {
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
            asb::algorithms::TrieLevenshteinIndex trie;
            asb::algorithms::BkTreeIndex bktree;
            asb::algorithms::SymSpellIndex symspell(7U);

            trie.build(dict, 3U, asb::DistanceMetric::Levenshtein, norm);
            bktree.build(dict, 3U, asb::DistanceMetric::Levenshtein, norm);
            symspell.build(dict, 3U, asb::DistanceMetric::Levenshtein, norm, 7U);

            for (std::uint32_t k = 0U; k <= 3U; ++k) {
                for (const auto& query : queries) {
                    asb::SearchOptions opts;
                    opts.max_edit_distance = k;
                    opts.metric = asb::DistanceMetric::Levenshtein;
                    opts.top_k = 10U;
                    opts.normalize_query = true;
                    opts.normalization = norm;

                    const auto trie_res = trie.search(query, opts);
                    const auto bk_res = bktree.search(query, opts);
                    const auto sym_res = symspell.search(query, opts);
                    const auto oracle = brute_force_levenshtein_oracle(dict, query, opts, norm);

                    ASSERT_EQ(trie_res.candidates.size(), oracle.size())
                        << "k=" << k << " query=" << query;
                    ASSERT_EQ(trie_res.candidates.size(), bk_res.candidates.size());
                    ASSERT_EQ(trie_res.candidates.size(), sym_res.candidates.size());

                    for (std::size_t i = 0U; i < oracle.size(); ++i) {
                        EXPECT_EQ(trie_res.candidates[i].term_utf8, oracle[i].term_utf8);
                        EXPECT_EQ(trie_res.candidates[i].edit_distance, oracle[i].edit_distance);
                        EXPECT_EQ(trie_res.candidates[i].frequency, oracle[i].frequency);
                        EXPECT_EQ(trie_res.candidates[i].term_utf8, bk_res.candidates[i].term_utf8);
                        EXPECT_EQ(trie_res.candidates[i].term_utf8, sym_res.candidates[i].term_utf8);
                    }
                }
            }
        }
    }
}

TEST(TrieLevenshteinBuildTest, BuildAndIncrementalInsertProduceIdenticalNormalizedResults) {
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
        {u8"\u0640", 99},
        {u8"مُسْتَشْفَى", 150},
    };

    asb::algorithms::TrieLevenshteinIndex built_trie;
    built_trie.build(dict, 2U, asb::DistanceMetric::Levenshtein, norm);

    asb::algorithms::TrieLevenshteinIndex inc_trie;
    inc_trie.configure(2U, asb::DistanceMetric::Levenshtein, norm);
    for (const auto& entry : dict) {
        (void)inc_trie.insert(entry);
    }

    EXPECT_EQ(built_trie.entry_count(), 3U);
    EXPECT_EQ(inc_trie.entry_count(), built_trie.entry_count());
    EXPECT_EQ(inc_trie.statistics().unique_normalized_count,
              built_trie.statistics().unique_normalized_count);

    asb::SearchOptions opts;
    opts.max_edit_distance = 1U;
    opts.metric = asb::DistanceMetric::Levenshtein;
    opts.normalize_query = true;
    opts.normalization = norm;
    opts.top_k = 10U;

    for (const auto& q : {std::string(u8"کتاب"), std::string(u8"اداره"), std::string(u8"مستشفي")}) {
        const auto a = built_trie.search(q, opts);
        const auto b = inc_trie.search(q, opts);
        ASSERT_EQ(a.candidates.size(), b.candidates.size());
        for (std::size_t i = 0U; i < a.candidates.size(); ++i) {
            EXPECT_EQ(a.candidates[i].term_utf8, b.candidates[i].term_utf8);
            EXPECT_EQ(a.candidates[i].normalized_term_utf8, b.candidates[i].normalized_term_utf8);
            EXPECT_EQ(a.candidates[i].edit_distance, b.candidates[i].edit_distance);
            EXPECT_EQ(a.candidates[i].frequency, b.candidates[i].frequency);
        }
    }
}
