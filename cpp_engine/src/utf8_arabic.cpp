#include "asb/utf8_arabic.hpp"

#include <sstream>
#include <stdexcept>

namespace asb {

bool try_utf8_to_u32(
    const std::string& utf8_input,
    std::u32string& out_codepoints,
    std::string& error_message) noexcept {
    out_codepoints.clear();
    error_message.clear();

    try {
        out_codepoints.reserve(utf8_input.size());
    } catch (...) {
        error_message = "Memory allocation failure while decoding UTF-8";
        return false;
    }

    const std::size_t len = utf8_input.size();
    std::size_t i = 0;

    while (i < len) {
        const auto b0 = static_cast<unsigned char>(utf8_input[i]);
        char32_t cp = 0;
        std::size_t extra_bytes = 0;

        if ((b0 & 0x80U) == 0U) {
            cp = b0;
            extra_bytes = 0;
        } else if ((b0 & 0xE0U) == 0xC0U) {
            cp = b0 & 0x1FU;
            extra_bytes = 1;
        } else if ((b0 & 0xF0U) == 0xE0U) {
            cp = b0 & 0x0FU;
            extra_bytes = 2;
        } else if ((b0 & 0xF8U) == 0xF0U) {
            cp = b0 & 0x07U;
            extra_bytes = 3;
        } else {
            std::ostringstream oss;
            oss << "Invalid UTF-8 leading byte at byte offset " << i;
            error_message = oss.str();
            out_codepoints.clear();
            return false;
        }

        if (i + extra_bytes >= len) {
            std::ostringstream oss;
            oss << "Truncated UTF-8 sequence at byte offset " << i;
            error_message = oss.str();
            out_codepoints.clear();
            return false;
        }

        for (std::size_t k = 1; k <= extra_bytes; ++k) {
            const auto bx = static_cast<unsigned char>(utf8_input[i + k]);
            if ((bx & 0xC0U) != 0x80U) {
                std::ostringstream oss;
                oss << "Invalid UTF-8 continuation byte at byte offset " << (i + k);
                error_message = oss.str();
                out_codepoints.clear();
                return false;
            }
            cp = (cp << 6U) | (bx & 0x3FU);
        }

        // Reject overlong encodings, UTF-16 surrogates, and out-of-range code points.
        if ((extra_bytes == 1U && cp < 0x80U) ||
            (extra_bytes == 2U && cp < 0x800U) ||
            (extra_bytes == 3U && cp < 0x10000U) ||
            (cp >= 0xD800U && cp <= 0xDFFFU) ||
            cp > 0x10FFFFU) {
            std::ostringstream oss;
            oss << "Invalid or overlong Unicode codepoint in UTF-8 input at byte offset " << i;
            error_message = oss.str();
            out_codepoints.clear();
            return false;
        }

        out_codepoints.push_back(cp);
        i += 1U + extra_bytes;
    }

    return true;
}

std::u32string utf8_to_u32(const std::string& utf8_input) {
    std::u32string out;
    std::string error_message;
    if (!try_utf8_to_u32(utf8_input, out, error_message)) {
        throw std::invalid_argument(error_message);
    }
    return out;
}

std::string u32_to_utf8(const std::u32string& codepoints) {
    std::string out;
    out.reserve(codepoints.size() * 2U);

    for (const char32_t cp : codepoints) {
        if (cp <= 0x7FU) {
            out.push_back(static_cast<char>(cp));
        } else if (cp <= 0x7FFU) {
            out.push_back(static_cast<char>(0xC0U | ((cp >> 6U) & 0x1FU)));
            out.push_back(static_cast<char>(0x80U | (cp & 0x3FU)));
        } else if (cp <= 0xFFFFU) {
            if (cp >= 0xD800U && cp <= 0xDFFFU) {
                throw std::invalid_argument("Cannot encode UTF-16 surrogate codepoint");
            }
            out.push_back(static_cast<char>(0xE0U | ((cp >> 12U) & 0x0FU)));
            out.push_back(static_cast<char>(0x80U | ((cp >> 6U) & 0x3FU)));
            out.push_back(static_cast<char>(0x80U | (cp & 0x3FU)));
        } else if (cp <= 0x10FFFFU) {
            out.push_back(static_cast<char>(0xF0U | ((cp >> 18U) & 0x07U)));
            out.push_back(static_cast<char>(0x80U | ((cp >> 12U) & 0x3FU)));
            out.push_back(static_cast<char>(0x80U | ((cp >> 6U) & 0x3FU)));
            out.push_back(static_cast<char>(0x80U | (cp & 0x3FU)));
        } else {
            throw std::invalid_argument("Codepoint exceeds Unicode range (> U+10FFFF)");
        }
    }

    return out;
}

bool has_utf8_bom(const std::string& bytes) noexcept {
    return bytes.size() >= 3U &&
           static_cast<unsigned char>(bytes[0]) == 0xEFU &&
           static_cast<unsigned char>(bytes[1]) == 0xBBU &&
           static_cast<unsigned char>(bytes[2]) == 0xBFU;
}

std::string strip_utf8_bom(const std::string& bytes) {
    if (has_utf8_bom(bytes)) {
        return bytes.substr(3U);
    }
    return bytes;
}

std::size_t utf8_codepoint_length(const std::string& utf8_input) {
    return utf8_to_u32(utf8_input).size();
}

bool is_arabic_codepoint(char32_t cp) noexcept {
    return (cp >= 0x0600U && cp <= 0x06FFU) ||
           (cp >= 0x0750U && cp <= 0x077FU) ||
           (cp >= 0x08A0U && cp <= 0x08FFU);
}

bool is_arabic_letter(char32_t cp) noexcept {
    return (cp >= 0x0621U && cp <= 0x064AU) ||
           (cp >= 0x066EU && cp <= 0x066FU) ||
           (cp >= 0x0671U && cp <= 0x06D3U) ||
           (cp == 0x06D5U) ||
           (cp >= 0x0750U && cp <= 0x077FU) ||
           (cp >= 0x08A0U && cp <= 0x08FFU);
}

bool is_arabic_diacritic(char32_t cp) noexcept {
    return (cp >= 0x0610U && cp <= 0x061AU) ||
           (cp >= 0x064BU && cp <= 0x065FU) ||
           (cp == 0x0670U) ||
           (cp >= 0x06D6U && cp <= 0x06DCU) ||
           (cp >= 0x06DFU && cp <= 0x06E4U) ||
           (cp >= 0x06E7U && cp <= 0x06E8U) ||
           (cp >= 0x06EAU && cp <= 0x06EDU);
}

bool is_tatweel(char32_t cp) noexcept {
    return cp == 0x0640U;
}

bool is_unicode_whitespace(char32_t cp) noexcept {
    if (cp == 0x0020U || (cp >= 0x0009U && cp <= 0x000DU) ||
        (cp >= 0x001CU && cp <= 0x001FU) || cp == 0x0085U ||
        cp == 0x00A0U || cp == 0x1680U ||
        (cp >= 0x2000U && cp <= 0x200AU) || cp == 0x2028U ||
        cp == 0x2029U || cp == 0x202FU || cp == 0x205FU ||
        cp == 0x3000U) {
        return true;
    }
    return false;
}

bool contains_arabic_letters(const std::u32string& codepoints) noexcept {
    for (const char32_t cp : codepoints) {
        if (is_arabic_letter(cp)) {
            return true;
        }
    }
    return false;
}

bool contains_arabic_letters(const std::string& utf8_input) {
    return contains_arabic_letters(utf8_to_u32(utf8_input));
}

}  // namespace asb
