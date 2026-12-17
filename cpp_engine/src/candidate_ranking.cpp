#include "asb/candidate_ranking.hpp"

#include <algorithm>

namespace asb {

bool compare_candidates(const Candidate& lhs, const Candidate& rhs) noexcept {
    if (lhs.edit_distance != rhs.edit_distance) {
        return lhs.edit_distance < rhs.edit_distance;
    }

    if (lhs.frequency.has_value() != rhs.frequency.has_value()) {
        return lhs.frequency.has_value();
    }

    if (lhs.frequency.has_value() && rhs.frequency.has_value() &&
        *lhs.frequency != *rhs.frequency) {
        return *lhs.frequency > *rhs.frequency;
    }

    if (lhs.term_utf8 != rhs.term_utf8) {
        return lhs.term_utf8 < rhs.term_utf8;
    }

    return lhs.normalized_term_utf8 < rhs.normalized_term_utf8;
}

void rank_candidates(
    std::vector<Candidate>& candidates,
    std::optional<std::uint32_t> top_k) {
    if (top_k.has_value() && *top_k == 0U) {
        candidates.clear();
        return;
    }

    std::sort(candidates.begin(), candidates.end(), compare_candidates);

    if (top_k.has_value() && candidates.size() > *top_k) {
        candidates.resize(*top_k);
    }
}

}  // namespace asb
