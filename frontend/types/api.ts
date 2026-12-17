export type AlgorithmId = 'bk_tree' | 'symspell' | 'trie_levenshtein';

export type EditDistanceMetric = 'levenshtein' | 'damerau_levenshtein';

export type ImplementationPhaseStatus =
  | 'not_implemented'
  | 'scaffolded'
  | 'ready';

export interface DirectoryReadiness {
  name: string;
  relative_path: string;
  exists: boolean;
}

export interface HealthStatusResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp_utc: string;
  cpp_engine_binary_present: boolean;
  workspace_directories: DirectoryReadiness[];
}

export interface ReadinessResponse {
  ready: boolean;
  checks: Record<string, boolean>;
  message: string;
}

export interface AlgorithmSpec {
  id: AlgorithmId;
  display_name: string;
  theoretical_complexity_notes: string;
  status: ImplementationPhaseStatus;
  supported_metrics: EditDistanceMetric[];
}

export interface SystemArchitectureResponse {
  platform_name: string;
  phase: string;
  scientific_integrity_policy: string;
  algorithms: AlgorithmSpec[];
  dataset_manifests_count: number;
  experiment_configs_count: number;
  results_files_count: number;
  cpp_engine_binary_present: boolean;
}

export interface ArabicNormalizationProfile {
  unicode_normalization?: 'NFC' | 'NFKC' | 'NFD' | 'NFKD' | null;
  normalize_alif: boolean;
  normalize_alif_maqsura: boolean;
  normalize_ta_marbuta: boolean;
  strip_diacritics: boolean;
  strip_tatweel: boolean;
  normalize_whitespace?: boolean;
}

export interface DatasetRecord {
  word: string;
  normalized_word: string;
  frequency: number | null;
  source: string | null;
  metadata: Record<string, unknown>;
}

export interface InvalidRecordSample {
  line_number: number;
  raw_preview: string;
  reason: string;
}

export interface DatasetProcessingReport {
  total_records: number;
  valid_records: number;
  invalid_records: number;
  duplicate_records: number;
  empty_records: number;
  non_arabic_records: number;
  invalid_frequency_records: number;
  bom_detected: boolean;
  integrity_passed: boolean;
  warnings: string[];
  invalid_samples: InvalidRecordSample[];
}

export interface FrequencyWordEntry {
  word: string;
  frequency: number;
}

export interface FrequencySummary {
  records_with_frequency: number;
  total_frequency_sum: number;
  min_frequency: number;
  max_frequency: number;
  mean_frequency: number;
  median_frequency: number;
}

export interface DatasetStatistics {
  dataset_id: string;
  total_records: number;
  unique_words: number;
  duplicate_records: number;
  arabic_word_count: number;
  avg_word_length: number;
  min_word_length: number;
  max_word_length: number;
  invalid_records: number;
  has_frequency_data: boolean;
  frequency_summary: FrequencySummary | null;
  top_words_by_frequency: FrequencyWordEntry[];
  length_distribution: Record<string, number>;
}

export type SyntheticErrorOperation =
  | 'insertion'
  | 'deletion'
  | 'substitution'
  | 'transposition';

export interface SyntheticErrorGenerationRequest {
  error_rate: number;
  max_errors_per_word: number;
  operations: SyntheticErrorOperation[];
  random_seed: number;
  sample_limit?: number | null;
}

export interface SyntheticErrorRecord {
  data_category: string;
  correct_word: string;
  incorrect_word: string;
  operations_applied: SyntheticErrorOperation[];
  edit_count: number;
  random_seed: number;
}

export interface SyntheticErrorSummary {
  dataset_id: string;
  data_category: string;
  disclaimer: string;
  generated_at_utc: string;
  random_seed: number;
  error_rate: number;
  max_errors_per_word: number;
  operations: SyntheticErrorOperation[];
  source_unique_words_evaluated: number;
  total_pairs_generated: number;
  artifact_relative_path: string;
  preview_samples: SyntheticErrorRecord[];
}

