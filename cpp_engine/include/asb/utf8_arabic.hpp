#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace asb {

/**
 * Decode a valid UTF-8 string into Unicode code points (UTF-32).
 * Throws std::invalid_argument on malformed UTF-8 sequences (invalid leading/continuation
 * bytes, truncated sequences, overlong encodings, UTF-16 surrogates, or > U+10FFFF).
 */
std::u32string utf8_to_u32(const std::string& utf8_input);

/**
 * Non-throwing UTF-8 decode helper returning false and a diagnostic reason on invalid input.
 */
bool try_utf8_to_u32(
    const std::string& utf8_input,
    std::u32string& out_codepoints,
    std::string& error_message) noexcept;

/**
 * Encode Unicode code points (UTF-32) back into UTF-8.
 * Throws std::invalid_argument for UTF-16 surrogates or values > U+10FFFF.
 */
std::string u32_to_utf8(const std::u32string& codepoints);

/**
 * Return true if the byte buffer begins with a UTF-8 BOM (0xEF 0xBB 0xBF).
 */
bool has_utf8_bom(const std::string& bytes) noexcept;

/**
 * Strip a leading UTF-8 BOM if present; returns input unchanged otherwise.
 */
std::string strip_utf8_bom(const std::string& bytes);

/**
 * Return the number of Unicode code points in a valid UTF-8 string.
 * Throws std::invalid_argument on malformed UTF-8.
 */
std::size_t utf8_codepoint_length(const std::string& utf8_input);

/**
 * Check whether a Unicode code point belongs to standard Arabic Unicode blocks
 * (Arabic U+0600..U+06FF, Arabic Supplement U+0750..U+077F, Arabic Extended-A U+08A0..U+08FF).
 */
bool is_arabic_codepoint(char32_t cp) noexcept;

/**
 * Check whether a code point is an Arabic letter matching Python ARABIC_LETTER_RE:
 * [U+0621..U+064A, U+066E..U+066F, U+0671..U+06D3, U+06D5, U+0750..U+077F, U+08A0..U+08FF].
 */
bool is_arabic_letter(char32_t cp) noexcept;

/**
 * Check whether a code point is an Arabic tashkeel / Quranic diacritic matching
 * Python ARABIC_DIACRITICS_RE:
 * [U+0610..U+061A, U+064B..U+065F, U+0670, U+06D6..U+06DC, U+06DF..U+06E4,
 *  U+06E7..U+06E8, U+06EA..U+06ED].
 */
bool is_arabic_diacritic(char32_t cp) noexcept;

/**
 * Return true if cp is Arabic Tatweel / Kashida (U+0640).
 */
bool is_tatweel(char32_t cp) noexcept;

/**
 * Return true for ASCII and Unicode whitespace code points matching Python's \s.
 */
bool is_unicode_whitespace(char32_t cp) noexcept;

/**
 * Return true if a UTF-32 string contains at least one Arabic letter code point.
 */
bool contains_arabic_letters(const std::u32string& codepoints) noexcept;

/**
 * Return true if a UTF-8 string contains at least one Arabic letter code point.
 * Throws std::invalid_argument on malformed UTF-8.
 */
bool contains_arabic_letters(const std::string& utf8_input);

}  // namespace asb
