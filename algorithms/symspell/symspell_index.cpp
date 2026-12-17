#include "symspell/symspell_index.hpp"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <unordered_set>
#include <utility>

#include "asb/candidate_ranking.hpp"
#include "asb/edit_distance.hpp"
#include "asb/text_normalizer.hpp"
#include "asb/timer.hpp"
#include "asb/utf8_arabic.hpp"

namespace asb::algorithms {
namespace {

constexpr const char* kSymSpellMemoryNotes =
    "Estimated heap & struct footprint: sizeof(SymSpellIndex) + terms.capacity()*sizeof(TermEntry) "
    "+ string/u32string buffers + SurfaceVariant vectors + unordered_map bucket arrays & nodes "
    "(normalized_to_term_id and deletes) + delete bucket uint32_t capacities.";

void collect_deletes_recursive_free(
    const std::u32string& current,
    std::size_t start_pos,
    std::uint32_t remaining_deletes,
    std::unordered_set<std::u32string>& seen,
    std::vector<std::u32string>& out) {
    if (remaining_deletes == 0U || current.empty()) {
        return;
    }

    for (std::size_t pos = start_pos; pos < current.size(); ++pos) {
        std::u32string next;
        next.reserve(current.size() - 1U);
        next.append(current, 0U, pos);
        next.append(current, pos + 1U, current.size() - pos - 1U);

        if (seen.insert(next).second) {
            out.push_back(next);
        }

        if (remaining_deletes > 1U && !next.empty()) {
            collect_deletes_recursive_free(
                next,
                pos,
                remaining_deletes - 1U,
                seen,
                out);
        }
    }
}

void upsert_surface_variant(
    SymSpellIndex::TermEntry& term_entry,
    const DictionaryEntry& entry) {
    for (auto& existing : term_entry.variants) {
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
    term_entry.variants.push_back(SymSpellIndex::SurfaceVariant{
        entry.term_utf8,
        entry.frequency,
    });
}

}  // namespace

SymSpellIndex::SymSpellIndex(std::size_t prefix_length) {
    set_prefix_length(prefix_length);
}

AlgorithmMetadata SymSpellIndex::metadata() const {
    return AlgorithmMetadata{
        AlgorithmType::SymSpell,
        "symspell",
        "SymSpell",
        true,
        "ready",
        {DistanceMetric::Levenshtein},
        "Symmetric-delete spelling correction index over UTF-32 code points. "
        "Supports DistanceMetric::Levenshtein only; Damerau-Levenshtein is explicitly rejected.",
    };
}

AlgorithmType SymSpellIndex::algorithm_type() const noexcept {
    return AlgorithmType::SymSpell;
}

std::string SymSpellIndex::algorithm_name() const {
    return "SymSpell";
}

bool SymSpellIndex::is_metric_supported(DistanceMetric metric) noexcept {
    return metric == DistanceMetric::Levenshtein;
}

std::size_t SymSpellIndex::prefix_length() const noexcept {
    return prefix_length_;
}

void SymSpellIndex::set_prefix_length(std::size_t prefix_length) {
    if (prefix_length == 0U) {
        throw std::invalid_argument("SymSpell prefix_length must be >= 1.");
    }
    prefix_length_ = prefix_length;
}

std::vector<std::u32string> SymSpellIndex::generate_deletes(
    const std::u32string& codepoints,
    std::uint32_t max_edit_distance,
    std::size_t prefix_length) {
    if (prefix_length == 0U) {
        throw std::invalid_argument("SymSpell prefix_length must be >= 1.");
    }
    if (codepoints.empty()) {
        return {};
    }

    const std::size_t effective_len = std::min(codepoints.size(), prefix_length);
    const std::u32string prefix = codepoints.substr(0U, effective_len);

    std::vector<std::u32string> variants;
    std::unordered_set<std::u32string> seen;

    // Include the 0-edit prefix itself so symmetric intersection catches exact
    // prefix matches as well as asymmetric dictionary/query deletions.
    seen.insert(prefix);
    variants.push_back(prefix);

    if (max_edit_distance > 0U) {
        collect_deletes_recursive_free(
            prefix,
            0U,
            max_edit_distance,
            seen,
            variants);
    }

    return variants;
}

std::vector<std::string> SymSpellIndex::generate_deletes_utf8(
    const std::string& utf8_input,
    std::uint32_t max_edit_distance,
    std::size_t prefix_length) {
    const std::u32string u32 = utf8_to_u32(utf8_input);
    const auto u32_deletes = generate_deletes(u32, max_edit_distance, prefix_length);
    std::vector<std::string> out;
    out.reserve(u32_deletes.size());
    for (const auto& item : u32_deletes) {
        out.push_back(u32_to_utf8(item));
    }
    return out;
}

void SymSpellIndex::build(
    const std::vector<DictionaryEntry>& dictionary,
    std::uint32_t max_edit_distance,
    DistanceMetric metric,
    const NormalizationConfig& normalization) {
    build(dictionary, max_edit_distance, metric, normalization, prefix_length_);
}

void SymSpellIndex::build(
    const std::vector<DictionaryEntry>& dictionary,
    std::uint32_t max_edit_distance,
    DistanceMetric metric,
    const NormalizationConfig& normalization,
    std::size_t prefix_length) {
    if (!is_metric_supported(metric)) {
        throw std::invalid_argument(
            "SymSpell supports only 'levenshtein' distance in Phase 06; "
            "'damerau_levenshtein' is rejected because symmetric-delete candidate generation "
            "does not guarantee completeness for unrestricted transpositions.");
    }
    if (prefix_length == 0U) {
        throw std::invalid_argument("SymSpell prefix_length must be >= 1.");
    }

    ScopedTimer timer;
    clear();

    prefix_length_ = prefix_length;
    configured_max_edit_distance_ = max_edit_distance;
    metric_ = metric;
    normalization_ = normalization;

    const TextNormalizer normalizer(normalization_);
    terms_.reserve(dictionary.size());
    normalized_to_term_id_.reserve(dictionary.size());

    for (const auto& entry : dictionary) {
        const std::u32string raw_u32 = utf8_to_u32(entry.term_utf8);
        if (raw_u32.empty()) {
            continue;
        }
        const std::u32string norm_u32 = normalizer.normalize_codepoints(raw_u32);
        if (norm_u32.empty()) {
            continue;
        }
        const std::string norm_utf8 = u32_to_utf8(norm_u32);

        ++inserted_entry_count_;
        if (entry.frequency.has_value()) {
            has_frequency_data_ = true;
        }

        auto existing_it = normalized_to_term_id_.find(norm_utf8);
        if (existing_it != normalized_to_term_id_.end()) {
            upsert_surface_variant(terms_[existing_it->second], entry);
            continue;
        }

        if (terms_.size() >= static_cast<std::size_t>(std::numeric_limits<std::uint32_t>::max())) {
            throw std::runtime_error("SymSpell dictionary exceeds uint32_t term capacity.");
        }
        const auto term_id = static_cast<std::uint32_t>(terms_.size());

        TermEntry term_entry;
        term_entry.normalized_utf8 = norm_utf8;
        term_entry.normalized_u32 = norm_u32;
        term_entry.variants.push_back(SurfaceVariant{entry.term_utf8, entry.frequency});
        terms_.push_back(std::move(term_entry));
        normalized_to_term_id_.emplace(norm_utf8, static_cast<std::size_t>(term_id));

        const std::vector<std::u32string> delete_keys =
            generate_deletes(norm_u32, configured_max_edit_distance_, prefix_length_);

        generated_delete_variants_ += delete_keys.size();

        for (const auto& del_key : delete_keys) {
            auto& bucket = deletes_[del_key];
            // delete_keys is already unique for term_id, and term_id is newly created,
            // so pushing term_id cannot introduce duplicate term associations.
            bucket.push_back(term_id);
            ++delete_association_count_;
            if (bucket.size() > max_bucket_size_) {
                max_bucket_size_ = bucket.size();
            }
        }
    }

    is_built_ = true;
    build_duration_ms_ = timer.elapsed_milliseconds();
}

SearchResult SymSpellIndex::search(
    const std::string& query_utf8,
    const SearchOptions& options) const {
    if (!is_metric_supported(options.metric)) {
        throw std::invalid_argument(
            "SymSpell supports only 'levenshtein' distance in Phase 06; "
            "'damerau_levenshtein' is rejected because symmetric-delete candidate generation "
            "does not guarantee completeness for unrestricted transpositions.");
    }
    if (is_built_ && !terms_.empty() && options.max_edit_distance > configured_max_edit_distance_) {
        throw std::invalid_argument(
            "Search max_edit_distance cannot exceed the SymSpell index build max_edit_distance.");
    }

    // Stage 1: Decode UTF-8 and optionally normalize query via shared TextNormalizer.
    std::u32string query_u32 = utf8_to_u32(query_utf8);
    if (options.normalize_query) {
        const TextNormalizer normalizer(options.normalization);
        query_u32 = normalizer.normalize_codepoints(query_u32);
    }
    const std::string normalized_query_utf8 = u32_to_utf8(query_u32);

    ScopedTimer timer;
    last_search_candidates_evaluated_ = 0U;

    SearchResult result;
    result.query_utf8 = query_utf8;
    result.normalized_query_utf8 = normalized_query_utf8;
    result.algorithm = AlgorithmType::SymSpell;
    result.metric = options.metric;
    result.max_edit_distance = options.max_edit_distance;

    if (options.top_k == 0U) {
        result.elapsed_microseconds = timer.elapsed_microseconds();
        return result;
    }

    if (!terms_.empty() && !query_u32.empty()) {
        // Stage 2: Generate query delete variants up to options.max_edit_distance.
        const std::vector<std::u32string> query_deletes =
            generate_deletes(query_u32, options.max_edit_distance, prefix_length_);

        // Stage 3 & 4: Retrieve candidates from matching delete keys and deduplicate term IDs
        // using query-local storage proportional to encountered candidates (thread-safe).
        std::vector<std::uint32_t> candidate_term_ids;
        std::size_t matched_buckets = 0U;

        for (const auto& q_del : query_deletes) {
            const auto bucket_it = deletes_.find(q_del);
            if (bucket_it == deletes_.end()) {
                continue;
            }
            ++matched_buckets;
            const auto& bucket = bucket_it->second;
            candidate_term_ids.insert(candidate_term_ids.end(), bucket.begin(), bucket.end());
        }

        if (matched_buckets > 1U) {
            std::sort(candidate_term_ids.begin(), candidate_term_ids.end());
            candidate_term_ids.erase(
                std::unique(candidate_term_ids.begin(), candidate_term_ids.end()),
                candidate_term_ids.end());
        }

        // Stage 5 & 6: Verify each unique candidate using actual bounded Levenshtein distance
        // over Unicode code points and discard any exceeding options.max_edit_distance.
        last_search_candidates_evaluated_ = candidate_term_ids.size();
        result.states_visited = query_deletes.size() + candidate_term_ids.size();
        for (const std::uint32_t term_id : candidate_term_ids) {
            const TermEntry& term = terms_[term_id];
            const std::optional<std::uint32_t> dist = levenshtein_distance_bounded(
                term.normalized_u32,
                query_u32,
                options.max_edit_distance);
            if (!dist.has_value()) {
                continue;
            }
            for (const auto& variant : term.variants) {
                result.candidates.push_back(Candidate{
                    variant.term_utf8,
                    term.normalized_utf8,
                    *dist,
                    variant.frequency,
                });
            }
        }
    }

    // Stage 7 & 8: Deterministic ranking and top-k truncation via shared component.
    rank_candidates(result.candidates, options.top_k);
    result.elapsed_microseconds = timer.elapsed_microseconds();
    return result;
}

void SymSpellIndex::clear() noexcept {
    terms_.clear();
    terms_.shrink_to_fit();
    normalized_to_term_id_.clear();
    deletes_.clear();
    inserted_entry_count_ = 0U;
    delete_association_count_ = 0U;
    max_bucket_size_ = 0U;
    generated_delete_variants_ = 0U;
    build_duration_ms_ = 0.0;
    has_frequency_data_ = false;
    is_built_ = false;
    last_search_candidates_evaluated_ = 0U;
}

std::size_t SymSpellIndex::memory_usage_bytes() const noexcept {
    std::size_t total = sizeof(*this);

    total += terms_.capacity() * sizeof(TermEntry);
    for (const auto& term : terms_) {
        total += term.normalized_utf8.capacity();
        total += term.normalized_u32.capacity() * sizeof(char32_t);
        total += term.variants.capacity() * sizeof(SurfaceVariant);
        for (const auto& variant : term.variants) {
            total += variant.term_utf8.capacity();
        }
    }

    total += normalized_to_term_id_.bucket_count() * sizeof(void*);
    for (const auto& kv : normalized_to_term_id_) {
        total += sizeof(void*) + sizeof(std::string) + sizeof(std::size_t);
        total += kv.first.capacity();
    }

    total += deletes_.bucket_count() * sizeof(void*);
    for (const auto& kv : deletes_) {
        total += sizeof(void*) + sizeof(std::u32string) + sizeof(std::vector<std::uint32_t>);
        total += kv.first.capacity() * sizeof(char32_t);
        total += kv.second.capacity() * sizeof(std::uint32_t);
    }

    return total;
}

std::size_t SymSpellIndex::entry_count() const noexcept {
    return inserted_entry_count_;
}

IndexStatistics SymSpellIndex::statistics() const noexcept {
    IndexStatistics stats;
    stats.entry_count = inserted_entry_count_;
    stats.unique_normalized_count = terms_.size();
    stats.prefix_length = prefix_length_;
    stats.delete_key_count = deletes_.size();
    stats.delete_association_count = delete_association_count_;
    stats.max_bucket_size = max_bucket_size_;
    stats.generated_delete_variants = generated_delete_variants_;
    stats.memory_usage_bytes = memory_usage_bytes();
    stats.memory_is_estimated = true;
    stats.memory_calculation_notes = kSymSpellMemoryNotes;
    stats.build_duration_ms = build_duration_ms_;
    stats.max_edit_distance = configured_max_edit_distance_;
    stats.metric = metric_;
    stats.has_frequency_data = has_frequency_data_;
    stats.is_built = is_built_;
    return stats;
}

std::size_t SymSpellIndex::last_search_candidates_evaluated() const noexcept {
    return last_search_candidates_evaluated_;
}

}  // namespace asb::algorithms
