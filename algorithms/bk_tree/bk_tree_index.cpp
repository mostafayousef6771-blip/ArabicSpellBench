#include "bk_tree/bk_tree_index.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <utility>

#include "asb/candidate_ranking.hpp"
#include "asb/edit_distance.hpp"
#include "asb/text_normalizer.hpp"
#include "asb/timer.hpp"
#include "asb/utf8_arabic.hpp"

namespace asb::algorithms {
namespace {

constexpr const char* kMemoryFormulaNotes =
    "Estimated heap & struct footprint: sizeof(BkTreeIndex) + nodes.capacity()*sizeof(Node) + "
    "string/u32string buffers + SurfaceVariant vectors + child edge (distance, index) pairs.";

}  // namespace

AlgorithmMetadata BkTreeIndex::metadata() const {
    return AlgorithmMetadata{
        AlgorithmType::BkTree,
        "bk_tree",
        "BK-Tree",
        true,
        "ready",
        {DistanceMetric::Levenshtein, DistanceMetric::DamerauLevenshtein},
        "Metric tree with triangle-inequality pruning over UTF-32 code points. "
        "Supports Levenshtein and Unrestricted Lowrance-Wagner Damerau-Levenshtein.",
    };
}

AlgorithmType BkTreeIndex::algorithm_type() const noexcept {
    return AlgorithmType::BkTree;
}

std::string BkTreeIndex::algorithm_name() const {
    return "BK-Tree";
}

bool BkTreeIndex::is_metric_valid_for_pruning(DistanceMetric metric) noexcept {
    // Both Levenshtein and Unrestricted Lowrance-Wagner Damerau-Levenshtein
    // satisfy non-negativity, identity, symmetry, and the triangle inequality.
    switch (metric) {
        case DistanceMetric::Levenshtein:
        case DistanceMetric::DamerauLevenshtein:
            return true;
    }
    return false;
}

std::uint32_t BkTreeIndex::compute_node_distance(
    const std::u32string& lhs,
    const std::u32string& rhs) const {
    const auto dist = compute_edit_distance(lhs, rhs, metric_, std::nullopt);
    if (!dist.has_value()) {
        throw std::logic_error("Distance computation failed for validated BK-Tree metric.");
    }
    return *dist;
}

void BkTreeIndex::configure(
    std::uint32_t max_edit_distance,
    DistanceMetric metric,
    const NormalizationConfig& normalization) {
    if (!is_metric_valid_for_pruning(metric)) {
        throw std::invalid_argument(
            "Selected edit distance metric does not satisfy triangle inequality for BK-Tree.");
    }
    clear();
    configured_max_edit_distance_ = max_edit_distance;
    metric_ = metric;
    normalization_ = normalization;
    is_built_ = true;
}

void BkTreeIndex::build(
    const std::vector<DictionaryEntry>& dictionary,
    std::uint32_t max_edit_distance,
    DistanceMetric metric,
    const NormalizationConfig& normalization) {
    ScopedTimer timer;
    configure(max_edit_distance, metric, normalization);
    nodes_.reserve(dictionary.size());
    const TextNormalizer normalizer(normalization_);

    for (const auto& entry : dictionary) {
        (void)insert_with_normalizer(entry, normalizer);
    }

    build_duration_ms_ = timer.elapsed_milliseconds();
}

bool BkTreeIndex::insert(const DictionaryEntry& entry) {
    if (!is_built_) {
        configure(configured_max_edit_distance_, metric_, normalization_);
    }
    const TextNormalizer normalizer(normalization_);
    return insert_with_normalizer(entry, normalizer);
}

bool BkTreeIndex::insert_with_normalizer(
    const DictionaryEntry& entry,
    const TextNormalizer& normalizer) {
    // Validate UTF-8 explicitly even if normalization would drop codepoints.
    const std::u32string raw_u32 = utf8_to_u32(entry.term_utf8);
    if (raw_u32.empty()) {
        return false;
    }

    const std::u32string norm_u32 = normalizer.normalize_codepoints(raw_u32);
    if (norm_u32.empty()) {
        return false;
    }
    const std::string norm_utf8 = u32_to_utf8(norm_u32);

    ++inserted_entry_count_;
    if (entry.frequency.has_value()) {
        has_frequency_data_ = true;
    }

    auto upsert_variant = [this, &entry](Node& target) {
        for (auto& existing : target.variants) {
            if (existing.term_utf8 == entry.term_utf8) {
                // Merge exact duplicate terms without inventing or inflating missing frequencies.
                if (entry.frequency.has_value()) {
                    if (!existing.frequency.has_value() ||
                        *entry.frequency > *existing.frequency) {
                        existing.frequency = entry.frequency;
                    }
                }
                return;
            }
        }
        target.variants.push_back(SurfaceVariant{entry.term_utf8, entry.frequency});
        ++unique_surface_count_;
    };

    if (nodes_.empty()) {
        Node root;
        root.normalized_utf8 = norm_utf8;
        root.normalized_u32 = norm_u32;
        root.variants.push_back(SurfaceVariant{entry.term_utf8, entry.frequency});
        nodes_.push_back(std::move(root));
        unique_surface_count_ = 1U;
        tree_depth_ = 1U;
        edge_count_ = 0U;
        return true;
    }

    std::size_t current_idx = 0U;
    std::size_t current_depth = 1U;

    while (true) {
        Node& current = nodes_[current_idx];
        const std::uint32_t dist = compute_node_distance(current.normalized_u32, norm_u32);

        if (dist == 0U) {
            upsert_variant(current);
            return true;
        }

        std::optional<std::size_t> next_idx;
        for (const auto& edge : current.children) {
            if (edge.first == dist) {
                next_idx = edge.second;
                break;
            }
        }

        if (next_idx.has_value()) {
            current_idx = *next_idx;
            ++current_depth;
            continue;
        }

        Node child;
        child.normalized_utf8 = norm_utf8;
        child.normalized_u32 = norm_u32;
        child.variants.push_back(SurfaceVariant{entry.term_utf8, entry.frequency});

        const std::size_t new_idx = nodes_.size();
        nodes_.push_back(std::move(child));
        // Push edge on nodes_[current_idx] after nodes_.push_back to avoid reference invalidation.
        nodes_[current_idx].children.emplace_back(dist, new_idx);

        ++unique_surface_count_;
        ++edge_count_;
        if (current_depth + 1U > tree_depth_) {
            tree_depth_ = current_depth + 1U;
        }
        return true;
    }
}

SearchResult BkTreeIndex::search(
    const std::string& query_utf8,
    const SearchOptions& options) const {
    if (!is_metric_valid_for_pruning(options.metric)) {
        throw std::invalid_argument(
            "Requested edit distance metric is not valid for BK-Tree pruning.");
    }
    if (is_built_ && !nodes_.empty() && options.metric != metric_) {
        throw std::invalid_argument(
            "Search metric must match the metric used to construct BK-Tree child edges.");
    }

    // Validate UTF-8 even when index is empty.
    std::u32string query_u32 = utf8_to_u32(query_utf8);
    if (options.normalize_query) {
        const TextNormalizer normalizer(options.normalization);
        query_u32 = normalizer.normalize_codepoints(query_u32);
    }
    const std::string normalized_query_utf8 = u32_to_utf8(query_u32);

    ScopedTimer timer;
    last_search_nodes_visited_ = 0U;

    SearchResult result;
    result.query_utf8 = query_utf8;
    result.normalized_query_utf8 = normalized_query_utf8;
    result.algorithm = AlgorithmType::BkTree;
    result.metric = options.metric;
    result.max_edit_distance = options.max_edit_distance;

    if (options.top_k == 0U) {
        result.elapsed_microseconds = timer.elapsed_microseconds();
        result.states_visited = last_search_nodes_visited_;
        return result;
    }

    if (!nodes_.empty() && !query_u32.empty()) {
        std::vector<std::size_t> stack;
        stack.reserve(std::max<std::size_t>(tree_depth_, 16U));
        stack.push_back(0U);

        while (!stack.empty()) {
            const std::size_t idx = stack.back();
            stack.pop_back();
            ++last_search_nodes_visited_;

            const Node& node = nodes_[idx];
            const std::uint32_t d = compute_node_distance(node.normalized_u32, query_u32);

            if (d <= options.max_edit_distance) {
                for (const auto& variant : node.variants) {
                    result.candidates.push_back(Candidate{
                        variant.term_utf8,
                        node.normalized_utf8,
                        d,
                        variant.frequency,
                    });
                }
            }

            const std::uint32_t low =
                (d > options.max_edit_distance) ? (d - options.max_edit_distance) : 0U;
            const std::uint32_t max_u32 = std::numeric_limits<std::uint32_t>::max();
            const std::uint32_t high =
                (options.max_edit_distance > max_u32 - d)
                    ? max_u32
                    : (d + options.max_edit_distance);

            for (const auto& edge : node.children) {
                if (edge.first >= low && edge.first <= high) {
                    stack.push_back(edge.second);
                }
            }
        }
    }

    rank_candidates(result.candidates, options.top_k);
    result.elapsed_microseconds = timer.elapsed_microseconds();
    result.states_visited = last_search_nodes_visited_;
    return result;
}

void BkTreeIndex::clear() noexcept {
    nodes_.clear();
    nodes_.shrink_to_fit();
    inserted_entry_count_ = 0U;
    unique_surface_count_ = 0U;
    tree_depth_ = 0U;
    edge_count_ = 0U;
    build_duration_ms_ = 0.0;
    has_frequency_data_ = false;
    is_built_ = false;
    last_search_nodes_visited_ = 0U;
}

std::size_t BkTreeIndex::memory_usage_bytes() const noexcept {
    std::size_t total = sizeof(*this);
    total += nodes_.capacity() * sizeof(Node);

    for (const auto& node : nodes_) {
        total += node.normalized_utf8.capacity();
        total += node.normalized_u32.capacity() * sizeof(char32_t);
        total += node.variants.capacity() * sizeof(SurfaceVariant);
        for (const auto& variant : node.variants) {
            total += variant.term_utf8.capacity();
        }
        total += node.children.capacity() * sizeof(std::pair<std::uint32_t, std::size_t>);
    }

    return total;
}

std::size_t BkTreeIndex::entry_count() const noexcept {
    return inserted_entry_count_;
}

IndexStatistics BkTreeIndex::statistics() const noexcept {
    IndexStatistics stats;
    stats.entry_count = inserted_entry_count_;
    stats.unique_normalized_count = nodes_.size();
    stats.node_count = nodes_.size();
    stats.tree_depth = tree_depth_;
    stats.edge_count = edge_count_;
    stats.memory_usage_bytes = memory_usage_bytes();
    stats.memory_is_estimated = true;
    stats.memory_calculation_notes = kMemoryFormulaNotes;
    stats.build_duration_ms = build_duration_ms_;
    stats.max_edit_distance = configured_max_edit_distance_;
    stats.metric = metric_;
    stats.has_frequency_data = has_frequency_data_;
    stats.is_built = is_built_;
    return stats;
}

std::size_t BkTreeIndex::last_search_nodes_visited() const noexcept {
    return last_search_nodes_visited_;
}

}  // namespace asb::algorithms
