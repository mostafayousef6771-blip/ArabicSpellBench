# Statistical Analysis & Visualization Methodology (Phase 09)

## 1. Overview & Scientific Integrity Policy

`statistical_analysis/` consumes real Phase 08 benchmark artifacts stored under `results/raw/<experiment_id>.json`, `results/processed/<experiment_id>_summary.json`, and `experiments/configs/<experiment_id>.json`. It never invents timing points, extrapolates outside observed dictionary cardinalities, declares single-metric global winners, or hides failed/incomplete experiments.

When `numpy`, `pandas`, `scipy`, and `matplotlib` are installed, `statistical_analysis/` uses them directly (`scipy.stats.wilcoxon`, `scipy.stats.linregress`, `pandas.DataFrame`, `matplotlib.pyplot`). In minimal environments lacking those wheels, exact mathematical pure-Python fallbacks execute identically (Type-7 linear interpolation quantiles, exact/tie-corrected Wilcoxon signed-rank, seeded Monte Carlo/exact permutation, OLS log-log regression, CSV/JSON serialization) while transparently reporting `capabilities.math_backend` and `matplotlib_available`.

## 2. Experiment Validation & Cohort Stratification

- **`ExperimentValidator` (`validator.py`)**: Checks schema integrity, `status == "completed"`, valid `dataset_id`, positive `query_count`, finite non-negative `per_query_mean_ms` and `index_build_ms`, memory fields, and metric parity.
- **Explicit Preservation of Exclusions**: Invalid or incomplete experiments are preserved in `excluded_experiments` with explicit rejection reasons rather than silently dropped.
- **Synthetic vs. Real Data Separation**: `query_data_category` (`synthetic_evaluation_data` vs `held_out_test_split_queries` vs `corpus_self_lookup_queries`) is tracked explicitly across all descriptive summaries, accuracy tables, and hypothesis suites.
- **Pairwise Compatibility**: `check_pairwise_compatibility` enforces matching `dataset_id`, `dictionary_size`, `query_source`, `query_data_category`, `random_seed`, `max_edit_distance`, `distance_metric`, normalization profile, and identical per-query vector length before pairing observations.

## 3. Descriptive Statistics & Separated Memory

- **Query Latency (`descriptive.py`)**: Computed over finite `per_query_mean_ms` values using sample variance/standard deviation (`ddof=1`) and Type-7 quantiles (`Q1`, `median`, `Q3`, `IQR = Q3 - Q1`, `P90`, `P95`, `P99`, `min`, `max`, `mean`).
- **Memory Separation**: Estimated data-structure heap (`index_heap_bytes`, `measurement_type="estimated_index_structure"`) and OS-measured Peak RSS (`peak_rss_bytes`, `measurement_type="os_measured_process_peak_rss"`) are always reported separately and never averaged together.
- **Dolan-Moré Performance Profiles**: Computed across shared queries $p$ as $\rho_{s}(\tau) = \frac{1}{|P|} |\{p \in P : r_{p,s} \le \tau\}|$ where $r_{p,s} = t_{p,s} / \min_{s'} t_{p,s'}$.

## 4. Confidence Intervals (`confidence_intervals.py`)

- Deterministic seeded percentile bootstrap (`seed`, default `B=1000`, `confidence_level=0.95`).
- Paired-difference intervals resample shared query index pairs $(A_i, B_i)$ jointly to respect within-query correlation.
- Sample sizes $n < 2$ cleanly yield `status="insufficient_samples"` with `null` bounds.

## 5. Hypothesis Testing, Multiple Comparisons & Effect Sizes

1. **Wilcoxon Signed-Rank Test (`hypothesis_testing.py`)**: Two-sided paired test on $(A_i - B_i)$ discarding exact zeros (`zero_method="wilcox"`), with tie-adjusted average ranking and explicit handling for identical distributions (`p=1.0`) and insufficient effective non-zero differences ($n_{\text{eff}} < 5$).
2. **Paired Randomization / Permutation Test**: Two-sided within-pair sign-flip test with fixed seed (`permutations=2000` default; exact enumeration for small $n_{\text{eff}} \le 12$, Monte Carlo with $(1 + c)/(1 + B)$ validity correction otherwise).
3. **Holm-Bonferroni Correction**: Applied step-down across all pairwise comparisons in a cohort; every pair's raw and adjusted $p$-values are reported regardless of significance.
4. **Effect Sizes (`effect_sizes.py`)**: Rank-biserial correlation $r = (W^+ - W^-) / (W^+ + W^-)$, paired Cohen's $d_z = \bar{d} / s_d$, median/mean latency difference (ms), relative latency change (%), and accuracy percentage-point difference.

## 6. Scaling, Ablation & Accuracy Error Taxonomy

- **Scaling (`scaling.py`)**: Fits $\ln y = \ln c + \beta \ln N$ across $\ge 2$ distinct dictionary sizes under identical protocol settings; reports $\beta$, $c$, $R^2$, caveats for 2-point fits, and empirical-vs-theoretical complexity notes without extrapolating.
- **Ablation (`ablation.py`)**: Pairs experiments differing on strictly one controlled parameter (`normalization`, `max_edit_distance`, `symspell_prefix_length`, or `distance_metric`); multi-parameter diffs are logged and rejected under `confounded_pairs_rejected`.
- **Accuracy & Error Taxonomy (`accuracy_analysis.py`)**: Reports `Top-1`, `Top-3`, `Top-5`, `Top-K`, `MRR`, `Precision@K`, `Recall@K`, `No-Result Rate`, `ranking_error`, `missing_target_error`, `no_result_error`, edit-distance buckets, query-length buckets, and error-operation breakdowns (`insertion`, `deletion`, `substitution`, `transposition`) when `operations_applied` labels exist.

## 7. Research Tables, Figures & Endpoints

- Outputs persist under `results/processed/analysis/<analysis_id>/` (`report.json`, `performance_summary.{csv,json}`, `accuracy_summary.{csv,json}`, `statistical_tests.{csv,json}`, `scaling_summary.{csv,json}`, `ablation_summary.{csv,json}`) and 12 figure specs (`PNG` 300 DPI + `PDF` under `results/figures/<analysis_id>/` when Matplotlib is installed).
- REST endpoints exposed under `/api/v1/analysis`: `GET /experiments`, `GET /`, `POST /run`, `POST /scaling`, `POST /ablation`, `GET /{analysis_id}`, `GET /{analysis_id}/download`.
