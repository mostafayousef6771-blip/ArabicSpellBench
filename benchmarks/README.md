# Benchmarks Module

Reproducible C++17 scientific benchmarking harness for ArabicSpellBench:

- `benchmarks/config.py` — `BenchmarkExperimentConfig`, `SizePreset`, `QuerySourceMode`, and cross-algorithm fairness rules.
- `benchmarks/dataset_loader.py` — Deterministic corpus subsetting and ground-truth/corpus query loading.
- `benchmarks/adapter.py` — Subprocess interface invoking `cpp_engine/build/arabic_spell_bench_cli --benchmark`.
- `benchmarks/warmup.py`, `benchmarks/timing.py`, `benchmarks/memory.py` — Unmeasured cache-priming plans, steady-clock percentile/QPS extraction, and heap/RSS memory reporting.
- `benchmarks/evaluator.py` — Top-1, Top-K, MRR, Recall@k, and multi-algorithm Levenshtein parity checks.
- `benchmarks/metadata.py`, `benchmarks/serializer.py` — Environment provenance capture and JSON/CSV artifact persistence in `experiments/configs/`, `results/raw/`, and `results/processed/`.
- `benchmarks/runner/` — `BenchmarkRunner` orchestrator and CLI entrypoint (`python3 -m benchmarks.runner --experiment-id ... --dataset-id ...`).
