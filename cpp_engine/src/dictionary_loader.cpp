#include "asb/dictionary_loader.hpp"

#include <algorithm>
#include <cctype>
#include <cerrno>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "asb/utf8_arabic.hpp"

namespace asb {
namespace {

std::string trim_ascii_whitespace(const std::string& s) {
    std::size_t start = 0U;
    while (start < s.size() &&
           (s[start] == ' ' || s[start] == '\t' || s[start] == '\r' || s[start] == '\n')) {
        ++start;
    }
    std::size_t end = s.size();
    while (end > start &&
           (s[end - 1U] == ' ' || s[end - 1U] == '\t' ||
            s[end - 1U] == '\r' || s[end - 1U] == '\n')) {
        --end;
    }
    return s.substr(start, end - start);
}

std::string to_lower_ascii(std::string s) {
    for (char& ch : s) {
        ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    }
    return s;
}

bool parse_optional_uint64(const std::string& raw, std::optional<std::uint64_t>& out) {
    const std::string trimmed = trim_ascii_whitespace(raw);
    if (trimmed.empty()) {
        out = std::nullopt;
        return true;
    }
    const std::string lower = to_lower_ascii(trimmed);
    if (lower == "null" || lower == "none" || lower == "na" || lower == "nan") {
        out = std::nullopt;
        return true;
    }
    if (trimmed[0] == '-' || trimmed[0] == '+') {
        return false;
    }
    for (const char ch : trimmed) {
        if (!std::isdigit(static_cast<unsigned char>(ch))) {
            return false;
        }
    }
    errno = 0;
    char* end_ptr = nullptr;
    const unsigned long long parsed = std::strtoull(trimmed.c_str(), &end_ptr, 10);
    if (errno == ERANGE || end_ptr == trimmed.c_str() || *end_ptr != '\0') {
        return false;
    }
    out = static_cast<std::uint64_t>(parsed);
    return true;
}

std::vector<std::string> split_delimited_line(const std::string& line, char delimiter) {
    std::vector<std::string> fields;
    std::string current;
    bool in_quotes = false;

    for (std::size_t i = 0U; i < line.size(); ++i) {
        const char ch = line[i];
        if (ch == '"') {
            if (in_quotes && i + 1U < line.size() && line[i + 1U] == '"') {
                current.push_back('"');
                ++i;
            } else {
                in_quotes = !in_quotes;
            }
        } else if (ch == delimiter && !in_quotes) {
            fields.push_back(current);
            current.clear();
        } else {
            current.push_back(ch);
        }
    }
    fields.push_back(current);
    return fields;
}

bool skip_json_ws(const std::string& s, std::size_t& pos) {
    while (pos < s.size() &&
           (s[pos] == ' ' || s[pos] == '\t' || s[pos] == '\r' || s[pos] == '\n')) {
        ++pos;
    }
    return pos < s.size();
}

void append_codepoint_utf8(char32_t cp, std::string& out) {
    out += u32_to_utf8(std::u32string(1U, cp));
}

std::string parse_json_string(const std::string& s, std::size_t& pos) {
    if (pos >= s.size() || s[pos] != '"') {
        throw std::invalid_argument("Expected JSON string opening quote");
    }
    ++pos;
    std::string result;
    while (pos < s.size()) {
        const char ch = s[pos++];
        if (ch == '"') {
            return result;
        }
        if (ch == '\\') {
            if (pos >= s.size()) {
                throw std::invalid_argument("Unterminated escape in JSON string");
            }
            const char esc = s[pos++];
            switch (esc) {
                case '"': result.push_back('"'); break;
                case '\\': result.push_back('\\'); break;
                case '/': result.push_back('/'); break;
                case 'b': result.push_back('\b'); break;
                case 'f': result.push_back('\f'); break;
                case 'n': result.push_back('\n'); break;
                case 'r': result.push_back('\r'); break;
                case 't': result.push_back('\t'); break;
                case 'u': {
                    if (pos + 4U > s.size()) {
                        throw std::invalid_argument("Truncated \\uXXXX escape in JSON");
                    }
                    const std::string hex = s.substr(pos, 4U);
                    pos += 4U;
                    char* end_ptr = nullptr;
                    const unsigned long code = std::strtoul(hex.c_str(), &end_ptr, 16);
                    if (end_ptr != hex.c_str() + 4) {
                        throw std::invalid_argument("Invalid \\uXXXX hex escape in JSON");
                    }
                    auto cp = static_cast<char32_t>(code);
                    if (cp >= 0xD800U && cp <= 0xDBFFU) {
                        if (pos + 6U <= s.size() && s[pos] == '\\' && s[pos + 1U] == 'u') {
                            const std::string low_hex = s.substr(pos + 2U, 4U);
                            char* low_end = nullptr;
                            const unsigned long low_code =
                                std::strtoul(low_hex.c_str(), &low_end, 16);
                            if (low_end == low_hex.c_str() + 4 &&
                                low_code >= 0xDC00UL && low_code <= 0xDFFFUL) {
                                pos += 6U;
                                cp = 0x10000U +
                                     (((cp - 0xD800U) << 10U) |
                                      (static_cast<char32_t>(low_code) - 0xDC00U));
                            }
                        }
                    }
                    append_codepoint_utf8(cp, result);
                    break;
                }
                default:
                    throw std::invalid_argument("Unsupported JSON string escape");
            }
        } else {
            result.push_back(ch);
        }
    }
    throw std::invalid_argument("Unterminated JSON string");
}

void skip_json_value(const std::string& s, std::size_t& pos) {
    if (!skip_json_ws(s, pos)) {
        throw std::invalid_argument("Unexpected end of JSON value");
    }
    const char ch = s[pos];
    if (ch == '"') {
        (void)parse_json_string(s, pos);
        return;
    }
    if (ch == '{' || ch == '[') {
        const char open = ch;
        const char close = (open == '{') ? '}' : ']';
        int depth = 0;
        while (pos < s.size()) {
            const char cur = s[pos];
            if (cur == '"') {
                (void)parse_json_string(s, pos);
                continue;
            }
            if (cur == open) {
                ++depth;
            } else if (cur == close) {
                --depth;
                ++pos;
                if (depth == 0) {
                    return;
                }
                continue;
            }
            ++pos;
        }
        throw std::invalid_argument("Unterminated JSON container");
    }
    while (pos < s.size() && s[pos] != ',' && s[pos] != '}' && s[pos] != ']' &&
           s[pos] != ' ' && s[pos] != '\t' && s[pos] != '\r' && s[pos] != '\n') {
        ++pos;
    }
}

DictionaryEntry parse_jsonl_record(const std::string& line, std::size_t line_no) {
    std::size_t pos = 0U;
    if (!skip_json_ws(line, pos) || line[pos] != '{') {
        throw std::invalid_argument(
            "Malformed JSONL record at line " + std::to_string(line_no));
    }
    ++pos;

    std::optional<std::string> word;
    std::optional<std::uint64_t> frequency = std::nullopt;

    while (skip_json_ws(line, pos)) {
        if (line[pos] == '}') {
            ++pos;
            break;
        }
        const std::string key = parse_json_string(line, pos);
        if (!skip_json_ws(line, pos) || line[pos] != ':') {
            throw std::invalid_argument(
                "Malformed JSONL object separator at line " + std::to_string(line_no));
        }
        ++pos;
        if (!skip_json_ws(line, pos)) {
            throw std::invalid_argument(
                "Missing JSONL value at line " + std::to_string(line_no));
        }

        if (key == "word") {
            if (line[pos] != '"') {
                throw std::invalid_argument(
                    "JSONL 'word' must be a string at line " + std::to_string(line_no));
            }
            word = parse_json_string(line, pos);
        } else if (key == "frequency") {
            if (line.compare(pos, 4U, "null") == 0) {
                frequency = std::nullopt;
                pos += 4U;
            } else {
                const std::size_t num_start = pos;
                while (pos < line.size() && line[pos] != ',' && line[pos] != '}' &&
                       line[pos] != ' ' && line[pos] != '\t') {
                    ++pos;
                }
                const std::string token = line.substr(num_start, pos - num_start);
                if (!parse_optional_uint64(token, frequency)) {
                    throw std::invalid_argument(
                        "Invalid integer 'frequency' at line " + std::to_string(line_no));
                }
            }
        } else {
            skip_json_value(line, pos);
        }

        if (!skip_json_ws(line, pos)) {
            throw std::invalid_argument(
                "Unterminated JSONL object at line " + std::to_string(line_no));
        }
        if (line[pos] == ',') {
            ++pos;
            continue;
        }
        if (line[pos] == '}') {
            ++pos;
            break;
        }
        throw std::invalid_argument(
            "Unexpected token in JSONL object at line " + std::to_string(line_no));
    }

    if (!word.has_value()) {
        throw std::invalid_argument(
            "JSONL record missing 'word' at line " + std::to_string(line_no));
    }
    return DictionaryEntry{*word, frequency};
}

std::string file_extension_lower(const std::string& path) {
    const std::size_t slash = path.find_last_of("/\\");
    const std::size_t dot = path.find_last_of('.');
    if (dot == std::string::npos || (slash != std::string::npos && dot < slash)) {
        return "";
    }
    return to_lower_ascii(path.substr(dot));
}

}  // namespace

DictionaryLoadReport load_dictionary_file(const std::string& file_path) {
    std::ifstream in(file_path, std::ios::binary);
    if (!in.is_open()) {
        throw std::runtime_error("Unable to open dictionary file: " + file_path);
    }

    std::ostringstream buffer;
    buffer << in.rdbuf();
    std::string raw_content = buffer.str();

    DictionaryLoadReport report;
    if (has_utf8_bom(raw_content)) {
        raw_content = strip_utf8_bom(raw_content);
        report.bom_stripped = true;
    }

    // Validate full buffer UTF-8 before parsing lines.
    (void)utf8_to_u32(raw_content);

    const std::string ext = file_extension_lower(file_path);
    std::istringstream stream(raw_content);
    std::string line;
    std::size_t line_no = 0U;
    std::size_t word_col = 0U;
    std::optional<std::size_t> freq_col = 1U;
    bool checked_delimited_header = false;

    while (std::getline(stream, line)) {
        ++line_no;
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        ++report.lines_read;

        const std::string trimmed = trim_ascii_whitespace(line);
        if (trimmed.empty()) {
            ++report.skipped_empty_lines;
            continue;
        }

        if (ext == ".jsonl") {
            report.entries.push_back(parse_jsonl_record(trimmed, line_no));
            continue;
        }

        if (ext == ".csv" || ext == ".tsv") {
            const char delim = (ext == ".tsv") ? '\t' : ',';
            const std::vector<std::string> cols = split_delimited_line(line, delim);
            if (!checked_delimited_header) {
                checked_delimited_header = true;
                bool header_detected = false;
                for (std::size_t idx = 0U; idx < cols.size(); ++idx) {
                    const std::string h = to_lower_ascii(trim_ascii_whitespace(cols[idx]));
                    if (h == "word" || h == "term" || h == "token") {
                        word_col = idx;
                        header_detected = true;
                    } else if (h == "frequency" || h == "freq" || h == "count") {
                        freq_col = idx;
                        header_detected = true;
                    }
                }
                if (header_detected) {
                    continue;
                }
            }

            if (word_col >= cols.size()) {
                throw std::invalid_argument(
                    "Missing word column at line " + std::to_string(line_no));
            }
            const std::string word = trim_ascii_whitespace(cols[word_col]);
            if (word.empty()) {
                ++report.skipped_empty_lines;
                continue;
            }
            std::optional<std::uint64_t> freq = std::nullopt;
            if (freq_col.has_value() && *freq_col < cols.size()) {
                if (!parse_optional_uint64(cols[*freq_col], freq)) {
                    throw std::invalid_argument(
                        "Invalid frequency value at line " + std::to_string(line_no));
                }
            }
            report.entries.push_back(DictionaryEntry{word, freq});
            continue;
        }

        // Default .txt format: "<word>" or "<word>\t<freq>" / "<word> <freq>"
        const std::size_t tab_pos = trimmed.find('\t');
        if (tab_pos != std::string::npos) {
            const std::string word = trim_ascii_whitespace(trimmed.substr(0U, tab_pos));
            const std::string freq_str = trim_ascii_whitespace(trimmed.substr(tab_pos + 1U));
            std::optional<std::uint64_t> freq = std::nullopt;
            if (!freq_str.empty() && !parse_optional_uint64(freq_str, freq)) {
                throw std::invalid_argument(
                    "Invalid frequency value at line " + std::to_string(line_no));
            }
            report.entries.push_back(DictionaryEntry{word, freq});
        } else {
            const std::size_t last_space = trimmed.find_last_of(" \t");
            if (last_space != std::string::npos) {
                const std::string tail = trimmed.substr(last_space + 1U);
                std::optional<std::uint64_t> maybe_freq = std::nullopt;
                if (parse_optional_uint64(tail, maybe_freq) && maybe_freq.has_value()) {
                    const std::string head = trim_ascii_whitespace(trimmed.substr(0U, last_space));
                    report.entries.push_back(DictionaryEntry{head, maybe_freq});
                    continue;
                }
            }
            report.entries.push_back(DictionaryEntry{trimmed, std::nullopt});
        }
    }

    return report;
}

}  // namespace asb
