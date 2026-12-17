#include "asb/json_utils.hpp"

#include <iomanip>
#include <sstream>

namespace asb::json {

std::string quote(const std::string& utf8_value) {
    std::ostringstream oss;
    oss << '"';
    for (const unsigned char ch : utf8_value) {
        switch (ch) {
            case '"':
                oss << "\\\"";
                break;
            case '\\':
                oss << "\\\\";
                break;
            case '\b':
                oss << "\\b";
                break;
            case '\f':
                oss << "\\f";
                break;
            case '\n':
                oss << "\\n";
                break;
            case '\r':
                oss << "\\r";
                break;
            case '\t':
                oss << "\\t";
                break;
            default:
                if (ch < 0x20U) {
                    oss << "\\u00"
                        << std::hex << std::setw(2) << std::setfill('0')
                        << static_cast<unsigned int>(ch)
                        << std::dec;
                } else {
                    oss << static_cast<char>(ch);
                }
                break;
        }
    }
    oss << '"';
    return oss.str();
}

const char* boolean(bool value) noexcept {
    return value ? "true" : "false";
}

std::string format_error(const std::string& code, const std::string& message) {
    std::ostringstream oss;
    oss << "{\"error\":" << quote(code)
        << ",\"message\":" << quote(message) << "}";
    return oss.str();
}

}  // namespace asb::json
