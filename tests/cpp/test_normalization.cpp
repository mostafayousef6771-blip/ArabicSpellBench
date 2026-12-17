#include <gtest/gtest.h>

#include <stdexcept>
#include <string>

#include "asb/text_normalizer.hpp"

TEST(ArabicNormalizationTest, PreservesOriginalInputSeparately) {
    asb::NormalizationConfig cfg;
    cfg.normalize_alif = true;
    cfg.strip_diacritics = true;

    const asb::TextNormalizer normalizer(cfg);
    const std::string raw = u8"  أَلـكِتَابُ  ";
    const asb::NormalizedText result = normalizer.normalize_detailed(raw);

    EXPECT_EQ(result.original_utf8, raw);
    EXPECT_EQ(result.normalized_utf8, u8"الكتاب");
    EXPECT_TRUE(result.contains_arabic);
    EXPECT_GT(result.original_codepoint_length, result.normalized_codepoint_length);
}

TEST(ArabicNormalizationTest, DefaultConfigMatchesPythonPipeline) {
    // Python defaults: NFC=on, strip_tatweel=true, normalize_whitespace=true, others=false
    const asb::TextNormalizer normalizer;
    EXPECT_EQ(normalizer.normalize(u8"  أَحـمَد  إبراهيم  "), u8"أَحمَد إبراهيم");
    EXPECT_EQ(normalizer.normalize(u8"مَدْرَسَةٌ"), u8"مَدْرَسَةٌ");
}

TEST(ArabicNormalizationTest, IndividualRulesAreIndependent) {
    {
        asb::NormalizationConfig cfg;
        cfg.normalize_alif = true;
        EXPECT_EQ(asb::normalize_arabic_text(u8"أحمد إسلام آمن ٱسم", cfg), u8"احمد اسلام امن اسم");
    }
    {
        asb::NormalizationConfig cfg;
        cfg.normalize_alif_maqsura = true;
        EXPECT_EQ(asb::normalize_arabic_text(u8"على مستشفى موسى", cfg), u8"علي مستشفي موسي");
    }
    {
        asb::NormalizationConfig cfg;
        cfg.normalize_ta_marbuta = true;
        EXPECT_EQ(asb::normalize_arabic_text(u8"مدرسة مكتبة", cfg), u8"مدرسه مكتبه");
    }
    {
        asb::NormalizationConfig cfg;
        cfg.strip_diacritics = true;
        EXPECT_EQ(asb::normalize_arabic_text(u8"العَرَبِيَّةُ الفُصْحَى", cfg), u8"العربية الفصحى");
    }
    {
        asb::NormalizationConfig cfg;
        cfg.strip_tatweel = false;
        EXPECT_EQ(asb::normalize_arabic_text(u8"كتــــاب", cfg), u8"كتــــاب");
    }
    {
        asb::NormalizationConfig cfg;
        cfg.normalize_whitespace = false;
        EXPECT_EQ(asb::normalize_arabic_text(u8"  كتاب  ", cfg), u8"  كتاب  ");
    }
}

TEST(ArabicNormalizationTest, SupportsUnicodeNfcAndNfdAndCustomRules) {
    // Decomposed Alef + Hamza Above -> composed Alef with Hamza Above under NFC
    const std::string decomposed = u8"\u0627\u0654حمد";
    asb::NormalizationConfig nfc_cfg;
    nfc_cfg.unicode_normalization = asb::UnicodeNormalizationForm::NFC;
    EXPECT_EQ(asb::normalize_arabic_text(decomposed, nfc_cfg), u8"أحمد");

    // Custom character replacement rule
    asb::NormalizationConfig custom_cfg;
    custom_cfg.custom_char_map[U'ك'] = U'ک';
    EXPECT_EQ(asb::normalize_arabic_text(u8"كتاب", custom_cfg), u8"کتاب");

    EXPECT_THROW(asb::normalize_arabic_text("\xFF", nfc_cfg), std::invalid_argument);
}
