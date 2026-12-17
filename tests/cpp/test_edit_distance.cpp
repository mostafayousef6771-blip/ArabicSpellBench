#include <gtest/gtest.h>

#include <optional>
#include <string>

#include "asb/edit_distance.hpp"

TEST(EditDistanceTest, HandlesEmptyAndIdenticalStrings) {
    EXPECT_EQ(asb::levenshtein_distance("", ""), 0U);
    EXPECT_EQ(asb::damerau_levenshtein_distance("", ""), 0U);

    EXPECT_EQ(asb::levenshtein_distance(u8"كتاب", ""), 4U);
    EXPECT_EQ(asb::levenshtein_distance("", u8"كتاب"), 4U);
    EXPECT_EQ(asb::damerau_levenshtein_distance(u8"كتاب", ""), 4U);

    EXPECT_EQ(asb::levenshtein_distance(u8"العربية", u8"العربية"), 0U);
    EXPECT_EQ(asb::damerau_levenshtein_distance(u8"العربية", u8"العربية"), 0U);
}

TEST(EditDistanceTest, ComputesCodepointLevelArabicLevenshtein) {
    // Single Arabic letter substitution must be 1, never raw UTF-8 byte delta (2 bytes).
    EXPECT_EQ(asb::levenshtein_distance(u8"كتب", u8"كتف"), 1U);
    EXPECT_EQ(asb::levenshtein_distance(u8"كتاب", u8"كتب"), 1U);
    EXPECT_EQ(asb::levenshtein_distance(u8"كتب", u8"كتاب"), 1U);

    // Mixed Arabic + English
    EXPECT_EQ(asb::levenshtein_distance(u8"Arabic كتاب", u8"Arabic كاتب"), 2U);
    EXPECT_EQ(asb::levenshtein_distance(u8"kitten", u8"sitting"), 3U);
}

TEST(EditDistanceTest, UnrestrictedDamerauLevenshteinHandlesTranspositionsAndTriangleInequality) {
    // Adjacent transposition: "كتب" -> "كبت" is 1 in Damerau-Levenshtein, 2 in Levenshtein.
    EXPECT_EQ(asb::levenshtein_distance(u8"كتب", u8"كبت"), 2U);
    EXPECT_EQ(asb::damerau_levenshtein_distance(u8"كتب", u8"كبت"), 1U);

    // Lowrance-Wagner Unrestricted DL: d("ca", "abc") == 2 (ca -> ac -> abc), whereas OSA == 3.
    EXPECT_EQ(asb::damerau_levenshtein_distance("ca", "abc"), 2U);

    // Triangle inequality check on classic OSA counterexample: d("ca", "abc") <= d("ca", "ac") + d("ac", "abc")
    const auto d_xz = asb::damerau_levenshtein_distance("ca", "abc");
    const auto d_xy = asb::damerau_levenshtein_distance("ca", "ac");
    const auto d_yz = asb::damerau_levenshtein_distance("ac", "abc");
    EXPECT_LE(d_xz, d_xy + d_yz);
}

TEST(EditDistanceTest, BoundedDistanceRespectsMaxThreshold) {
    EXPECT_EQ(asb::levenshtein_distance_bounded(u8"كتب", u8"كتاب", 1U), std::optional<std::uint32_t>(1U));
    EXPECT_EQ(asb::levenshtein_distance_bounded(u8"كتب", u8"كتاب", 0U), std::nullopt);
    EXPECT_EQ(asb::levenshtein_distance_bounded(u8"أ", u8"الجامعة", 2U), std::nullopt);

    EXPECT_EQ(asb::damerau_levenshtein_distance_bounded(u8"كتب", u8"كبت", 1U), std::optional<std::uint32_t>(1U));
    EXPECT_EQ(asb::damerau_levenshtein_distance_bounded(u8"كتب", u8"كبت", 0U), std::nullopt);
    EXPECT_EQ(asb::compute_edit_distance(u8"كتب", u8"كبت", asb::DistanceMetric::DamerauLevenshtein, 2U),
              std::optional<std::uint32_t>(1U));
}
