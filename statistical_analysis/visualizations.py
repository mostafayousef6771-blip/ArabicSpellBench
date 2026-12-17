from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.app.services.dataset_pipeline.ingestion import confine_path
from statistical_analysis.config import MATPLOTLIB_AVAILABLE, matplotlib, validate_analysis_id

ALGORITHM_DISPLAY = {
    "bk_tree": "BK-Tree",
    "symspell": "SymSpell",
    "trie_levenshtein": "Trie + Automaton",
}

ALGORITHM_COLORS = {
    "bk_tree": "#2563EB",
    "symspell": "#06B6D4",
    "trie_levenshtein": "#8B5CF6",
}


class VisualizationGenerator:
    """Builds 12 research figure descriptors and exports PNG/PDF plots via Matplotlib when installed."""

    def generate_all(
        self,
        *,
        figures_dir: Path,
        analysis_id: str,
        descriptive_runs: List[Dict[str, Any]],
        confidence_intervals_by_key: Dict[str, Dict[str, Any]],
        accuracy_reports: List[Dict[str, Any]],
        scaling_result: Dict[str, Any],
        ablation_result: Dict[str, Any],
        render_files: bool = True,
    ) -> Dict[str, Any]:
        clean_id = validate_analysis_id(analysis_id)
        figures_dir.mkdir(parents=True, exist_ok=True)

        primary_runs = [r for r in descriptive_runs if r.get("comparable_to_primary", True)]
        latest_exp_id = primary_runs[0]["experiment_id"] if primary_runs else None
        latest_runs = (
            [r for r in primary_runs if r["experiment_id"] == latest_exp_id]
            if latest_exp_id
            else []
        )

        # Build structured data specs for all 12 requested figures
        figure_specs: List[Dict[str, Any]] = []

        # 1. Query latency distribution
        lat_dist_data = [
            {
                "algorithm": ALGORITHM_DISPLAY.get(r["algorithm"], r["algorithm"]),
                "algorithm_id": r["algorithm"],
                "min_ms": r["latency_ms"].get("min"),
                "q1_ms": r["latency_ms"].get("q1"),
                "median_ms": r["latency_ms"].get("median"),
                "q3_ms": r["latency_ms"].get("q3"),
                "p95_ms": r["latency_ms"].get("p95"),
                "p99_ms": r["latency_ms"].get("p99"),
                "max_ms": r["latency_ms"].get("max"),
            }
            for r in latest_runs
        ]
        figure_specs.append({
            "figure_id": "01_query_latency_distribution",
            "title": f"Query Latency Distribution ({latest_exp_id or 'N/A'})",
            "x_label": "Algorithm",
            "y_label": "Per-Query Latency (ms)",
            "available": len(lat_dist_data) > 0,
            "unavailable_reason": None if lat_dist_data else "No completed primary experiment runs selected.",
            "data": lat_dist_data,
        })

        # 2. Median latency with confidence intervals
        med_ci_data = []
        for r in latest_runs:
            ci_key = f"{r['experiment_id']}::{r['algorithm']}"
            med_ci = (confidence_intervals_by_key.get(ci_key) or {}).get("median_latency_ms") or {}
            med_ci_data.append({
                "algorithm": ALGORITHM_DISPLAY.get(r["algorithm"], r["algorithm"]),
                "algorithm_id": r["algorithm"],
                "median_ms": r["latency_ms"].get("median"),
                "ci_lower_ms": med_ci.get("lower"),
                "ci_upper_ms": med_ci.get("upper"),
            })
        figure_specs.append({
            "figure_id": "02_median_latency_with_ci",
            "title": f"Median Query Latency with Bootstrap CI ({latest_exp_id or 'N/A'})",
            "x_label": "Algorithm",
            "y_label": "Median Latency (ms)",
            "available": len(med_ci_data) > 0,
            "unavailable_reason": None if med_ci_data else "No completed primary experiment runs selected.",
            "data": med_ci_data,
        })

        # 3. Index build-time comparison
        build_data = [
            {
                "algorithm": ALGORITHM_DISPLAY.get(r["algorithm"], r["algorithm"]),
                "algorithm_id": r["algorithm"],
                "build_time_ms": r["index_construction"].get("build_time_ms"),
            }
            for r in latest_runs
        ]
        figure_specs.append({
            "figure_id": "03_index_build_time_comparison",
            "title": f"Index Construction Time ({latest_exp_id or 'N/A'})",
            "x_label": "Algorithm",
            "y_label": "Build Duration (ms)",
            "available": len(build_data) > 0,
            "unavailable_reason": None if build_data else "No completed primary experiment runs selected.",
            "data": build_data,
        })

        # 4. Memory usage comparison (strictly separated Index Heap vs Peak RSS)
        mem_data = [
            {
                "algorithm": ALGORITHM_DISPLAY.get(r["algorithm"], r["algorithm"]),
                "algorithm_id": r["algorithm"],
                "index_heap_mb_estimated": r["memory"].get("index_heap_mb"),
                "peak_rss_mb_os": r["memory"].get("peak_rss_mb"),
            }
            for r in latest_runs
        ]
        figure_specs.append({
            "figure_id": "04_memory_usage_comparison",
            "title": f"Memory Footprint: Estimated Index Heap vs OS Peak RSS ({latest_exp_id or 'N/A'})",
            "x_label": "Algorithm",
            "y_label": "Memory (MB)",
            "available": len(mem_data) > 0,
            "unavailable_reason": None if mem_data else "No completed primary experiment runs selected.",
            "data": mem_data,
        })

        # 5, 6, 7, 12. Accuracy & error taxonomy from latest experiment with ground truth
        latest_acc = next(
            (rep for rep in accuracy_reports if rep.get("experiment_id") == latest_exp_id),
            accuracy_reports[0] if accuracy_reports else None,
        )
        gt_by_alg = (latest_acc or {}).get("by_algorithm") or {}
        gt_rows = [
            {
                "algorithm": ALGORITHM_DISPLAY.get(alg, alg),
                "algorithm_id": alg,
                **vals,
            }
            for alg, vals in gt_by_alg.items()
            if vals.get("ground_truth_available")
        ]

        figure_specs.append({
            "figure_id": "05_accuracy_comparison",
            "title": f"Overall Retrieval Accuracy & Recall ({(latest_acc or {}).get('experiment_id', 'N/A')})",
            "x_label": "Algorithm",
            "y_label": "Rate (%)",
            "available": len(gt_rows) > 0,
            "unavailable_reason": None if gt_rows else "No ground-truth labeled accuracy data available.",
            "data": [
                {
                    "algorithm": row["algorithm"],
                    "top_1_pct": round((row.get("top_1_accuracy") or 0.0) * 100.0, 3),
                    "recall_at_k_pct": round((row.get("recall_at_k") or 0.0) * 100.0, 3),
                }
                for row in gt_rows
            ],
        })

        figure_specs.append({
            "figure_id": "06_top1_top3_top5_accuracy",
            "title": f"Top-1 / Top-3 / Top-5 Accuracy ({(latest_acc or {}).get('experiment_id', 'N/A')})",
            "x_label": "Algorithm",
            "y_label": "Accuracy (%)",
            "available": len(gt_rows) > 0,
            "unavailable_reason": None if gt_rows else "No ground-truth labeled accuracy data available.",
            "data": [
                {
                    "algorithm": row["algorithm"],
                    "top_1_pct": round((row["top_1_accuracy"] or 0.0) * 100.0, 3) if row.get("top_1_accuracy") is not None else None,
                    "top_3_pct": round((row["top_3_accuracy"] or 0.0) * 100.0, 3) if row.get("top_3_accuracy") is not None else None,
                    "top_5_pct": round((row["top_5_accuracy"] or 0.0) * 100.0, 3) if row.get("top_5_accuracy") is not None else None,
                }
                for row in gt_rows
            ],
        })

        figure_specs.append({
            "figure_id": "07_mrr_comparison",
            "title": f"Mean Reciprocal Rank (MRR) Comparison ({(latest_acc or {}).get('experiment_id', 'N/A')})",
            "x_label": "Algorithm",
            "y_label": "MRR (0.0 - 1.0)",
            "available": len(gt_rows) > 0,
            "unavailable_reason": None if gt_rows else "No ground-truth labeled accuracy data available.",
            "data": [
                {
                    "algorithm": row["algorithm"],
                    "mrr": row.get("mrr"),
                    "precision_at_k": row.get("precision_at_k"),
                }
                for row in gt_rows
            ],
        })

        # 8, 9, 10. Scaling figures
        scaling_ok = scaling_result.get("status") == "completed"
        scaling_series = scaling_result.get("series_by_algorithm") or {}
        figure_specs.append({
            "figure_id": "08_scaling_loglog_analysis",
            "title": "Log-Log Empirical Scaling Analysis (Query Latency vs N)",
            "x_label": "Dictionary Size N (log scale)",
            "y_label": "Median Query Latency (ms, log scale)",
            "available": scaling_ok,
            "unavailable_reason": None if scaling_ok else scaling_result.get("reason"),
            "data": scaling_series if scaling_ok else {},
        })
        figure_specs.append({
            "figure_id": "09_dictionary_size_vs_latency",
            "title": "Dictionary Size vs Median Query Latency",
            "x_label": "Dictionary Size (N)",
            "y_label": "Median Latency (ms)",
            "available": scaling_ok,
            "unavailable_reason": None if scaling_ok else scaling_result.get("reason"),
            "data": scaling_series if scaling_ok else {},
        })
        figure_specs.append({
            "figure_id": "10_dictionary_size_vs_memory",
            "title": "Dictionary Size vs Index Heap & OS Peak RSS Memory",
            "x_label": "Dictionary Size (N)",
            "y_label": "Memory (bytes)",
            "available": scaling_ok,
            "unavailable_reason": None if scaling_ok else scaling_result.get("reason"),
            "data": scaling_series if scaling_ok else {},
        })

        # 11. Ablation comparison
        ablation_ok = ablation_result.get("status") == "completed"
        figure_specs.append({
            "figure_id": "11_ablation_comparison",
            "title": "Controlled Single-Variable Ablation Impact",
            "x_label": "Factor / Algorithm",
            "y_label": "Median Latency Delta (ms)",
            "available": ablation_ok,
            "unavailable_reason": None if ablation_ok else ablation_result.get("missing_configurations_note"),
            "data": ablation_result.get("ablations") or [],
        })

        # 12. Error category distribution
        tax_rows = [
            {
                "algorithm": row["algorithm"],
                **(row.get("error_taxonomy") or {}),
            }
            for row in gt_rows
            if isinstance(row.get("error_taxonomy"), dict)
        ]
        figure_specs.append({
            "figure_id": "12_error_category_distribution",
            "title": f"Error Taxonomy Distribution ({(latest_acc or {}).get('experiment_id', 'N/A')})",
            "x_label": "Algorithm",
            "y_label": "Query Count",
            "available": len(tax_rows) > 0,
            "unavailable_reason": None if tax_rows else "Requires per-query predictions joined with ground-truth error labels.",
            "data": tax_rows,
        })

        # Optionally render PNG + PDF via Matplotlib if installed
        can_render = bool(render_files and MATPLOTLIB_AVAILABLE and matplotlib is not None)
        if can_render:
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt  # type: ignore
        else:
            plt = None  # type: ignore

        for spec in figure_specs:
            fig_id = spec["figure_id"]
            if not spec["available"]:
                spec["render_status"] = "unavailable_insufficient_data"
                spec["png_relative_path"] = None
                spec["pdf_relative_path"] = None
                continue

            if not can_render or plt is None:
                spec["render_status"] = "data_ready_matplotlib_unavailable"
                spec["png_relative_path"] = None
                spec["pdf_relative_path"] = None
                continue

            png_path = confine_path(figures_dir, figures_dir / f"{fig_id}.png")
            pdf_path = confine_path(figures_dir, figures_dir / f"{fig_id}.pdf")
            try:
                self._render_matplotlib_figure(plt, spec, png_path, pdf_path)
                spec["render_status"] = "generated"
                spec["png_relative_path"] = f"results/figures/{clean_id}/{fig_id}.png"
                spec["pdf_relative_path"] = f"results/figures/{clean_id}/{fig_id}.pdf"
            except Exception as exc:
                spec["render_status"] = f"render_error: {exc}"
                spec["png_relative_path"] = None
                spec["pdf_relative_path"] = None

        return {
            "matplotlib_available": MATPLOTLIB_AVAILABLE,
            "figures_generated_count": sum(
                1 for s in figure_specs if s.get("render_status") == "generated"
            ),
            "figures_data_available_count": sum(1 for s in figure_specs if s.get("available")),
            "figures": figure_specs,
        }

    def _render_matplotlib_figure(
        self,
        plt: Any,
        spec: Dict[str, Any],
        png_path: Path,
        pdf_path: Path,
    ) -> None:
        fig_id = spec["figure_id"]
        fig, ax = plt.subplots(figsize=(8.2, 4.8), dpi=300)
        fig.patch.set_facecolor("#FFFFFF")
        ax.set_facecolor("#F8FAFC")
        ax.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1")
        ax.set_axisbelow(True)

        data = spec["data"]
        if fig_id in (
            "08_scaling_loglog_analysis",
            "09_dictionary_size_vs_latency",
            "10_dictionary_size_vs_memory",
        ):
            for alg, pts in (data or {}).items():
                xs = [p["dictionary_size"] for p in pts if p.get("dictionary_size")]
                if fig_id == "10_dictionary_size_vs_memory":
                    ys = [p.get("index_heap_bytes") or 0 for p in pts]
                else:
                    ys = [p.get("median_query_ms") or 0.0 for p in pts]
                if xs and ys:
                    ax.plot(
                        xs,
                        ys,
                        marker="o",
                        linewidth=2.0,
                        label=ALGORITHM_DISPLAY.get(alg, alg),
                        color=ALGORITHM_COLORS.get(alg, "#2563EB"),
                    )
            if fig_id == "08_scaling_loglog_analysis":
                ax.set_xscale("log")
                ax.set_yscale("log")
            ax.legend(frameon=True)
        elif fig_id == "02_median_latency_with_ci":
            labels = [d["algorithm"] for d in data]
            vals = [float(d.get("median_ms") or 0.0) for d in data]
            err_lo = [
                max(0.0, float(d.get("median_ms") or 0.0) - float(d.get("ci_lower_ms") or d.get("median_ms") or 0.0))
                for d in data
            ]
            err_hi = [
                max(0.0, float(d.get("ci_upper_ms") or d.get("median_ms") or 0.0) - float(d.get("median_ms") or 0.0))
                for d in data
            ]
            colors = [ALGORITHM_COLORS.get(d["algorithm_id"], "#2563EB") for d in data]
            ax.bar(labels, vals, yerr=[err_lo, err_hi], capsize=5, color=colors, edgecolor="#0F172A", linewidth=0.6)
        elif fig_id == "04_memory_usage_comparison":
            labels = [d["algorithm"] for d in data]
            xs = list(range(len(labels)))
            width = 0.35
            heap_vals = [float(d.get("index_heap_mb_estimated") or 0.0) for d in data]
            rss_vals = [float(d.get("peak_rss_mb_os") or 0.0) for d in data]
            ax.bar([x - width / 2 for x in xs], heap_vals, width, label="Index Heap Est. (MB)", color="#06B6D4")
            ax.bar([x + width / 2 for x in xs], rss_vals, width, label="OS Peak RSS (MB)", color="#2563EB")
            ax.set_xticks(xs)
            ax.set_xticklabels(labels)
            ax.legend(frameon=True)
        elif fig_id == "06_top1_top3_top5_accuracy":
            labels = [d["algorithm"] for d in data]
            xs = list(range(len(labels)))
            w = 0.25
            ax.bar([x - w for x in xs], [float(d.get("top_1_pct") or 0.0) for d in data], w, label="Top-1 (%)", color="#10B981")
            ax.bar(xs, [float(d.get("top_3_pct") or 0.0) for d in data], w, label="Top-3 (%)", color="#06B6D4")
            ax.bar([x + w for x in xs], [float(d.get("top_5_pct") or 0.0) for d in data], w, label="Top-5 (%)", color="#6366F1")
            ax.set_xticks(xs)
            ax.set_xticklabels(labels)
            ax.legend(frameon=True)
        elif fig_id == "11_ablation_comparison":
            labels = [f"{d.get('ablation_factor')}\n({d.get('algorithm')})" for d in data]
            vals = [float((d.get("deltas") or {}).get("median_latency_delta_ms") or 0.0) for d in data]
            ax.bar(labels, vals, color="#2563EB")
            ax.axhline(0.0, color="#475569", linewidth=0.8)
        elif fig_id == "12_error_category_distribution":
            labels = [d["algorithm"] for d in data]
            xs = list(range(len(labels)))
            w = 0.25
            ax.bar([x - w for x in xs], [int(d.get("ranking_error") or 0) for d in data], w, label="Ranking Error", color="#F59E0B")
            ax.bar(xs, [int(d.get("missing_target_error") or 0) for d in data], w, label="Target Missing", color="#EF4444")
            ax.bar([x + w for x in xs], [int(d.get("no_result_error") or 0) for d in data], w, label="No Result", color="#64748B")
            ax.set_xticks(xs)
            ax.set_xticklabels(labels)
            ax.legend(frameon=True)
        else:
            # Generic 1-series bar chart fallback for 01, 03, 05, 07
            labels = [d.get("algorithm", "") for d in data]
            metric_key = (
                "median_ms"
                if fig_id == "01_query_latency_distribution"
                else (
                    "build_time_ms"
                    if fig_id == "03_index_build_time_comparison"
                    else ("top_1_pct" if fig_id == "05_accuracy_comparison" else "mrr")
                )
            )
            vals = [float(d.get(metric_key) or 0.0) for d in data]
            ax.bar(labels, vals, color="#2563EB")

        ax.set_title(spec["title"], fontsize=11, fontweight="bold", pad=10)
        ax.set_xlabel(spec["x_label"], fontsize=9.5)
        ax.set_ylabel(spec["y_label"], fontsize=9.5)
        fig.tight_layout()
        fig.savefig(png_path, dpi=300)
        fig.savefig(pdf_path)
        plt.close(fig)
