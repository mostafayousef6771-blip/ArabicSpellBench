from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from benchmarks.config import (
    BenchmarkExperimentConfig,
    BenchmarkNormalizationConfig,
    QuerySourceMode,
    SizePreset,
)
from benchmarks.runner.engine import BenchmarkRunner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m benchmarks.runner",
        description="Run reproducible C++17 benchmarks across BK-Tree, SymSpell, and Trie + Automaton.",
    )
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--title", default="ArabicSpellBench Controlled Benchmark")
    parser.add_argument(
        "--algorithms",
        nargs="+",
        default=["bk_tree", "symspell", "trie_levenshtein"],
    )
    parser.add_argument("--metric", default="levenshtein")
    parser.add_argument("--max-distance", type=int, default=2)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--prefix-length", type=int, default=7)
    parser.add_argument("--warmup-runs", type=int, default=2)
    parser.add_argument("--measured-trials", type=int, default=5)
    parser.add_argument("--size-preset", default="full", choices=[p.value for p in SizePreset])
    parser.add_argument("--size-cap", type=int, default=None)
    parser.add_argument("--query-source", default="auto", choices=[q.value for q in QuerySourceMode])
    parser.add_argument("--query-limit", type=int, default=250)
    parser.add_argument("--random-seed", type=int, default=42)
    parser.add_argument("--damerau-ablation", action="store_true")
    parser.add_argument("--output-json", default=None)

    args = parser.parse_args(argv)
    config = BenchmarkExperimentConfig(
        experiment_id=args.experiment_id,
        title=args.title,
        dataset_id=args.dataset_id,
        algorithms=args.algorithms,
        distance_metric=args.metric,
        max_edit_distance=args.max_distance,
        top_k=args.top_k,
        symspell_prefix_length=args.prefix_length,
        warmup_runs=args.warmup_runs,
        measured_trials=args.measured_trials,
        size_preset=SizePreset(args.size_preset),
        dictionary_size_cap=args.size_cap,
        query_source=QuerySourceMode(args.query_source),
        query_limit=args.query_limit,
        random_seed=args.random_seed,
        normalization_profile=BenchmarkNormalizationConfig(),
        run_bk_tree_damerau_ablation=args.damerau_ablation,
    )
    runner = BenchmarkRunner()
    summary = runner.run_experiment(config)
    rendered = json.dumps(summary, indent=2, ensure_ascii=False)
    if args.output_json:
        Path(args.output_json).write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main())