export interface DatasetSplitRequest {
  train_ratio: number;
  validation_ratio: number;
  test_ratio: number;
  random_seed: number;
}

export interface DatasetSplitSummary {
  dataset_id: string;
  created_at_utc: string;
  random_seed: number;
  train_ratio: number;
  validation_ratio: number;
  test_ratio: number;
  total_unique_records: number;
  train_count: number;
  validation_count: number;
  test_count: number;
  duplicate_leakage_verified_zero: boolean;
  train_relative_path: string;
  validation_relative_path: string;
  test_relative_path: string;
}

export interface ProcessingHistoryEntry {
  timestamp_utc: string;
  operation: string;
  summary: string;
  parameters: Record<string, unknown>;
}

export interface DatasetProcessRequest {
  normalization_profile: ArabicNormalizationProfile;
  deduplicate_by_normalized: boolean;
}

export interface DatasetManifest {
  dataset_id: string;
  dataset_name: string;
  original_filename: string;
  source_name: string | null;
  source_url: string | null;
  license_info: string | null;
  upload_timestamp: string;
  original_file_hash: string;
  original_size_bytes: number;
  total_records: number;
  valid_records: number;
  invalid_records: number;
  unique_words: number;
  language: string;
  encoding: string;
  processing_config: ArabicNormalizationProfile;
  raw_relative_path: string;
  processed_relative_path: string;
  processing_report: DatasetProcessingReport;
  synthetic_errors_summary: SyntheticErrorSummary | null;
  split_summary: DatasetSplitSummary | null;
  processing_history: ProcessingHistoryEntry[];
}

export interface DatasetDetailResponse {
  manifest: DatasetManifest;
  statistics: DatasetStatistics;
  sample_records: DatasetRecord[];
}

export interface DatasetListResponse {
  datasets: DatasetManifest[];
  count: number;
}

export interface ExperimentSpec {
  experiment_id: string;
  title: string;
  description?: string;
  algorithms: AlgorithmId[];
  max_edit_distance: number;
  distance_metric: EditDistanceMetric;
  top_k: number;
  warmup_runs: number;
  measured_trials: number;
  random_seed: number;
  normalization_profile: ArabicNormalizationProfile;
}

export type BenchmarkSizePreset =
  | 'small'
  | 'medium'
  | 'large'
  | 'full'
  | 'custom';

export type BenchmarkQuerySource =
  | 'auto'
  | 'synthetic_errors'
  | 'test_split'
  | 'corpus_sample';

export interface BenchmarkRunRequest {
  experiment_id: string;
  title: string;
  description?: string | null;
  dataset_id: string;
  algorithms: AlgorithmId[];
  distance_metric: EditDistanceMetric;
  max_edit_distance: number;
  top_k: number;
  symspell_prefix_length: number;
  warmup_runs: number;
  measured_trials: number;
  size_preset: BenchmarkSizePreset;
  dictionary_size_cap?: number | null;
  query_source: BenchmarkQuerySource;
  query_limit: number;
  random_seed: number;
  normalize_query: boolean;
  normalization_profile: ArabicNormalizationProfile;
  run_bk_tree_damerau_ablation: boolean;
}

export interface BenchmarkLatencySummary {
  index_build_ms: number;
  min_query_ms: number;
  p25_query_ms: number;
  median_query_ms: number;
  mean_query_ms: number;
  p75_query_ms: number;
  iqr_query_ms: number;
  p95_query_ms: number;
  p99_query_ms: number;
  max_query_ms: number;
  std_query_ms: number;
  mean_batch_ms: number;
  throughput_qps: number;
}

export interface BenchmarkMemorySummary {
  index_heap_bytes: number;
  peak_rss_bytes: number;
  index_heap_mb: number;
  peak_rss_mb: number;
  memory_is_estimated: boolean;
  calculation_notes: string;
  structural_counts: Record<string, number>;
}

