#pragma once

#include <cstdint>
#include <optional>
#include <string>

#include "asb/types.hpp"

namespace asb {

/**
 * Standard Levenshtein edit distance (insertion=1, deletion=1, substitution=1)
 * computed over Unicode code points (UTF-32) with O(min(m, n)) rolling memory.
 */
std::uint32_t levenshtein_distance(
    const std::u32string& source,
    const std::u32string& target);

/**
 * UTF-8 convenience overload for Levenshtein distance.
 * Decodes both inputs into Unicode code points; throws std::invalid_argument on malformed UTF-8.
 */
std::uint32_t levenshtein_distance(
    const std::string& source_utf8,
    const std::string& target_utf8);

/**
 * Thresholded Levenshtein distance with length-difference pruning and row-minimum
 * early termination. Returns std::nullopt if the true distance exceeds max_distance.
 */
std::optional<std::uint32_t> levenshtein_distance_bounded(
    const std::u32string& source,
    const std::u32string& target,
    std::uint32_t max_distance);

std::optional<std::uint32_t> levenshtein_distance_bounded(
    const std::string& source_utf8,
    const std::string& target_utf8,
    std::uint32_t max_distance);

/**
 * True (Unrestricted) Damerau-Levenshtein edit distance computed via the
 * Lowrance-Wagner algorithm over Unicode code points.
 *
 * Variant specification:
 * - Unrestricted Lowrance-Wagner (NOT Restricted Optimal String Alignment / OSA).
 * - Adjacent transpositions have cost 1 and substrings may be edited multiple times
 *   (e.g., d("ca", "abc") == 2 rather than OSA's 3).
 * - Preserves the metric triangle inequality required by BK-Tree metric pruning.
 */
std::uint32_t damerau_levenshtein_distance(
    const std::u32string& source,
    const std::u32string& target);

/**
 * UTF-8 convenience overload for Unrestricted Damerau-Levenshtein distance.
 * Throws std::invalid_argument on malformed UTF-8.
 */
std::uint32_t damerau_levenshtein_distance(
    const std::string& source_utf8,
    const std::string& target_utf8);

/**
 * Thresholded Unrestricted Damerau-Levenshtein distance.
 * Performs fast length-difference pruning and returns std::nullopt if distance > max_distance.
 */
std::optional<std::uint32_t> damerau_levenshtein_distance_bounded(
    const std::u32string& source,
    const std::u32string& target,
    std::uint32_t max_distance);

std::optional<std::uint32_t> damerau_levenshtein_distance_bounded(
    const std::string& source_utf8,
    const std::string& target_utf8,
    std::uint32_t max_distance);

/**
 * Dispatch helper for computing either Levenshtein or Damerau-Levenshtein distance,
 * optionally bounded by max_distance.
 */
std::optional<std::uint32_t> compute_edit_distance(
    const std::u32string& source,
    const std::u32string& target,
    DistanceMetric metric,
    std::optional<std::uint32_t> max_distance = std::nullopt);

std::optional<std::uint32_t> compute_edit_distance(
    const std::string& source_utf8,
    const std::string& target_utf8,
    DistanceMetric metric,
    std::optional<std::uint32_t> max_distance = std::nullopt);

}  // namespace asb
