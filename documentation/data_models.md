# Shared Data Models

Canonical schema alignment across TypeScript (`frontend/types/api.ts`), Python Pydantic v2 (`backend/app/models/schemas.py`), and C++17 (`cpp_engine/include/asb/types.hpp`):

- **AlgorithmId**: `"bk_tree" | "symspell" | "trie_levenshtein"`
- **EditDistanceMetric**: `"levenshtein" | "damerau_levenshtein"`
- **ArabicNormalizationProfile**: Reproducible orthographic toggles (`unicode_normalization`, `normalize_alif`, `normalize_alif_maqsura`, `normalize_ta_marbuta`, `strip_diacritics`, `strip_tatweel`, `normalize_whitespace`)
- **DatasetRecord**: Preserves original `word`, computed `normalized_word`, optional `frequency` (null when absent; never fabricated), optional `source`, and `metadata`
- **DatasetManifest**: Full provenance record including `dataset_id`, `original_file_hash` (SHA-256), optional `source_name`/`source_url`/`license_info`, `processing_report`, `synthetic_errors_summary`, `split_summary`, and `processing_history`
- **DatasetStatistics**: Exact statistics computed from ingested data (`total_records`, `unique_words`, `duplicate_records`, `arabic_word_count`, word length bounds, optional `frequency_summary`)
- **SyntheticErrorRecord**: Explicitly tagged `"synthetic_evaluation_data"` with `correct_word`, `incorrect_word`, `operations_applied`, and `random_seed`
- **ExperimentSpec**: Reproducible experiment descriptor including `max_edit_distance`, `top_k`, `warmup_runs`, `measured_trials`, and `random_seed`
- **BenchmarkTrialResult**: Latency (`mean_query_ms`, `median_query_ms`, `p95_query_ms`, `p99_query_ms`, `index_build_ms`), memory (`peak_rss_bytes`, `index_heap_bytes`), and retrieval accuracy (`top_1_accuracy`, `top_k_accuracy`, `mrr`, `recall_at_max_edit_distance`)
- **C++17 Core Search Types (`cpp_engine/include/asb/types.hpp`, `spell_index_interface.hpp`)**: `NormalizationConfig`, `NormalizedText`, `DistanceMetric`, `DictionaryEntry` (optional frequency), `Candidate`, `SearchOptions`, `SearchResult`, `IndexStatistics`, `AlgorithmMetadata`, and `ISpellCorrectionIndex`
