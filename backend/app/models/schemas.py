
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, ConfigDict


# ============================================================
# Common enums
# ============================================================

class AlgorithmId(str, Enum):
    BK_TREE = "bk_tree"
    SYMSPELL = "symspell"
    TRIE_LEVENSHTEIN = "trie_levenshtein"


class EditDistanceMetric(str, Enum):
    LEVENSHTEIN = "levenshtein"
    DAMERAU_LEVENSHTEIN = "damerau_levenshtein"


class ImplementationPhaseStatus(str, Enum):
    READY = "ready"
    SCAFFOLDED = "scaffolded"


class SizePreset(str, Enum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    FULL = "full"
    CUSTOM = "custom"


class QuerySourceMode(str, Enum):
    AUTO = "auto"
    SYNTHETIC_ERRORS = "synthetic_errors"
    TEST_SPLIT = "test_split"
    CORPUS_SAMPLE = "corpus_sample"


class StatisticalTestMode(str, Enum):
    WILCOXON = "wilcoxon"
    PERMUTATION = "permutation"
    BOTH = "both"


# ============================================================
# Error responses
# ============================================================

class ApiErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None


class ApiErrorResponse(BaseModel):
    error: ApiErrorDetail
    request_path: str
    timestamp_utc: datetime


# ============================================================
# Arabic normalization
# ============================================================

class ArabicNormalizationProfile(BaseModel):
    unicode_normalization: str = "NFC"
    normalize_alif: bool = True
    normalize_alif_maqsura: bool = True
    normalize_ta_marbuta: bool = False
    strip_diacritics: bool = True
    strip_tatweel: bool = True
    normalize_whitespace: bool = True


# ============================================================
# Health and readiness
# ============================================================

class DirectoryReadiness(BaseModel):
    name: str
    relative_path: str
    exists: bool


class HealthStatusResponse(BaseModel):
    status: str = "ok"
    service: str = "ArabicSpellBench API"
    version: str
    environment: str
    timestamp_utc: datetime
    cpp_engine_binary_present: bool
    workspace_directories: List[DirectoryReadiness] = Field(
        default_factory=list
    )


class ReadinessResponse(BaseModel):
    ready: bool
    checks: Dict[str, Any] = Field(default_factory=dict)
    message: str


# ============================================================
# System architecture
# ============================================================

class AlgorithmSpec(BaseModel):
    id: AlgorithmId
    display_name: str
    theoretical_complexity_notes: str
    status: ImplementationPhaseStatus
    supported_metrics: List[EditDistanceMetric] = Field(
        default_factory=list
    )


class SystemArchitectureResponse(BaseModel):
    platform_name: str
    phase: str
    scientific_integrity_policy: str
    algorithms: List[AlgorithmSpec]
    dataset_manifests_count: int
    experiment_configs_count: int
    results_files_count: int
    cpp_engine_binary_present: bool


# ============================================================
# Spell checker
# ============================================================

class SpellCheckRequest(BaseModel):
    algorithm: AlgorithmId
    dataset_id: str
    text: str
    max_edit_distance: int = Field(default=2, ge=0, le=4)
    distance_metric: EditDistanceMetric = EditDistanceMetric.LEVENSHTEIN
    top_k: int = Field(default=5, ge=1, le=50)
    normalization_profile: ArabicNormalizationProfile = Field(
        default_factory=ArabicNormalizationProfile
    )
    prefix_length: int = Field(default=7, ge=1, le=64)


class SpellCheckCandidate(BaseModel):
    term: str
    normalized_term: str
    edit_distance: int
    similarity_score: float
    frequency: Optional[int] = None


class SpellCheckTokenResult(BaseModel):
    token: str
    normalized_token: str
    elapsed_ms: float = 0.0
    states_visited: int = 0
    transitions_evaluated: int = 0
    branches_pruned: int = 0
    candidates: List[SpellCheckCandidate] = Field(default_factory=list)


class IndexStatisticsSchema(BaseModel):
    entry_count: int = 0
    unique_normalized_count: int = 0
    node_count: int = 0
    tree_depth: int = 0
    edge_count: int = 0
    terminal_node_count: int = 0
    prefix_length: int = 0
    delete_key_count: int = 0
    delete_association_count: int = 0
    max_bucket_size: int = 0
    generated_delete_variants: int = 0
    memory_usage_bytes: int = 0
    memory_is_estimated: bool = False
    memory_calculation_notes: Optional[str] = None
    build_duration_ms: float = 0.0
    has_frequency_data: bool = False
    is_built: bool = False


class SpellCheckResponse(BaseModel):
    dataset_id: str
    query_tokens: int
    algorithm: AlgorithmId
    distance_metric: EditDistanceMetric
    prefix_length: Optional[int] = None
    elapsed_ms: float
    suggestions: List[SpellCheckTokenResult] = Field(default_factory=list)
    index_statistics: Optional[IndexStatisticsSchema] = None


class SpellCheckAvailabilityResponse(BaseModel):
    cpp_engine_binary_present: bool
    engine_version: Optional[str] = None
    phase: str
    algorithms: Dict[str, Any] = Field(default_factory=dict)
    capabilities: Dict[str, Any] = Field(default_factory=dict)


# ============================================================
# Dataset records and processing
# ============================================================

class DatasetRecord(BaseModel):
    word: str
    normalized_word: str
    frequency: Optional[int] = None
    source: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class FrequencyWordEntry(BaseModel):
    word: str
    frequency: int


class FrequencySummary(BaseModel):
    records_with_frequency: int = 0
    total_frequency_sum: int = 0
    min_frequency: Optional[int] = None
    max_frequency: Optional[int] = None
    mean_frequency: Optional[float] = None
    median_frequency: Optional[float] = None


class DatasetStatistics(BaseModel):
    dataset_id: str
    total_records: int
    unique_words: int
    duplicate_records: int
    arabic_word_count: int
    avg_word_length: float
    min_word_length: int
    max_word_length: int
    invalid_records: int
    has_frequency_data: bool
    frequency_summary: Optional[FrequencySummary] = None
    top_words_by_frequency: List[FrequencyWordEntry] = Field(
        default_factory=list
    )
    length_distribution: Dict[str, int] = Field(default_factory=dict)


class InvalidRecordSample(BaseModel):
    line_number: int
    raw_preview: str
    reason: str


class DatasetProcessingReport(BaseModel):
    total_records: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    duplicate_records: int = 0
    empty_records: int = 0
    non_arabic_records: int = 0
    invalid_frequency_records: int = 0
    bom_detected: bool = False
    integrity_passed: bool = False
    warnings: List[str] = Field(default_factory=list)
    invalid_samples: List[InvalidRecordSample] = Field(
        default_factory=list
    )


# ============================================================
# Synthetic spelling errors
# ============================================================

class SyntheticErrorOperation(str, Enum):
    DELETION = "deletion"
    INSERTION = "insertion"
    TRANSPOSITION = "transposition"
    SUBSTITUTION = "substitution"


class SyntheticErrorRecord(BaseModel):
    data_category: str
    correct_word: str
    incorrect_word: str
    operations_applied: List[SyntheticErrorOperation] = Field(
        default_factory=list
    )
    edit_count: int
    random_seed: int


class SyntheticErrorGenerationRequest(BaseModel):
    error_rate: float = Field(default=0.2, gt=0.0, le=1.0)
    max_errors_per_word: int = Field(default=1, ge=1)
    operations: List[SyntheticErrorOperation] = Field(
        default_factory=lambda: list(SyntheticErrorOperation)
    )
    random_seed: int = 42
    sample_limit: int = Field(default=20, ge=0)


class SyntheticErrorSummary(BaseModel):
    dataset_id: str
    generated_at_utc: datetime
    random_seed: int
    error_rate: float
    max_errors_per_word: int
    operations: List[SyntheticErrorOperation]
    source_unique_words_evaluated: int
    total_pairs_generated: int
    artifact_relative_path: str
    preview_samples: List[SyntheticErrorRecord] = Field(
        default_factory=list
    )


# ============================================================
# Dataset splitting
# ============================================================

class DatasetSplitRequest(BaseModel):
    train_ratio: float = Field(default=0.70, gt=0.0, lt=1.0)
    validation_ratio: float = Field(default=0.15, ge=0.0, lt=1.0)
    test_ratio: float = Field(default=0.15, gt=0.0, lt=1.0)
    random_seed: int = Field(default=42)


class DatasetSplitSummary(BaseModel):
    dataset_id: str
    created_at_utc: datetime
    random_seed: int
    train_ratio: float
    validation_ratio: float
    test_ratio: float
    total_unique_records: int
    train_count: int
    validation_count: int
    test_count: int
    duplicate_leakage_verified_zero: bool
    train_relative_path: str
    validation_relative_path: str
    test_relative_path: str


class SyntheticErrorSplitSummary(BaseModel):
    dataset_id: str
    created_at_utc: datetime
    source_split_random_seed: int
    train_ratio: float
    validation_ratio: float
    test_ratio: float
    total_pairs: int
    train_count: int
    validation_count: int
    test_count: int
    all_pairs_assigned: bool
    correct_word_leakage_verified_zero: bool
    train_relative_path: str
    validation_relative_path: str
    test_relative_path: str


class ProcessingHistoryEntry(BaseModel):
    timestamp_utc: datetime
    operation: str
    summary: str
    parameters: Dict[str, Any] = Field(default_factory=dict)


class DatasetProcessRequest(BaseModel):
    normalization_profile: ArabicNormalizationProfile = Field(
        default_factory=ArabicNormalizationProfile
    )
    deduplicate_by_normalized: bool = Field(
        default=False,
        description=(
            "If true, deduplicate processed output on normalized_word "
            "while preserving first original_word."
        ),
    )


class DatasetManifest(BaseModel):
    dataset_id: str
    dataset_name: str
    original_filename: str
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    license_info: Optional[str] = None
    upload_timestamp: datetime
    original_file_hash: str
    original_size_bytes: int
    total_records: int
    valid_records: int
    invalid_records: int
    unique_words: int
    language: str = "ar"
    encoding: str = "utf-8"
    processing_config: ArabicNormalizationProfile = Field(
        default_factory=ArabicNormalizationProfile
    )
    raw_relative_path: str
    processed_relative_path: str
    processing_report: DatasetProcessingReport
    synthetic_errors_summary: Optional[SyntheticErrorSummary] = None
    split_summary: Optional[DatasetSplitSummary] = None
    synthetic_error_split_summary: Optional[
        SyntheticErrorSplitSummary
    ] = None
    processing_history: List[ProcessingHistoryEntry] = Field(
        default_factory=list
    )


class DatasetDetailResponse(BaseModel):
    manifest: DatasetManifest
    statistics: DatasetStatistics
    sample_records: List[DatasetRecord] = Field(default_factory=list)


class DatasetListResponse(BaseModel):
    datasets: List[DatasetManifest] = Field(default_factory=list)
    count: int


# ============================================================
# Benchmark requests and responses
# ============================================================

class BenchmarkRunRequest(BaseModel):
    experiment_id: str
    title: str
    description: Optional[str] = None
    dataset_id: str
    algorithms: List[AlgorithmId] = Field(
        default_factory=lambda: list(AlgorithmId)
    )
    distance_metric: EditDistanceMetric = EditDistanceMetric.LEVENSHTEIN
    max_edit_distance: int = Field(default=2, ge=0, le=4)
    top_k: int = Field(default=5, ge=1, le=50)
    symspell_prefix_length: int = Field(default=7, ge=1, le=64)
    warmup_runs: int = Field(default=2, ge=0, le=50)
    measured_trials: int = Field(default=5, ge=1, le=100)
    size_preset: SizePreset = SizePreset.FULL
    dictionary_size_cap: Optional[int] = Field(default=None, ge=1)
    query_source: QuerySourceMode = QuerySourceMode.AUTO
    query_limit: int = Field(default=250, ge=1, le=50000)
    random_seed: int = 42
    normalize_query: bool = True
    normalization_profile: ArabicNormalizationProfile = Field(
        default_factory=ArabicNormalizationProfile
    )
    run_bk_tree_damerau_ablation: bool = False


class BenchmarkListResponse(BaseModel):
    experiments: List[Dict[str, Any]] = Field(default_factory=list)
    count: int


# ============================================================
# Statistical analysis
# ============================================================

class StatisticalAnalysisRunRequest(BaseModel):
    analysis_id: str
    experiment_ids: List[str] = Field(default_factory=list)
    algorithms: List[AlgorithmId] = Field(
        default_factory=lambda: list(AlgorithmId)
    )
    query_data_category_filter: Optional[str] = None
    alpha: float = Field(default=0.05, gt=0.0, lt=0.5)
    confidence_level: float = Field(default=0.95, gt=0.5, le=1.0)
    bootstrap_resamples: int = Field(default=1000, ge=100, le=50000)
    permutation_resamples: int = Field(default=2000, ge=100, le=50000)
    random_seed: int = 42
    test_mode: StatisticalTestMode = StatisticalTestMode.BOTH
    generate_figures: bool = True


class ScalingAnalysisRequest(BaseModel):
    experiment_ids: Optional[List[str]] = None
    dataset_id: str
    distance_metric: EditDistanceMetric = EditDistanceMetric.LEVENSHTEIN
    max_edit_distance: int = Field(default=2, ge=0, le=4)
    query_data_category: Optional[str] = None


class AblationAnalysisRequest(BaseModel):
    experiment_ids: Optional[List[str]] = None


class StatisticalAnalysisListResponse(BaseModel):
    analyses: List[Dict[str, Any]] = Field(default_factory=list)
    count: int