export interface BenchmarkAccuracySummary {
  ground_truth_available: boolean;
  evaluated_queries: number;
  top_1_accuracy: number | null;
  top_k_accuracy: number | null;
  mrr: number | null;
  recall_at_max_edit_distance: number | null;
  queries_within_max_edit_distance: number;
  hits_top_1: number;
  hits_top_k: number;
  empty_result_queries: number;
  total_states_visited: number;
  total_transitions_evaluated: number;
  total_branches_pruned: number;
}

export interface BenchmarkTrialRecord {
  trial_index: number;
  total_batch_ms: number;
  min_query_ms: number;
  median_query_ms: number;
  mean_query_ms: number;
  p95_query_ms: number;
  p99_query_ms: number;
  max_query_ms: number;
  throughput_qps: number;
  states_visited: number;
  transitions_evaluated: number;
  branches_pruned: number;
}

export interface BenchmarkAlgorithmResult {
  algorithm: AlgorithmId;
  metric: EditDistanceMetric;
  is_ablation_isolated: boolean;
  comparable_to_primary: boolean;
  prefix_length: number | null;
  latency_ms: BenchmarkLatencySummary;
  memory: BenchmarkMemorySummary;
  accuracy: BenchmarkAccuracySummary;
  trials: BenchmarkTrialRecord[];
}

export interface CrossAlgorithmParityReport {
  comparable_algorithms: AlgorithmId[];
  queries_checked: number;
  exact_candidate_set_parity_count: number;
  exact_top1_parity_count: number;
  parity_verified: boolean;
  sample_discrepancies: Array<Record<string, unknown>>;
}

export interface BenchmarkFairnessMetadata {
  is_fair_primary_comparison: boolean;
  primary_metric: EditDistanceMetric;
  primary_algorithms: AlgorithmId[];
  separate_damerau_ablation: boolean;
  warnings: string[];
  notes: string[];
}

export interface BenchmarkSummary {
  experiment_id: string;
  title: string;
  description?: string | null;
  status: string;
  created_at_utc: string;
  dataset_id: string;
  dataset_name: string;
  total_available_entries: number;
  selected_dictionary_count: number;
  size_preset: BenchmarkSizePreset;
  query_source: string;
  query_data_category: string;
  query_count: number;
  has_ground_truth: boolean;
  distance_metric: EditDistanceMetric;
  max_edit_distance: number;
  top_k: number;
  symspell_prefix_length: number | null;
  warmup_runs: number;
  measured_trials: number;
  random_seed: number;
  normalization_profile: ArabicNormalizationProfile;
  fairness: BenchmarkFairnessMetadata;
  cross_algorithm_parity: CrossAlgorithmParityReport | null;
  metadata: Record<string, unknown>;
  algorithm_results: BenchmarkAlgorithmResult[];
  bk_tree_damerau_ablation: BenchmarkAlgorithmResult | null;
  artifacts?: Record<string, string>;
}

export interface BenchmarkListResponse {
  experiments: BenchmarkSummary[];
  count: number;
}

export interface IndexStatistics {
  entry_count: number;
  unique_normalized_count: number;
  node_count: number;
  tree_depth: number;
  edge_count: number;
  terminal_node_count: number;
  prefix_length: number;
  delete_key_count: number;
  delete_association_count: number;
  max_bucket_size: number;
  generated_delete_variants: number;
  memory_usage_bytes: number;
  memory_is_estimated: boolean;
  memory_calculation_notes: string;
  build_duration_ms: number;
  has_frequency_data: boolean;
  is_built: boolean;
}

export interface SpellCheckRequest {
  text: string;
  algorithm: AlgorithmId;
  dataset_id: string;
  max_edit_distance: number;
  prefix_length?: number;
  distance_metric: EditDistanceMetric;
  top_k: number;
  normalization_profile: ArabicNormalizationProfile;
}

export interface SpellCheckCandidate {
  term: string;
  normalized_term: string;
  edit_distance: number;
  similarity_score: number;
  frequency: number | null;
}

export interface SpellCheckTokenResult {
  token: string;
  normalized_token: string;
  elapsed_ms: number;
  states_visited: number;
  transitions_evaluated: number;
  branches_pruned: number;
  candidates: SpellCheckCandidate[];
}

