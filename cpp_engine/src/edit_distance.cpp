#include "asb/edit_distance.hpp"

#include <algorithm>
#include <cstddef>
#include <numeric>
#include <unordered_map>
#include <vector>

#include "asb/utf8_arabic.hpp"

namespace asb {
namespace {

std::size_t abs_diff(std::size_t a, std::size_t b) noexcept {
    return (a > b) ? (a - b) : (b - a);
}

std::optional<std::uint32_t> levenshtein_impl(
    const std::u32string& source,
    const std::u32string& target,
    std::optional<std::uint32_t> max_distance) {
    const std::u32string* longer = &source;
    const std::u32string* shorter = &target;
    if (longer->size() < shorter->size()) {
        std::swap(longer, shorter);
    }

    const std::size_t m = longer->size();
    const std::size_t n = shorter->size();

    if (max_distance.has_value() && abs_diff(m, n) > static_cast<std::size_t>(*max_distance)) {
        return std::nullopt;
    }

    if (n == 0U) {
        const auto dist = static_cast<std::uint32_t>(m);
        if (max_distance.has_value() && dist > *max_distance) {
            return std::nullopt;
        }
        return dist;
    }

    if (*longer == *shorter) {
        return 0U;
    }

    std::vector<std::uint32_t> prev(n + 1U);
    std::vector<std::uint32_t> curr(n + 1U);
    std::iota(prev.begin(), prev.end(), 0U);

    for (std::size_t i = 1U; i <= m; ++i) {
        curr[0U] = static_cast<std::uint32_t>(i);
        std::uint32_t row_min = curr[0U];
        const char32_t a_char = (*longer)[i - 1U];

        for (std::size_t j = 1U; j <= n; ++j) {
            const std::uint32_t cost = (a_char == (*shorter)[j - 1U]) ? 0U : 1U;
            const std::uint32_t deletion = prev[j] + 1U;
            const std::uint32_t insertion = curr[j - 1U] + 1U;
            const std::uint32_t substitution = prev[j - 1U] + cost;
            const std::uint32_t cell = std::min({deletion, insertion, substitution});
            curr[j] = cell;
            if (cell < row_min) {
                row_min = cell;
            }
        }

        // Row minimums are monotonically non-decreasing in Levenshtein DP.
        if (max_distance.has_value() && row_min > *max_distance) {
            return std::nullopt;
        }

        std::swap(prev, curr);
    }

    const std::uint32_t result = prev[n];
    if (max_distance.has_value() && result > *max_distance) {
        return std::nullopt;
    }
    return result;
}

std::optional<std::uint32_t> damerau_levenshtein_impl(
    const std::u32string& source,
    const std::u32string& target,
    std::optional<std::uint32_t> max_distance) {
    const std::size_t m = source.size();
    const std::size_t n = target.size();

    if (max_distance.has_value() && abs_diff(m, n) > static_cast<std::size_t>(*max_distance)) {
        return std::nullopt;
    }

    if (m == 0U) {
        const auto dist = static_cast<std::uint32_t>(n);
        if (max_distance.has_value() && dist > *max_distance) {
            return std::nullopt;
        }
        return dist;
    }
    if (n == 0U) {
        const auto dist = static_cast<std::uint32_t>(m);
        if (max_distance.has_value() && dist > *max_distance) {
            return std::nullopt;
        }
        return dist;
    }
    if (source == target) {
        return 0U;
    }

    // Unrestricted Lowrance-Wagner algorithm over (m + 2) x (n + 2) flat table.
    const std::size_t cols = n + 2U;
    const std::uint32_t max_dist_sentinel = static_cast<std::uint32_t>(m + n);
    std::vector<std::uint32_t> dp((m + 2U) * cols, 0U);

    auto at = [&dp, cols](std::size_t row, std::size_t col) -> std::uint32_t& {
        return dp[row * cols + col];
    };

    at(0U, 0U) = max_dist_sentinel;
    for (std::size_t i = 0U; i <= m; ++i) {
        at(i + 1U, 0U) = max_dist_sentinel;
        at(i + 1U, 1U) = static_cast<std::uint32_t>(i);
    }
    for (std::size_t j = 0U; j <= n; ++j) {
        at(0U, j + 1U) = max_dist_sentinel;
        at(1U, j + 1U) = static_cast<std::uint32_t>(j);
    }

    // Track most recent 1-based row index seen for each Unicode code point in source.
    std::unordered_map<char32_t, std::size_t> da;
    da.reserve(m + n);

    for (std::size_t i = 1U; i <= m; ++i) {
        std::size_t db = 0U;  // most recent 1-based column matching source[i-1]
        const char32_t a_char = source[i - 1U];

        for (std::size_t j = 1U; j <= n; ++j) {
            const char32_t b_char = target[j - 1U];
            const auto da_it = da.find(b_char);
            const std::size_t k = (da_it != da.end()) ? da_it->second : 0U;
            const std::size_t l = db;

            std::uint32_t cost = 1U;
            if (a_char == b_char) {
                cost = 0U;
                db = j;
            }

            const std::uint32_t sub = at(i, j) + cost;
            const std::uint32_t ins = at(i + 1U, j) + 1U;
            const std::uint32_t del = at(i, j + 1U) + 1U;
            const std::uint32_t transp =
                at(k, l) +
                static_cast<std::uint32_t>(i - k - 1U) +
                1U +
                static_cast<std::uint32_t>(j - l - 1U);

            at(i + 1U, j + 1U) = std::min({sub, ins, del, transp});
        }

        da[a_char] = i;
    }

    const std::uint32_t result = at(m + 1U, n + 1U);
    if (max_distance.has_value() && result > *max_distance) {
        return std::nullopt;
    }
    return result;
}

}  // namespace

std::uint32_t levenshtein_distance(
    const std::u32string& source,
    const std::u32string& target) {
    return *levenshtein_impl(source, target, std::nullopt);
}

std::uint32_t levenshtein_distance(
    const std::string& source_utf8,
    const std::string& target_utf8) {
    return levenshtein_distance(utf8_to_u32(source_utf8), utf8_to_u32(target_utf8));
}

std::optional<std::uint32_t> levenshtein_distance_bounded(
    const std::u32string& source,
    const std::u32string& target,
    std::uint32_t max_distance) {
    return levenshtein_impl(source, target, max_distance);
}

std::optional<std::uint32_t> levenshtein_distance_bounded(
    const std::string& source_utf8,
    const std::string& target_utf8,
    std::uint32_t max_distance) {
    return levenshtein_distance_bounded(
        utf8_to_u32(source_utf8),
        utf8_to_u32(target_utf8),
        max_distance);
}

std::uint32_t damerau_levenshtein_distance(
    const std::u32string& source,
    const std::u32string& target) {
    return *damerau_levenshtein_impl(source, target, std::nullopt);
}

std::uint32_t damerau_levenshtein_distance(
    const std::string& source_utf8,
    const std::string& target_utf8) {
    return damerau_levenshtein_distance(
        utf8_to_u32(source_utf8),
        utf8_to_u32(target_utf8));
}

std::optional<std::uint32_t> damerau_levenshtein_distance_bounded(
    const std::u32string& source,
    const std::u32string& target,
    std::uint32_t max_distance) {
    return damerau_levenshtein_impl(source, target, max_distance);
}

std::optional<std::uint32_t> damerau_levenshtein_distance_bounded(
    const std::string& source_utf8,
    const std::string& target_utf8,
    std::uint32_t max_distance) {
    return damerau_levenshtein_distance_bounded(
        utf8_to_u32(source_utf8),
        utf8_to_u32(target_utf8),
        max_distance);
}

std::optional<std::uint32_t> compute_edit_distance(
    const std::u32string& source,
    const std::u32string& target,
    DistanceMetric metric,
    std::optional<std::uint32_t> max_distance) {
    switch (metric) {
        case DistanceMetric::Levenshtein:
            return levenshtein_impl(source, target, max_distance);
        case DistanceMetric::DamerauLevenshtein:
            return damerau_levenshtein_impl(source, target, max_distance);
    }
    return std::nullopt;
}

std::optional<std::uint32_t> compute_edit_distance(
    const std::string& source_utf8,
    const std::string& target_utf8,
    DistanceMetric metric,
    std::optional<std::uint32_t> max_distance) {
    return compute_edit_distance(
        utf8_to_u32(source_utf8),
        utf8_to_u32(target_utf8),
        metric,
        max_distance);
}

}  // namespace asb
