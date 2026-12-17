#include "trie_levenshtein/trie_levenshtein_index.hpp"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <utility>

#include "asb/candidate_ranking.hpp"
#include "asb/text_normalizer.hpp"
#include "asb/timer.hpp"
#include "asb/utf8_arabic.hpp"

namespace asb::algorithms {
namespace {

constexpr const char* kTrieMemoryNotes =
    "Estimated heap & struct footprint: sizeof(TrieLevenshteinIndex) + nodes.capacity()*sizeof(TrieNode) "
    "+ per-node child edge (char32_t, uint32_t) capacities + terminal normalized_utf8/SurfaceVariant capacities.";

void upsert_surface_variant(
    TrieLevenshteinIndex::TrieNode& terminal_node,
    const DictionaryEntry& entry) {
    for (auto& existing : terminal_node.variants) {
        if (existing.term_utf8 == entry.term_utf8) {
            if (entry.frequency.has_value()) {
                if (!existing.frequency.has_value() ||
                    *entry.frequency > *existing.frequency) {
                    existing.frequency = entry.frequency;
                }
            }
            return;
        }
    }
    terminal_node.variants.push_back(TrieLevenshteinIndex::SurfaceVariant{
        entry.term_utf8,
        entry.frequency,
    });
}

}  // namespace

std::size_t LevenshteinAutomaton::StateHash::operator()(
    const std::vector<std::uint32_t>& vec) const noexcept {
    std::size_t seed = vec.size();
    for (const std::uint32_t val : vec) {
        seed ^= static_cast<std::size_t>(val) + 0x9e3779b9U + (seed << 6U) + (seed >> 2U);
    }
    return seed;
}

LevenshteinAutomaton::LevenshteinAutomaton(
    const std::u32string& query_u32,
    std::uint32_t max_edit_distance)
    : query_u32_(query_u32),
      max_edit_distance_(max_edit_distance),
      cap_(max_edit_distance < std::numeric_limits<std::uint32_t>::max()
               ? max_edit_distance + 1U
               : std::numeric_limits<std::uint32_t>::max()) {
    // Equivalence class 0 is reserved for any code point not present in query_u32_.
    class_representative_.push_back(U'\0');
    for (const char32_t ch : query_u32_) {
        if (char_classes_.find(ch) == char_classes_.end()) {
            const auto cls_id = static_cast<std::uint32_t>(class_representative_.size());
            char_classes_.emplace(ch, cls_id);
            class_representative_.push_back(ch);
        }
    }
    alphabet_stride_ = class_representative_.size();

    // Initial DP frontier for empty trie prefix against query[0..m-1].
    std::vector<std::uint32_t> init_state(query_u32_.size() + 1U, cap_);
    for (std::size_t j = 0U; j <= query_u32_.size(); ++j) {
        init_state[j] = (j <= static_cast<std::size_t>(max_edit_distance_))
            ? static_cast<std::uint32_t>(j)
            : cap_;
    }
    (void)intern_state(std::move(init_state));
}

std::uint32_t LevenshteinAutomaton::classify(char32_t ch) const noexcept {
    const auto it = char_classes_.find(ch);
    if (it == char_classes_.end()) {
        return 0U;
    }
    return it->second;
}

LevenshteinAutomaton::StateId LevenshteinAutomaton::intern_state(
    std::vector<std::uint32_t> vec) {
    const auto existing = state_intern_.find(vec);
    if (existing != state_intern_.end()) {
        return existing->second;
    }

    if (states_.size() >= static_cast<std::size_t>(kInvalidState)) {
        throw std::runtime_error("LevenshteinAutomaton exceeded maximum DFA state capacity.");
    }

    const auto new_id = static_cast<StateId>(states_.size());
    std::uint32_t min_val = cap_;
    for (const std::uint32_t v : vec) {
        if (v < min_val) {
            min_val = v;
        }
    }
    const std::uint32_t accept_dist = vec.back();
    const bool live = (min_val <= max_edit_distance_);
    const bool accepting = (accept_dist <= max_edit_distance_);

    state_intern_.emplace(vec, new_id);
    states_.push_back(std::move(vec));
    state_live_.push_back(live ? 1U : 0U);
    state_accepting_.push_back(accepting ? 1U : 0U);
    state_distances_.push_back(accept_dist);
    transition_table_.resize(states_.size() * alphabet_stride_, kInvalidState);
    return new_id;
}

LevenshteinAutomaton::StateId LevenshteinAutomaton::initial_state() const noexcept {
    return 0U;
}

std::uint32_t LevenshteinAutomaton::max_edit_distance() const noexcept {
    return max_edit_distance_;
}

std::size_t LevenshteinAutomaton::query_length() const noexcept {
    return query_u32_.size();
}

LevenshteinAutomaton::StateId LevenshteinAutomaton::step(
    StateId state_id,
    char32_t ch) {
    if (state_id >= states_.size()) {
        throw std::out_of_range("LevenshteinAutomaton::step invalid state_id.");
    }

    const std::uint32_t cls = classify(ch);
    const std::size_t slot =
        static_cast<std::size_t>(state_id) * alphabet_stride_ + static_cast<std::size_t>(cls);
    const StateId cached = transition_table_[slot];
    if (cached != kInvalidState) {
        return cached;
    }

    // Copy pointer/vector carefully; do not hold reference across intern_state().
    const std::size_t m = query_u32_.size();
    std::vector<std::uint32_t> next(m + 1U, cap_);
    const std::vector<std::uint32_t>& cur = states_[state_id];

    next[0] = (cur[0] < cap_) ? std::min(cur[0] + 1U, cap_) : cap_;
    for (std::size_t j = 1U; j <= m; ++j) {
        const std::uint32_t sub_cost = (query_u32_[j - 1U] == ch) ? 0U : 1U;
        const std::uint32_t ins_cost = (next[j - 1U] < cap_) ? (next[j - 1U] + 1U) : cap_;
        const std::uint32_t del_cost = (cur[j] < cap_) ? (cur[j] + 1U) : cap_;
        const std::uint32_t rep_cost = (cur[j - 1U] < cap_) ? (cur[j - 1U] + sub_cost) : cap_;
        next[j] = std::min({ins_cost, del_cost, rep_cost, cap_});
    }

    const StateId target = intern_state(std::move(next));
    // Recompute slot directly on transition_table_ after intern_state resize.
    transition_table_[slot] = target;
    return target;
}

bool LevenshteinAutomaton::is_live(StateId state_id) const noexcept {
    return state_id < state_live_.size() && state_live_[state_id] != 0U;
}

bool LevenshteinAutomaton::is_accepting(StateId state_id) const noexcept {
    return state_id < state_accepting_.size() && state_accepting_[state_id] != 0U;
}

std::uint32_t LevenshteinAutomaton::distance(StateId state_id) const noexcept {
    if (state_id >= state_distances_.size()) {
        return cap_;
    }
    return state_distances_[state_id];
}

const std::vector<std::uint32_t>& LevenshteinAutomaton::state_vector(StateId state_id) const {
    return states_.at(state_id);
}

std::size_t LevenshteinAutomaton::materialized_state_count() const noexcept {
    return states_.size();
}

std::optional<std::uint32_t> TrieLevenshteinIndex::TrieNode::find_child(char32_t cp) const noexcept {
    const auto it = std::lower_bound(
        children.begin(),
        children.end(),
        cp,
        [](const std::pair<char32_t, std::uint32_t>& edge, char32_t key) {
            return edge.first < key;
        });
    if (it != children.end() && it->first == cp) {
        return it->second;
    }
    return std::nullopt;
}

AlgorithmMetadata TrieLevenshteinIndex::metadata() const {
    return AlgorithmMetadata{
        AlgorithmType::TrieLevenshtein,
        "trie_levenshtein",
        "Trie + Levenshtein Automaton",
        true,
        "ready",
        {DistanceMetric::Levenshtein},
        "Unicode codepoint Prefix Trie traversed synchronously with a lazy deterministic "
        "Levenshtein Automaton. Supports DistanceMetric::Levenshtein only.",
    };
}

AlgorithmType TrieLevenshteinIndex::algorithm_type() const noexcept {
    return AlgorithmType::TrieLevenshtein;
}

std::string TrieLevenshteinIndex::algorithm_name() const {
    return "Trie + Levenshtein Automaton";
}

bool TrieLevenshteinIndex::is_metric_supported(DistanceMetric metric) noexcept {
    return metric == DistanceMetric::Levenshtein;
}

void TrieLevenshteinIndex::configure(
    std::uint32_t max_edit_distance,
    DistanceMetric metric,
    const NormalizationConfig& normalization) {
    if (!is_metric_supported(metric)) {
        throw std::invalid_argument(
            "Trie + Levenshtein Automaton supports only 'levenshtein' distance; "
            "'damerau_levenshtein' is rejected because standard Levenshtein automaton "
            "transitions do not model transpositions.");
    }
    clear();
    configured_max_edit_distance_ = max_edit_distance;
    metric_ = metric;
    normalization_ = normalization;
    // Root node at index 0 represents empty prefix.
    nodes_.emplace_back();
    is_built_ = true;
}

void TrieLevenshteinIndex::build(
    const std::vector<DictionaryEntry>& dictionary,
    std::uint32_t max_edit_distance,
    DistanceMetric metric,
    const NormalizationConfig& normalization) {
    ScopedTimer timer;
    configure(max_edit_distance, metric, normalization);

    // Reserve heuristic node capacity to reduce vector reallocations on medium/large corpora.
    nodes_.reserve(std::max<std::size_t>(1U, dictionary.size() * 2U));
    const TextNormalizer normalizer(normalization_);

    for (const auto& entry : dictionary) {
        (void)insert_with_normalizer(entry, normalizer);
    }

    build_duration_ms_ = timer.elapsed_milliseconds();
}

bool TrieLevenshteinIndex::insert(const DictionaryEntry& entry) {
    if (!is_built_ || nodes_.empty()) {
        configure(configured_max_edit_distance_, metric_, normalization_);
    }
    const TextNormalizer normalizer(normalization_);
    return insert_with_normalizer(entry, normalizer);
}

bool TrieLevenshteinIndex::insert_with_normalizer(
    const DictionaryEntry& entry,
    const TextNormalizer& normalizer) {
    // Validate UTF-8 explicitly even if normalization removes all characters.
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

    std::size_t current_idx = 0U;
    std::size_t depth = 0U;

    for (const char32_t cp : norm_u32) {
        ++depth;
        auto& children = nodes_[current_idx].children;
        const auto it = std::lower_bound(
            children.begin(),
            children.end(),
            cp,
            [](const std::pair<char32_t, std::uint32_t>& edge, char32_t key) {
                return edge.first < key;
            });
        if (it != children.end() && it->first == cp) {
            current_idx = static_cast<std::size_t>(it->second);
            continue;
        }

        if (nodes_.size() >= static_cast<std::size_t>(std::numeric_limits<std::uint32_t>::max())) {
            throw std::runtime_error("TrieLevenshteinIndex exceeded uint32_t node capacity.");
        }
        const auto new_idx = static_cast<std::uint32_t>(nodes_.size());
        const std::size_t insert_offset = static_cast<std::size_t>(it - children.begin());
        nodes_[current_idx].children.insert(
            nodes_[current_idx].children.begin() + static_cast<std::ptrdiff_t>(insert_offset),
            std::make_pair(cp, new_idx));
        nodes_.emplace_back();
        ++edge_count_;
        current_idx = static_cast<std::size_t>(new_idx);
    }

    if (depth > max_depth_) {
        max_depth_ = depth;
    }

    TrieNode& terminal = nodes_[current_idx];
    if (!terminal.is_terminal) {
        terminal.is_terminal = true;
        terminal.normalized_utf8 = norm_utf8;
        ++unique_normalized_count_;
    }
    upsert_surface_variant(terminal, entry);
    return true;
}

SearchResult TrieLevenshteinIndex::search(
    const std::string& query_utf8,
    const SearchOptions& options) const {
    if (!is_metric_supported(options.metric)) {
        throw std::invalid_argument(
            "Trie + Levenshtein Automaton supports only 'levenshtein' distance; "
            "'damerau_levenshtein' is rejected because standard Levenshtein automaton "
            "transitions do not model transpositions.");
    }

    // Validate UTF-8 unconditionally even if index is empty.
    std::u32string query_u32 = utf8_to_u32(query_utf8);
    if (options.normalize_query) {
        const TextNormalizer normalizer(options.normalization);
        query_u32 = normalizer.normalize_codepoints(query_u32);
    }
    const std::string normalized_query_utf8 = u32_to_utf8(query_u32);

    ScopedTimer timer;
    last_search_states_visited_ = 0U;
    last_search_transitions_evaluated_ = 0U;
    last_search_branches_pruned_ = 0U;

    SearchResult result;
    result.query_utf8 = query_utf8;
    result.normalized_query_utf8 = normalized_query_utf8;
    result.algorithm = AlgorithmType::TrieLevenshtein;
    result.metric = options.metric;
    result.max_edit_distance = options.max_edit_distance;

    if (is_built_ && unique_normalized_count_ > 0U && !nodes_.empty() && !query_u32.empty()) {
        LevenshteinAutomaton automaton(query_u32, options.max_edit_distance);

        struct StackFrame {
            std::size_t trie_node_idx;
            LevenshteinAutomaton::StateId automaton_state_id;
        };

        std::vector<StackFrame> stack;
        stack.reserve(std::max<std::size_t>(max_depth_ + 4U, 32U));
        stack.push_back(StackFrame{0U, automaton.initial_state()});

        while (!stack.empty()) {
            const StackFrame frame = stack.back();
            stack.pop_back();
            ++last_search_states_visited_;

            const TrieNode& node = nodes_[frame.trie_node_idx];
            if (node.is_terminal && automaton.is_accepting(frame.automaton_state_id)) {
                const std::uint32_t dist = automaton.distance(frame.automaton_state_id);
                for (const auto& variant : node.variants) {
                    result.candidates.push_back(Candidate{
                        variant.term_utf8,
                        node.normalized_utf8,
                        dist,
                        variant.frequency,
                    });
                }
            }

            // Traverse children in reverse so popped LIFO order remains deterministic ascending.
            for (auto it = node.children.rbegin(); it != node.children.rend(); ++it) {
                ++last_search_transitions_evaluated_;
                const LevenshteinAutomaton::StateId next_state =
                    automaton.step(frame.automaton_state_id, it->first);
                if (!automaton.is_live(next_state)) {
                    ++last_search_branches_pruned_;
                    continue;
                }
                stack.push_back(StackFrame{
                    static_cast<std::size_t>(it->second),
                    next_state,
                });
            }
        }
    }

    rank_candidates(result.candidates, options.top_k);
    result.elapsed_microseconds = timer.elapsed_microseconds();
    result.states_visited = last_search_states_visited_;
    result.transitions_evaluated = last_search_transitions_evaluated_;
    result.branches_pruned = last_search_branches_pruned_;
    return result;
}

void TrieLevenshteinIndex::clear() noexcept {
    nodes_.clear();
    nodes_.shrink_to_fit();
    inserted_entry_count_ = 0U;
    unique_normalized_count_ = 0U;
    edge_count_ = 0U;
    max_depth_ = 0U;
    build_duration_ms_ = 0.0;
    has_frequency_data_ = false;
    is_built_ = false;
    last_search_states_visited_ = 0U;
    last_search_transitions_evaluated_ = 0U;
    last_search_branches_pruned_ = 0U;
}

std::size_t TrieLevenshteinIndex::memory_usage_bytes() const noexcept {
    std::size_t total = sizeof(*this);
    total += nodes_.capacity() * sizeof(TrieNode);
    for (const auto& node : nodes_) {
        total += node.children.capacity() * sizeof(std::pair<char32_t, std::uint32_t>);
        total += node.normalized_utf8.capacity();
        total += node.variants.capacity() * sizeof(SurfaceVariant);
        for (const auto& variant : node.variants) {
            total += variant.term_utf8.capacity();
        }
    }
    return total;
}

std::size_t TrieLevenshteinIndex::entry_count() const noexcept {
    return inserted_entry_count_;
}

IndexStatistics TrieLevenshteinIndex::statistics() const noexcept {
    IndexStatistics stats;
    stats.entry_count = inserted_entry_count_;
    stats.unique_normalized_count = unique_normalized_count_;
    stats.node_count = nodes_.size();
    stats.tree_depth = max_depth_;
    stats.edge_count = edge_count_;
    stats.terminal_node_count = unique_normalized_count_;
    stats.memory_usage_bytes = memory_usage_bytes();
    stats.memory_is_estimated = true;
    stats.memory_calculation_notes = kTrieMemoryNotes;
    stats.build_duration_ms = build_duration_ms_;
    stats.max_edit_distance = configured_max_edit_distance_;
    stats.metric = metric_;
    stats.has_frequency_data = has_frequency_data_;
    stats.is_built = is_built_;
    return stats;
}

std::size_t TrieLevenshteinIndex::last_search_states_visited() const noexcept {
    return last_search_states_visited_;
}

std::size_t TrieLevenshteinIndex::last_search_transitions_evaluated() const noexcept {
    return last_search_transitions_evaluated_;
}

std::size_t TrieLevenshteinIndex::last_search_branches_pruned() const noexcept {
    return last_search_branches_pruned_;
}

}  // namespace asb::algorithms
