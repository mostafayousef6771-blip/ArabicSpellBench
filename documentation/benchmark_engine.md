# Scientific Benchmark Engine (Phase 08)

## Overview

The **ArabicSpellBench Benchmark Engine** evaluates **BK-Tree**, **SymSpell**, and **Trie with Levenshtein Automaton** by executing all indexing, warmup passes, and query trials inside the compiled **C++17** executable (`arabic_spell_bench_cli --benchmark`). Python orchestration in `benchmarks/` handles dataset slicing, provenance tracking, correctness evaluation, cross-algorithm parity checks, and atomic JSON/CSV serialization.

## Scientific Fairness Guarantees

1. **Same Metric for Cross-Algorithm Comparisons**: Primary comparisons enforce `distance_metric = "levenshtein"` across `bk_tree`, `symspell`, and `trie_levenshtein`.
2. **Damerau-Levenshtein Isolation**: SymSpell and Trie + Levenshtein Automaton support Levenshtein distance only (`UNSUPPORTED_METRIC` error otherwise). Requests mixing Damerau-Levenshtein with multi-algorithm runs are rejected with `UNFAIR_METRIC_COMPARISON`. An optional `run_bk_tree_damerau_ablation=true` executes BK-Tree Damerau-Levenshtein as an explicitly isolated, non-comparable ablation block.
3. **Identical Controlled Conditions**: Every primary algorithm receives the identical staged UTF-8 `dictionary.jsonl`, identical `queries.jsonl`, identical `NormalizationConfig`, identical `max_edit_distance`, identical `top_k`, and identical `warmup_runs` / `measured_trials`. Algorithm-specific parameters (such as SymSpell `prefix_length`) are recorded explicitly in metadata and exports.
4. **Zero Fabricated Metrics**: Accuracy metrics (`top_1_accuracy`, `top_k_accuracy`, `mrr`, `recall_at_max_edit_distance`) remain `null` unless the resolved query set contains paired ground-truth `(incorrect_word, correct_word)` labels.

## Modular Architecture

- **C++17 Native Runner** (`cpp_engine/src/benchmark_runner.cpp`):
  - Loads dictionary and queries file once.
  - Builds index and captures `build_duration_ms` via `std::chrono::steady_clock`.
  - Runs unmeasured cache-priming `warmup_runs`.
  - Executes `measured_trials` passes over the entire query batch, collecting per-query latency (`min`, `p25`, `median`, `mean`, `p75`, `iqr`, `p95`, `p99`, `max`, `std`), batch throughput (`queries / sec`), structural counters, `index_heap_bytes`, process `peak_rss_bytes` (`getrusage(RUSAGE_SELF)`), and final candidate predictions.
- **Python Orchestration Modules** (`benchmarks/`):
  - `benchmarks/config.py`: Experiment configuration, size presets (`small ≤ 1,000`, `medium ≤ 10,000`, `large ≤ 50,000`, `full`, `custom`), and fairness validation.
  - `benchmarks/dataset_loader.py`: Deterministic corpus slicing under `random_seed` and query extraction (`synthetic_errors`, `test_split`, `corpus_sample`).
  - `benchmarks/adapter.py`: Subprocess adapter invoking `arabic_spell_bench_cli --benchmark`.
  - `benchmarks/warmup.py`, `benchmarks/timing.py`, `benchmarks/memory.py`: Warmup plan, latency aggregation, and memory/structural summaries.
  - `benchmarks/evaluator.py`: Top-1, Top-K, MRR, Recall@k, and 3-way candidate set parity verification.
  - `benchmarks/metadata.py`: Hardware, OS, C++ compiler standard, dataset SHA-256, and protocol provenance.
  - `benchmarks/serializer.py`: Writes `experiments/configs/<id>.json`, `results/raw/<id>.json`, `results/processed/<id>_summary.json`, `results/processed/<id>_comparison.csv`, and `results/processed/<id>_trials.csv`.
  - `benchmarks/runner/engine.py`: Full pipeline runner (`python3 -m benchmarks.runner`).

## FastAPI Integration

- `GET /api/v1/benchmarks`: Lists persisted experiment summaries.
- `POST /api/v1/benchmarks/run`: Runs a reproducible C++17 benchmark experiment.
- `GET /api/v1/benchmarks/{experiment_id}`: Retrieves summary and optional raw payload.
- `GET /api/v1/benchmarks/{experiment_id}/download`: Path-confined CSV/JSON/config download.

## Post-Benchmark Statistical Analysis (Phase 09)

Raw outputs (`results/raw/<experiment_id>.json`) retain `per_query_mean_ms`, `trials`, separated memory telemetry, and `predictions` consumed directly by `statistical_analysis/` and `/api/v1/analysis` (see `documentation/statistical_methodology.md`).