export interface SpellCheckResponse {
  dataset_id: string;
  query_tokens: number;
  algorithm: AlgorithmId;
  distance_metric: EditDistanceMetric;
  prefix_length?: number | null;
  elapsed_ms: number;
  suggestions: SpellCheckTokenResult[];
  index_statistics: IndexStatistics;
}

export interface SpellCheckAvailabilityResponse {
  cpp_engine_binary_present: boolean;
  engine_version: string | null;
  phase: string | null;
  algorithms: Record<string, boolean>;
  capabilities: Record<string, unknown>;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

export interface ApiErrorResponse {
  error: ApiErrorDetail;
  request_path: string;
  timestamp_utc: string;
}

export type WorkspaceSectionId =
  | 'welcome'
  | 'overview'
  | 'datasets'
  | 'algorithms'
  | 'benchmark'
  | 'results';

export type AlgorithmsTabId = 'explorer' | 'spell-checker';
export type BenchmarkTabId = 'configure' | 'comparison' | 'history';
export type ResultsTabId = 'analysis' | 'outputs';

export type DocSectionId =
  | 'architecture'
  | 'algorithms'
  | 'datasets'
  | 'benchmarks'
  | 'protocol'
  | 'reproducibility';

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  tone: 'info' | 'warning' | 'success';
  timestamp: string;
  read: boolean;
}

export interface InterfacePreferences {
  defaultTextDirection: 'rtl' | 'ltr';
  compactDensity: boolean;
  defaultMaxEditDistance: 1 | 2 | 3;
  sidebarDefaultCollapsed: boolean;
}

export type StatisticalTestMode = 'wilcoxon' | 'permutation' | 'both';

export interface AnalysisRuntimeCapabilities {
  numpy_available: boolean;
  pandas_available: boolean;
  scipy_available: boolean;
  matplotlib_available: boolean;
  math_backend: string;
}

export interface AnalysisExperimentSummary {
  experiment_id: string;
  title: string;
  created_at_utc: string;
  status: string;
  dataset_id: string;
  dataset_name: string;
  selected_dictionary_count: number;
  total_available_entries: number;
  size_preset: string;
  query_source: string;
  query_data_category: string;
  query_count: number;
  has_ground_truth: boolean;
  distance_metric: string;
  max_edit_distance: number;
  top_k: number;
  symspell_prefix_length: number | null;
  algorithms: AlgorithmId[];
  has_isolated_ablation: boolean;
  warnings: string[];
}

export interface ExcludedExperimentInfo {
  experiment_id: string;
  status: string;
  query_data_category: string | null;
  reasons: string[];
}

export interface AnalysisExperimentInventoryResponse {
  capabilities: AnalysisRuntimeCapabilities;
  valid_count: number;
  excluded_count: number;
  query_category_counts: Record<string, number>;
  valid_experiments: AnalysisExperimentSummary[];
  excluded_experiments: ExcludedExperimentInfo[];
}

export interface StatisticalAnalysisRunRequest {
  analysis_id: string;
  experiment_ids: string[];
  algorithms: AlgorithmId[];
  query_data_category_filter?: string | null;
  alpha: number;
  confidence_level: number;
  bootstrap_resamples: number;
  permutation_resamples: number;
  random_seed: number;
  test_mode: StatisticalTestMode;
  generate_figures: boolean;
}

export interface ConfidenceIntervalMetric {
  status: string;
  statistic: string;
  point_estimate: number | null;
  lower: number | null;
  upper: number | null;
  confidence_level: number;
  resamples: number;
  seed: number;
  sample_size: number;
  method: string;
  reason?: string;
}

export interface DescriptiveDistributionSummary {
  count: number;
  dropped_non_finite: number;
  mean: number | null;
  median: number | null;
  min: number | null;
  max: number | null;
  std: number | null;
  variance: number | null;
  q1: number | null;
  q3: number | null;
  iqr: number | null;
  p90: number | null;
  p95: number | null;
  p99: number | null;
}

