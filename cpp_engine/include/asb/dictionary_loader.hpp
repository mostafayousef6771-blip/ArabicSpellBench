#pragma once

#include <cstddef>
#include <string>
#include <vector>

#include "asb/types.hpp"

namespace asb {

struct DictionaryLoadReport {
    std::vector<DictionaryEntry> entries;
    std::size_t lines_read = 0;
    std::size_t skipped_empty_lines = 0;
    bool bom_stripped = false;
};

/**
 * Load dictionary entries from a UTF-8 file (.jsonl, .tsv, .csv, or .txt).
 *
 * - .jsonl: Expects JSON objects per line with "word" and optional "frequency"
 *   (null or missing frequency remains std::nullopt; never fabricated).
 * - .csv / .tsv: Supports optional header row ("word,frequency") and quoted fields.
 * - .txt: Reads one word per line or "word<whitespace>frequency" when trailing integer.
 *
 * Throws std::runtime_error on unreadable files and std::invalid_argument on
 * malformed UTF-8 or invalid records.
 */
DictionaryLoadReport load_dictionary_file(const std::string& file_path);

}  // namespace asb
