#!/usr/bin/env python3
"""Regenerate Phase 09 statistical tables, summary JSON, and figures from stored benchmarks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from statistical_analysis.config import (  # noqa: E402
    AnalysisWorkspaceConfig,
    StatisticalAnalysisConfig,
)
from statistical_analysis.report import StatisticalAnalysisPipeline  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Reproduce ArabicSpellBench statistical tables and Matplotlib figures "
            "from genuine experiment JSON files stored in results/raw/."
        )
    )
    parser.add_argument(
        "--analysis-id",
        default="reproduced_analysis",
        help="Target analysis identifier under results/processed/analysis/ and results/figures/.",
    )
    parser.add_argument(
        "--experiment-id",
        action="append",
        dest="experiment_ids",
        default=[],
        help="Optional experiment ID filter (repeatable). Defaults to all valid stored experiments.",
    )
    parser.add_argument(
        "--category",
        default=None,
        help="Optional query_data_category filter (e.g. synthetic_evaluation_data).",
    )
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--confidence-level", type=float, default=0.95)
    parser.add_argument("--bootstrap-resamples", type=int, default=1000)
    parser.add_argument("--permutation-resamples", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--test-mode",
        choices=("wilcoxon", "permutation", "both"),
        default="both",
    )
    parser.add_argument(
        "--no-figures",
        action="store_true",
        help="Skip Matplotlib PNG/PDF rendering and regenerate statistical JSON/CSV tables only.",
    )

    args = parser.parse_args()
    ws = AnalysisWorkspaceConfig(project_root=PROJECT_ROOT)
    pipeline = StatisticalAnalysisPipeline(ws)
    inventory = pipeline.get_experiment_inventory()

    if inventory["valid_count"] == 0:
        print(
            json.dumps(
                {
                    "status": "no_valid_experiments",
                    "message": (
                        "No valid completed benchmark artifacts found in results/raw/. "
                        "Run real C++17 benchmarks via BenchmarkRunner or /api/v1/benchmarks/run first; "
                        "no synthetic or fabricated outputs were created."
                    ),
                    "excluded_count": inventory["excluded_count"],
                },
                indent=2,
            )
        )
        return 0

    cfg = StatisticalAnalysisConfig(
        analysis_id=args.analysis_id,
        experiment_ids=args.experiment_ids,
        query_data_category_filter=args.category,
        alpha=args.alpha,
        confidence_level=args.confidence_level,
        bootstrap_resamples=args.bootstrap_resamples,
        permutation_resamples=args.permutation_resamples,
        random_seed=args.seed,
        test_mode=args.test_mode,
        generate_figures=not args.no_figures,
    )
    report = pipeline.run_full_analysis(cfg)
    print(
        json.dumps(
            {
                "status": "completed",
                "analysis_id": report["analysis_id"],
                "valid_experiments_count": report["valid_experiments_count"],
                "excluded_experiments_count": report["excluded_experiments_count"],
                "report_relative_path": report["report_relative_path"],
                "table_artifacts": report["table_artifacts"],
                "figures_generated_count": report["visualizations"]["figures_generated_count"],
                "warnings": report["warnings"],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