export interface DescriptiveRunEntry {
  experiment_id: string;
  algorithm: AlgorithmId;
  metric: string;
  prefix_length: number | null;
  comparable_to_primary: boolean;
  is_ablation_isolated: boolean;
  dictionary_size: number;
  query_count: number;
  query_data_category: string;
  latency_ms: DescriptiveDistributionSummary;
  index_construction: {
    build_time_ms: number | null;
    median_build_ms: number | null;
    iqr_build_ms: number | null;
  };
  throughput_qps: number | null;
  memory: {
    index_heap_bytes: number;
    index_heap_mb: number;
    index_heap_measurement_type: string;
    index_heap_is_estimated: boolean;
    peak_rss_bytes: number;
    peak_rss_mb: number;
    peak_rss_measurement_type: string;
    peak_rss_is_estimated: boolean;
  };
  accuracy: {
    ground_truth_available: boolean;
    evaluated_queries: number;
    top_1_accuracy: number | null;
    top_3_accuracy: number | null;
    top_5_accuracy: number | null;
    top_k_accuracy: number | null;
    mrr: number | null;
    precision_at_k: number | null;
    recall_at_k: number | null;
    no_result_rate: number | null;
  };
}

export interface PairwiseComparisonResult {
  pair_id: string;
  algorithm_a: AlgorithmId;
  algorithm_b: AlgorithmId;
  compatible: boolean;
  incompatibility_reasons: string[];
  metric_compared?: string;
  wilcoxon: {
    status: string;
    statistic: number | null;
    raw_p_value: number | null;
    adjusted_p_value_holm: number | null;
    significant_at_alpha: boolean | null;
    sample_size: number;
    effective_non_zero_n: number;
    effect_direction?: string;
    method?: string;
    assumptions?: string;
  } | null;
  permutation: {
    status: string;
    observed_mean_diff: number | null;
    raw_p_value: number | null;
    adjusted_p_value_holm: number | null;
    significant_at_alpha: boolean | null;
    sample_size: number;
    permutations: number;
    seed: number;
    method?: string;
  } | null;
  paired_difference_ci: ConfidenceIntervalMetric | null;
  effect_sizes: {
    available: boolean;
    sample_size: number;
    median_difference_a_minus_b: number | null;
    mean_difference_a_minus_b: number | null;
    relative_median_difference_pct: number | null;
    rank_biserial_r: number | null;
    rank_biserial_magnitude: string;
    cohens_dz: number | null;
    cohens_dz_magnitude: string;
    top_1_accuracy_diff_pp: number | null;
    mrr_diff_pp: number | null;
    practical_interpretation: string;
  } | null;
}

export interface HypothesisTestSuite {
  available: boolean;
  experiment_id?: string;
  reason?: string;
  alpha: number;
  confidence_level?: number;
  multiple_comparison_method: string;
  total_pairs_tested?: number;
  comparisons: PairwiseComparisonResult[];
}

export interface DolanMoreProfileResult {
  experiment_id: string;
  available: boolean;
  reason?: string;
  query_count?: number;
  algorithms?: AlgorithmId[];
  taus: number[];
  series: Array<Record<string, number>>;
  best_tau_1_win_fraction?: Record<string, number>;
}

export interface ScalingAnalysisResult {
  status: string;
  reason?: string;
  distinct_dictionary_sizes: number[];
  series_by_algorithm: Record<
    string,
    Array<{
      experiment_id: string;
      dictionary_size: number;
      median_query_ms: number | null;
      mean_query_ms: number | null;
      p95_query_ms: number | null;
      index_build_ms: number | null;
      index_heap_bytes: number | null;
      peak_rss_bytes: number | null;
    }>
  >;
  fits_by_algorithm: Record<
    string,
    {
      query_median_latency: {
        available: boolean;
        n_points: number;
        beta: number | null;
        coefficient_c: number | null;
        r_squared: number | null;
        warning?: string | null;
      };
      index_build_time: {
        available: boolean;
        beta: number | null;
        r_squared: number | null;
      };
      index_heap_memory: {
        available: boolean;
        beta: number | null;
        r_squared: number | null;
      };
      theoretical_complexity: string;
      empirical_vs_theoretical_note: string;
    }
  >;
  caveats: string[];
}

