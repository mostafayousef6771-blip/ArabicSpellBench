#pragma once

#include <string>

#include "asb/types.hpp"

namespace asb {

/**
 * Configurable Arabic orthographic normalizer aligned with
 * backend/app/services/dataset_pipeline/normalizer.py.
 *
 * Parity scope note for UnicodeNormalizationForm:
 * - NFC and NFD perform canonical Arabic ordering of combining marks and
 *   Arabic hamza/madda composition/decomposition (e.g., U+0627+U+0654 <-> U+0623).
 * - Full non-Arabic Unicode UCD compatibility tables (NFKC/NFKD across non-Arabic
 *   scripts) are omitted to preserve zero external dependencies in C++17.
 */
class TextNormalizer {
public:
    TextNormalizer() = default;
    explicit TextNormalizer(NormalizationConfig config);

    const NormalizationConfig& config() const noexcept;
    void set_config(NormalizationConfig config);

    /**
     * Normalize a UTF-32 codepoint sequence according to the active configuration.
     */
    std::u32string normalize_codepoints(const std::u32string& input) const;

    /**
     * Normalize a UTF-8 string and return the normalized UTF-8 string.
     * Throws std::invalid_argument on malformed UTF-8 input.
     */
    std::string normalize(const std::string& utf8_input) const;

    /**
     * Normalize a UTF-8 string while explicitly preserving the original string.
     * Throws std::invalid_argument on malformed UTF-8 input.
     */
    NormalizedText normalize_detailed(const std::string& utf8_input) const;

private:
    NormalizationConfig config_{};
};

/**
 * Stateless convenience function mirroring Python normalize_arabic_text().
 */
std::string normalize_arabic_text(
    const std::string& utf8_input,
    const NormalizationConfig& config = {});

}  // namespace asb
