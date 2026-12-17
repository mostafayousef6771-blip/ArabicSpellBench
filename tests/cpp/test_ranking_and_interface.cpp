#include <gtest/gtest.h>

#include <algorithm>
#include <stdexcept>
#include <vector>

#include "asb/candidate_ranking.hpp"
#include "asb/spell_index_interface.hpp"
#include "bk_tree/bk_tree_index.hpp"
#include "symspell/symspell_index.hpp"
#include "trie_levenshtein/trie_levenshtein_index.hpp"

TEST(CandidateRankingTest, EnforcesDeterministicRankingPolicy) {
    std::vector<asb::Candidate> candidates = {
        {u8"كبت", u8"كبت", 2, 1000},
        {u8"كتب", u8"كتب", 1, 200},
        {u8"كاتب", u8"كاتب", 1, 500},
        {u8"كتف", u8"كتف", 1, std::nullopt},
        {u8"كتي", u8"كتي", 1, 200},
        {u8"كتا", u8"كتا", 1, 200},
    };

    asb::rank_candidates(candidates);
    ASSERT_EQ(candidates.size(), 6U);
    EXPECT_EQ(candidates[0].term_utf8, u8"كاتب");
    EXPECT_EQ(candidates[1].term_utf8, u8"كتا");
    EXPECT_EQ(candidates[2].term_utf8, u8"كتب");
    EXPECT_EQ(candidates[3].term_utf8, u8"كتي");
    EXPECT_EQ(candidates[4].term_utf8, u8"كتف");
    EXPECT_EQ(candidates[5].term_utf8, u8"كبت");

    std::vector<asb::Candidate> reversed = candidates;
    std::reverse(reversed.begin(), reversed.end());
    asb::rank_candidates(reversed, 3U);
    ASSERT_EQ(reversed.size(), 3U);
    EXPECT_EQ(reversed[0].term_utf8, u8"كاتب");
    EXPECT_EQ(reversed[1].term_utf8, u8"كتا");
    EXPECT_EQ(reversed[2].term_utf8, u8"كتب");
}

TEST(CoreInterfaceTest, AllThreeAlgorithmsImplementedAndFunctional) {
    asb::algorithms::BkTreeIndex bk;
    asb::algorithms::SymSpellIndex sym;
    asb::algorithms::TrieLevenshteinIndex trie;

    EXPECT_TRUE(bk.metadata().implemented);
    EXPECT_TRUE(sym.metadata().implemented);
    EXPECT_TRUE(trie.metadata().implemented);

    const std::vector<asb::DictionaryEntry> dict = {{u8"كتاب", std::nullopt}};
    EXPECT_NO_THROW(bk.build(dict, 2, asb::DistanceMetric::Levenshtein));
    EXPECT_NO_THROW(sym.build(dict, 2, asb::DistanceMetric::Levenshtein));
    EXPECT_NO_THROW(trie.build(dict, 2, asb::DistanceMetric::Levenshtein));
}
