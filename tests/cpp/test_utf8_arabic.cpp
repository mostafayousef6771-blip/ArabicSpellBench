#include <gtest/gtest.h>

#include <stdexcept>
#include <string>

#include "asb/utf8_arabic.hpp"

TEST(Utf8ArabicTest, RoundTripsArabicWordWithDiacritics) {
    const std::string arabic = u8"العَرَبِيَّة";
    const std::u32string codepoints = asb::utf8_to_u32(arabic);
    EXPECT_GT(codepoints.size(), 5U);
    EXPECT_TRUE(asb::is_arabic_codepoint(codepoints.front()));
    EXPECT_TRUE(asb::contains_arabic_letters(arabic));
    EXPECT_EQ(asb::u32_to_utf8(codepoints), arabic);
}

TEST(Utf8ArabicTest, HandlesEmptyAndMixedArabicEnglish) {
    EXPECT_TRUE(asb::utf8_to_u32("").empty());
    EXPECT_EQ(asb::u32_to_utf8(U""), "");
    EXPECT_FALSE(asb::contains_arabic_letters(""));
    EXPECT_FALSE(asb::contains_arabic_letters("SpellBench"));

    const std::string mixed = u8"ArabicSpellBench العربية 2026";
    const std::u32string cps = asb::utf8_to_u32(mixed);
    EXPECT_EQ(asb::u32_to_utf8(cps), mixed);
    EXPECT_TRUE(asb::contains_arabic_letters(cps));
    EXPECT_EQ(asb::utf8_codepoint_length(u8"كتاب"), 4U);
}

TEST(Utf8ArabicTest, RejectsMalformedAndOverlongUtf8) {
    EXPECT_THROW(asb::utf8_to_u32("\xFF\xFE"), std::invalid_argument);
    EXPECT_THROW(asb::utf8_to_u32("\xD8"), std::invalid_argument);        // Truncated 2-byte
    EXPECT_THROW(asb::utf8_to_u32("\xD8\x20"), std::invalid_argument);    // Bad continuation
    EXPECT_THROW(asb::utf8_to_u32("\xC0\xAF"), std::invalid_argument);    // Overlong '/'
    EXPECT_THROW(asb::utf8_to_u32("\xED\xA0\x80"), std::invalid_argument); // UTF-16 surrogate

    std::u32string out;
    std::string err;
    EXPECT_FALSE(asb::try_utf8_to_u32("\xF0\x90\x80", out, err));
    EXPECT_FALSE(err.empty());
    EXPECT_TRUE(out.empty());
}

TEST(Utf8ArabicTest, DetectsAndStripsUtf8Bom) {
    const std::string with_bom = std::string("\xEF\xBB\xBF") + u8"مرحبا";
    EXPECT_TRUE(asb::has_utf8_bom(with_bom));
    EXPECT_EQ(asb::strip_utf8_bom(with_bom), u8"مرحبا");
    EXPECT_FALSE(asb::has_utf8_bom(u8"مرحبا"));
    EXPECT_EQ(asb::strip_utf8_bom(u8"مرحبا"), u8"مرحبا");
}
