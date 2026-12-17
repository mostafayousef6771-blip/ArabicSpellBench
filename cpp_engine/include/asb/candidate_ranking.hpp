#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "asb/types.hpp"

namespace asb {

/**
 * Deterministic candidate ranking comparator:
 * 1. Lowest edit_distance ascending.
 * 2. Frequency availability (entries with real frequency rank ahead of entries without);
 *    when both have frequency data, highest frequency descending.
 * 3. Lexicographical order of term_utf8 ascending as a deterministic tie-breaker.
 */
bool compare_candidates(const Candidate& lhs, const Candidate& rhs) noexcept;

/**
 * Sort candidates deterministically in-place and optionally truncate to top_k.
 * Passing top_k == 0 returns an empty vector.
 */
void rank_candidates(
    std::vector<Candidate>& candidates,
    std::optional<std::uint32_t> top_k = std::nullopt);

}  // namespace asb
