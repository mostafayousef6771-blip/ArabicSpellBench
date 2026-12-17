#include "asb/text_normalizer.hpp"

#include <algorithm>
#include <utility>

#include "asb/utf8_arabic.hpp"

namespace asb {
namespace {

int arabic_combining_class(char32_t cp) noexcept {
    switch (cp) {
        case 0x0618U: return 30;
        case 0x0619U: return 31;
        case 0x061AU: return 32;
        case 0x064BU: return 27;  // Fathatan
        case 0x064CU: return 28;  // Dammatan
        case 0x064DU: return 29;  // Kasratan
        case 0x064EU: return 30;  // Fatha
        case 0x064FU: return 31;  // Damma
        case 0x0650U: return 32;  // Kasra
        case 0x0651U: return 33;  // Shadda
        case 0x0652U: return 34;  // Sukun
        case 0x0653U: return 230; // Maddah above
        case 0x0654U: return 230; // Hamza above
        case 0x0655U: return 220; // Hamza below
        case 0x0656U: return 220; // Subscript Alef
        case 0x0657U: return 230; // Inverted Damma
        case 0x0658U: return 230; // Mark Noon Ghunna
        case 0x0659U: return 230;
        case 0x065AU: return 230;
        case 0x065BU: return 230;
        case 0x065CU: return 220;
        case 0x065DU: return 230;
        case 0x065EU: return 230;
        case 0x065FU: return 220;
        case 0x0670U: return 35;  // Superscript Alef
        default: return 0;
    }
}

void canonical_order_marks(std::u32string& seq) {
    // Stable insertion sort over non-zero canonical combining class runs.
    const std::size_t n = seq.size();
    std::size_t i = 0;
    while (i < n) {
        if (arabic_combining_class(seq[i]) == 0) {
            ++i;
            continue;
        }
        std::size_t j = i + 1U;
        while (j < n && arabic_combining_class(seq[j]) > 0) {
            ++j;
        }
        for (std::size_t k = i + 1U; k < j; ++k) {
            const char32_t key = seq[k];
            const int key_ccc = arabic_combining_class(key);
            std::size_t pos = k;
            while (pos > i && arabic_combining_class(seq[pos - 1U]) > key_ccc) {
                seq[pos] = seq[pos - 1U];
                --pos;
            }
            seq[pos] = key;
        }
        i = j;
    }
}

std::u32string decompose_arabic_canonical(const std::u32string& input) {
    std::u32string out;
    out.reserve(input.size() * 2U);
    for (const char32_t cp : input) {
        switch (cp) {
            case 0x0622U: out.push_back(0x0627U); out.push_back(0x0653U); break; // آ -> ا + ٓ
            case 0x0623U: out.push_back(0x0627U); out.push_back(0x0654U); break; // أ -> ا + ٔ
            case 0x0624U: out.push_back(0x0648U); out.push_back(0x0654U); break; // ؤ -> و + ٔ
            case 0x0625U: out.push_back(0x0627U); out.push_back(0x0655U); break; // إ -> ا + ٕ
            case 0x0626U: out.push_back(0x064AU); out.push_back(0x0654U); break; // ئ -> ي + ٔ
            case 0x06C0U: out.push_back(0x06D5U); out.push_back(0x0654U); break; // ۀ
            case 0x06C2U: out.push_back(0x06C1U); out.push_back(0x0654U); break; // ۂ
            case 0x06D3U: out.push_back(0x06D2U); out.push_back(0x0654U); break; // ۓ
            default: out.push_back(cp); break;
        }
    }
    canonical_order_marks(out);
    return out;
}

char32_t compose_arabic_pair(char32_t base, char32_t mark) noexcept {
    if (base == 0x0627U && mark == 0x0653U) return 0x0622U; // آ
    if (base == 0x0627U && mark == 0x0654U) return 0x0623U; // أ
    if (base == 0x0648U && mark == 0x0654U) return 0x0624U; // ؤ
    if (base == 0x0627U && mark == 0x0655U) return 0x0625U; // إ
    if (base == 0x064AU && mark == 0x0654U) return 0x0626U; // ئ
    if (base == 0x06D5U && mark == 0x0654U) return 0x06C0U; // ۀ
    if (base == 0x06C1U && mark == 0x0654U) return 0x06C2U; // ۂ
    if (base == 0x06D2U && mark == 0x0654U) return 0x06D3U; // ۓ
    return 0;
}

std::u32string compose_arabic_canonical(const std::u32string& decomposed) {
    if (decomposed.empty()) {
        return {};
    }
    std::u32string out;
    out.reserve(decomposed.size());
    out.push_back(decomposed.front());

    std::size_t starter_index = 0U;
    int last_ccc = (arabic_combining_class(decomposed.front()) == 0)
        ? 0
        : arabic_combining_class(decomposed.front());

    for (std::size_t i = 1U; i < decomposed.size(); ++i) {
        const char32_t cp = decomposed[i];
        const int ccc = arabic_combining_class(cp);
        bool composed = false;

        if (starter_index < out.size() &&
            arabic_combining_class(out[starter_index]) == 0 &&
            (last_ccc < ccc || last_ccc == 0)) {
            const char32_t combined = compose_arabic_pair(out[starter_index], cp);
            if (combined != 0) {
                out[starter_index] = combined;
                composed = true;
            }
        }

        if (!composed) {
            out.push_back(cp);
            if (ccc == 0) {
                starter_index = out.size() - 1U;
                last_ccc = 0;
            } else {
                last_ccc = ccc;
            }
        }
    }
    return out;
}

std::u32string apply_unicode_normalization(
    const std::u32string& input,
    UnicodeNormalizationForm form) {
    switch (form) {
        case UnicodeNormalizationForm::None:
            return input;
        case UnicodeNormalizationForm::NFD:
        case UnicodeNormalizationForm::NFKD:
            return decompose_arabic_canonical(input);
        case UnicodeNormalizationForm::NFC:
        case UnicodeNormalizationForm::NFKC:
            return compose_arabic_canonical(decompose_arabic_canonical(input));
    }
    return input;
}

}  // namespace

TextNormalizer::TextNormalizer(NormalizationConfig config)
    : config_(std::move(config)) {}

const NormalizationConfig& TextNormalizer::config() const noexcept {
    return config_;
}

void TextNormalizer::set_config(NormalizationConfig config) {
    config_ = std::move(config);
}

std::u32string TextNormalizer::normalize_codepoints(const std::u32string& input) const {
    // 1. Unicode normalization (matches step 1 in Python normalizer.py)
    std::u32string current = apply_unicode_normalization(input, config_.unicode_normalization);

    // 2-7. Single-pass per-codepoint orthographic rules preserving Python order:
    // strip_tatweel -> strip_diacritics -> normalize_alif -> normalize_alif_maqsura
    // -> normalize_ta_marbuta -> custom_char_map.
    std::u32string transformed;
    transformed.reserve(current.size());

    for (char32_t cp : current) {
        if (config_.strip_tatweel && is_tatweel(cp)) {
            continue;
        }
        if (config_.strip_diacritics && is_arabic_diacritic(cp)) {
            continue;
        }
        if (config_.normalize_alif) {
            if (cp == 0x0622U || cp == 0x0623U || cp == 0x0625U || cp == 0x0671U) {
                cp = 0x0627U;  // bare Alif ا
            }
        }
        if (config_.normalize_alif_maqsura && cp == 0x0649U) {
            cp = 0x064AU;  // Ya ي
        }
        if (config_.normalize_ta_marbuta && cp == 0x0629U) {
            cp = 0x0647U;  // Ha ه
        }
        if (!config_.custom_char_map.empty()) {
            const auto it = config_.custom_char_map.find(cp);
            if (it != config_.custom_char_map.end()) {
                cp = it->second;
            }
        }
        transformed.push_back(cp);
    }

    // 8. Whitespace normalization: collapse whitespace runs to single ' ' and trim edges.
    if (!config_.normalize_whitespace) {
        return transformed;
    }

    std::u32string collapsed;
    collapsed.reserve(transformed.size());
    bool in_space = true;  // true trims leading whitespace automatically
    for (const char32_t cp : transformed) {
        if (is_unicode_whitespace(cp)) {
            if (!in_space) {
                collapsed.push_back(U' ');
                in_space = true;
            }
        } else {
            collapsed.push_back(cp);
            in_space = false;
        }
    }
    if (!collapsed.empty() && collapsed.back() == U' ') {
        collapsed.pop_back();
    }

    return collapsed;
}

std::string TextNormalizer::normalize(const std::string& utf8_input) const {
    const std::u32string input_cp = utf8_to_u32(utf8_input);
    const std::u32string normalized_cp = normalize_codepoints(input_cp);
    return u32_to_utf8(normalized_cp);
}

NormalizedText TextNormalizer::normalize_detailed(const std::string& utf8_input) const {
    const std::u32string input_cp = utf8_to_u32(utf8_input);
    const std::u32string normalized_cp = normalize_codepoints(input_cp);
    NormalizedText result;
    result.original_utf8 = utf8_input;
    result.normalized_utf8 = u32_to_utf8(normalized_cp);
    result.original_codepoint_length = input_cp.size();
    result.normalized_codepoint_length = normalized_cp.size();
    result.contains_arabic = contains_arabic_letters(input_cp);
    return result;
}

std::string normalize_arabic_text(
    const std::string& utf8_input,
    const NormalizationConfig& config) {
    return TextNormalizer(config).normalize(utf8_input);
}

}  // namespace asb