export interface AblationAnalysisResult {
  status: string;
  total_clean_ablations: number;
  covered_factors: string[];
  missing_factors: string[];
  missing_configurations_note: string;
  ablations: Array<{
    ablation_factor: string;
    algorithm: AlgorithmId;
    baseline_experiment_id: string;
    variant_experiment_id: string;
    baseline_value: string;
    variant_value: string;
    dataset_id: string;
    dictionary_size: number;
    deltas: {
      baseline_median_ms: number;
      variant_median_ms: number;
      median_latency_delta_ms: number;
      relative_median_change_pct: number | null;
      build_time_delta_ms: number;
      index_heap_delta_bytes: number;
      top_1_accuracy_delta_pp: number | null;
      mrr_delta_pp: number | null;
    };
    notes: string;
  }>;
  confounded_pairs_rejected: Array<{
    experiment_a: string;
    experiment_b: string;
    differing_parameters: string[];
    reason: string;
  }>;
}

export interface FigureDescriptor {
  figure_id: string;
  title: string;
  x_label: string;
  y_label: string;
  available: boolean;
  unavailable_reason: string | null;
  render_status: string;
  png_relative_path: string | null;
  pdf_relative_path: string | null;
  data: unknown;
}

export interface StatisticalAnalysisReport {
  analysis_id: string;
  generated_at_utc: string;
  config: StatisticalAnalysisRunRequest;
  capabilities: AnalysisRuntimeCapabilities;
  warnings: string[];
  data_stratification: {
    query_categories_present: string[];
    experiment_ids_by_category: Record<string, string[]>;
    synthetic_vs_real_policy: string;
  };
  valid_experiments_count: number;
  valid_experiments: AnalysisExperimentSummary[];
  excluded_experiments_count: number;
  excluded_experiments: ExcludedExperimentInfo[];
  descriptive_statistics: DescriptiveRunEntry[];
  confidence_intervals: Record<
    string,
    {
      median_latency_ms: ConfidenceIntervalMetric;
      mean_latency_ms: ConfidenceIntervalMetric;
      p95_latency_ms: ConfidenceIntervalMetric;
    }
  >;
  dolan_more_profiles: DolanMoreProfileResult[];
  hypothesis_tests: HypothesisTestSuite[];
  accuracy_and_errors: Array<{
    experiment_id: string;
    query_data_category: string;
    is_synthetic_evaluation: boolean;
    per_query_ground_truth_resolved: boolean;
    by_algorithm: Record<
      string,
      {
        algorithm: string;
        ground_truth_available: boolean;
        per_query_breakdown_available: boolean;
        evaluated_queries: number;
        top_1_accuracy: number | null;
        top_3_accuracy: number | null;
        top_5_accuracy: number | null;
        top_k_accuracy: number | null;
        mrr: number | null;
        precision_at_k: number | null;
        recall_at_k: number | null;
        no_result_rate: number | null;
        error_taxonomy: {
          top_1_correct: number;
          ranking_error: number;
          missing_target_error: number;
          no_result_error: number;
          false_positive_top1_suggestions: number;
        } | null;
        by_edit_distance: Record<string, Record<string, number>>;
        by_query_length: Record<string, Record<string, number>>;
        by_operation_type: Record<string, Record<string, number>>;
      }
    >;
  }>;
  scaling_analysis: ScalingAnalysisResult;
  ablation_analysis: AblationAnalysisResult;
  table_artifacts: Record<string, string>;
  visualizations: {
    matplotlib_available: boolean;
    figures_generated_count: number;
    figures_data_available_count: number;
    figures: FigureDescriptor[];
  };
  report_relative_path?: string;
}

export interface SavedAnalysisListItem {
  analysis_id: string;
  generated_at_utc: string;
  valid_experiments_count: number;
  excluded_experiments_count: number;
  config: StatisticalAnalysisRunRequest;
}

export interface StatisticalAnalysisListResponse {
  analyses: SavedAnalysisListItem[];
  count: number;
}

