#pragma once

#include <string>

namespace asb::json {

/**
 * Escape and quote a UTF-8 string according to RFC 8259 JSON rules.
 * Preserves valid multi-byte UTF-8 characters unescaped while escaping
 * quotes, backslashes, and ASCII control characters (< 0x20).
 */
std::string quote(const std::string& utf8_value);

/**
 * Format a boolean as JSON "true" or "false".
 */
const char* boolean(bool value) noexcept;

/**
 * Build a single-line structured JSON error payload.
 */
std::string format_error(const std::string& code, const std::string& message);

}  // namespace asb::json
