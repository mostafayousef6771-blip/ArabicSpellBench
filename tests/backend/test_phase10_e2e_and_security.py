from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient  # noqa: F401
    from pydantic_settings import BaseSettings  # noqa: F401

    FASTAPI_STACK_AVAILABLE = True
except ImportError:
    FASTAPI_STACK_AVAILABLE = False


def _cpp_binary_exists() -> bool:
    base = PROJECT_ROOT / "cpp_engine" / "build" / "arabic_spell_bench_cli"
    return base.is_file() or base.with_suffix(".exe").is_file()


class Phase10EndToEndAndSecurityTests(unittest.TestCase):
    def test_security_path_traversal_and_id_validation(self) -> None:
        from backend.app.services.dataset_pipeline.ingestion import (
            IngestionValidationError,
            confine_path,
            sanitize_filename,
            validate_dataset_id,
        )
        from benchmarks.config import BenchmarkValidationError, validate_experiment_id
        from benchmarks.serializer import BenchmarkResultSerializer
        from statistical_analysis.config import (
            AnalysisValidationError,
            AnalysisWorkspaceConfig,
        )
        from statistical_analysis.report import StatisticalAnalysisPipeline

        with self.assertRaises(IngestionValidationError):
            validate_dataset_id("../etc/passwd")
        with self.assertRaises(IngestionValidationError):
            validate_dataset_id("bad/id")
        with self.assertRaises(BenchmarkValidationError):
            validate_experiment_id("..\\secret")
        with self.assertRaises(BenchmarkValidationError):
            validate_experiment_id("x")

        cleaned = sanitize_filename("../../dir/arabic corpus (1).jsonl")
        self.assertNotIn("..", cleaned)
        self.assertNotIn("/", cleaned)
        self.assertNotIn("\\", cleaned)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "sandbox"
            base.mkdir(parents=True)
            with self.assertRaises(IngestionValidationError):
                confine_path(base, Path(tmp) / "outside.json")

            class _FakeSettings:
                project_root = Path(tmp)
                experiments_path = Path(tmp) / "experiments"
                results_path = Path(tmp) / "results"
                dataset_path = Path(tmp) / "dataset"
                dataset_processed_path = Path(tmp) / "dataset" / "processed"
                dataset_manifests_path = Path(tmp) / "dataset" / "manifests"
                dataset_synthetic_errors_path = Path(tmp) / "dataset" / "synthetic_errors"
                dataset_splits_path = Path(tmp) / "dataset" / "splits"

            serializer = BenchmarkResultSerializer(_FakeSettings())
            with self.assertRaises(BenchmarkValidationError):
                serializer.load_raw("../../secret")
            with self.assertRaises(ValueError):
                serializer.resolve_download_artifact("valid_id_01", "arbitrary_file")

            ws = AnalysisWorkspaceConfig(project_root=Path(tmp))
            pipe = StatisticalAnalysisPipeline(ws)
            with self.assertRaises(AnalysisValidationError):
                pipe.resolve_download_artifact("analysis_01", "figure:../../secret.png")
            with self.assertRaises(AnalysisValidationError):
                pipe.resolve_download_artifact("../analysis_01", "report_json")

    def test_engine_not_built_error_redacts_absolute_paths(self) -> None:
        from benchmarks.config import BenchmarkEngineNotBuiltError

        abs_err = BenchmarkEngineNotBuiltError("/secret/internal/path/arabic_spell_bench_cli")
        self.assertNotIn("/secret/internal", abs_err.binary_path)
        self.assertEqual(abs_err.binary_path, "arabic_spell_bench_cli")

        rel_err = BenchmarkEngineNotBuiltError("cpp_engine/build/arabic_spell_bench_cli")
        self.assertEqual(rel_err.binary_path, "cpp_engine/build/arabic_spell_bench_cli")

    def test_scaling_excludes_mixed_optimization_cohorts(self) -> None:
        from statistical_analysis.scaling import ScalingAnalyzer
        from statistical_analysis.validator import ValidatedExperiment

        def _make_exp(exp_id: str, n_words: int, opt: str) -> ValidatedExperiment:
            return ValidatedExperiment(
                experiment_id=exp_id,
                title=exp_id,
                created_at_utc="2026-01-01T00:00:00Z",
                status="completed",
                dataset_id="ds_1",
                dataset_name="ds_1",
                selected_dictionary_count=n_words,
                total_available_entries=n_words,
                size_preset="custom",
                query_source="synthetic_errors",
                query_data_category="synthetic_evaluation_data",
                query_count=10,
                has_ground_truth=True,
                distance_metric="levenshtein",
                max_edit_distance=2,
                top_k=5,
                symspell_prefix_length=7,
                warmup_runs=1,
                measured_trials=2,
                random_seed=42,
                normalize_query=True,
                normalization_profile={"unicode_normalization": "NFC"},
                is_fair_primary_comparison=True,
                primary_runs={
                    "bk_tree": {
                        "timing": {
                            "median_query_ms": 0.2,
                            "mean_query_ms": 0.25,
                            "p95_query_ms": 0.4,
                            "index_build_ms": 1.0,
                        },
                        "memory": {"index_heap_bytes": 1000, "peak_rss_bytes": 4096},
                    }
                },
                isolated_runs=[],
                cpp_compiler="GCC 12.2.0",
                cpp_optimization_flags=opt,
            )

        res = ScalingAnalyzer().analyze(
            [_make_exp("exp_o2_a", 100, "-O2"), _make_exp("exp_o3_b", 500, "-O3")]
        )
        self.assertEqual(res["status"], "unavailable")
        self.assertEqual(len(res["excluded_mismatched_experiments"]), 1)
        self.assertIn("O2", res["excluded_mismatched_experiments"][0]["reasons"][0])

    @unittest.skipUnless(
        _cpp_binary_exists(),
        "C++17 engine binary must be built in cpp_engine/build/ to execute E2E benchmark smoke test.",
    )
    def test_end_to_end_pipeline_dataset_benchmark_and_analysis(self) -> None:
        from backend.app.services.dataset_pipeline.error_generator import (
            generate_synthetic_errors,
        )
        from backend.app.services.dataset_pipeline.ingestion import (
            ingest_and_clean_dataset,
        )
        from backend.app.services.dataset_pipeline.normalizer import NormalizationOptions
        from benchmarks.config import (
            BenchmarkExperimentConfig,
            BenchmarkNormalizationConfig,
            BenchmarkWorkspaceConfig,
            QuerySourceMode,
            SizePreset,
        )
        from benchmarks.runner import BenchmarkRunner
        from statistical_analysis.config import (
            AnalysisWorkspaceConfig,
            StatisticalAnalysisConfig,
        )
        from statistical_analysis.report import StatisticalAnalysisPipeline

        sample_corpus = "\n".join(
            [
                "word,frequency",
                "كتاب,500",
                "مكتبة,320",
                "مدرسة,410",
                "جامعة,280",
                "برمجة,390",
                "خوارزمية,210",
                "عربية,460",
                "معالجة,190",
                "بيانات,330",
                "بحث,270",
            ]
        ).encode("utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for sub in (
                "dataset/raw",
                "dataset/processed",
                "dataset/manifests",
                "dataset/synthetic_errors",
                "dataset/splits",
                "experiments/configs",
                "results/raw",
                "results/processed",
                "results/figures",
            ):
                (root / sub).mkdir(parents=True, exist_ok=True)

            norm_opts = NormalizationOptions(unicode_normalization="NFC")
            ingested = ingest_and_clean_dataset(
                raw_bytes=sample_corpus,
                filename="arabic_smoke.csv",
                normalization=norm_opts,
            )
            self.assertEqual(ingested.unique_words, 10)

            dataset_id = "smoke_corpus_01"
            processed_path = root / "dataset" / "processed" / f"{dataset_id}.jsonl"
            with processed_path.open("w", encoding="utf-8") as fh:
                for rec in ingested.records:
                    fh.write(
                        json.dumps(
                            {
                                "word": rec.word,
                                "normalized_word": rec.normalized_word,
                                "frequency": rec.frequency,
                                "source": rec.source,
                                "metadata": rec.metadata,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )

            manifest_path = root / "dataset" / "manifests" / f"{dataset_id}.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "dataset_id": dataset_id,
                        "dataset_name": "Arabic Smoke Corpus",
                        "original_filename": "arabic_smoke.csv",
                        "original_file_hash": ingested.original_file_hash,
                        "total_records": len(ingested.records),
                        "unique_words": ingested.unique_words,
                        "raw_relative_path": f"dataset/raw/{dataset_id}.csv",
                        "processed_relative_path": f"dataset/processed/{dataset_id}.jsonl",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            _, syn_errors = generate_synthetic_errors(
                records=ingested.records,
                error_rate=0.6,
                max_errors_per_word=1,
                operations=["insertion", "deletion", "substitution"],
                random_seed=42,
            )
            self.assertGreater(len(syn_errors), 0)
            err_path = root / "dataset" / "synthetic_errors" / f"{dataset_id}_errors.jsonl"
            with err_path.open("w", encoding="utf-8") as fh:
                for item in syn_errors:
                    fh.write(
                        json.dumps(
                            {
                                "data_category": item.data_category,
                                "correct_word": item.correct_word,
                                "incorrect_word": item.incorrect_word,
                                "operations_applied": item.operations_applied,
                                "edit_count": item.edit_count,
                                "random_seed": item.random_seed,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )

            # Use compiled C++ binary from actual repo while confining workspace I/O to TemporaryDirectory
            repo_bin = PROJECT_ROOT / "cpp_engine" / "build" / "arabic_spell_bench_cli"
            if not repo_bin.is_file():
                repo_bin = repo_bin.with_suffix(".exe")

            bench_ws = BenchmarkWorkspaceConfig(
                project_root=root,
                cpp_engine_binary=str(repo_bin),
            )
            runner = BenchmarkRunner(bench_ws)
            exp_cfg = BenchmarkExperimentConfig(
                experiment_id="smoke_exp_01",
                title="Phase 10 E2E Smoke Benchmark",
                dataset_id=dataset_id,
                algorithms=["bk_tree", "symspell", "trie_levenshtein"],
                distance_metric="levenshtein",
                max_edit_distance=1,
                top_k=5,
                symspell_prefix_length=7,
                warmup_runs=1,
                measured_trials=2,
                size_preset=SizePreset.FULL,
                query_source=QuerySourceMode.SYNTHETIC_ERRORS,
                query_limit=20,
                random_seed=42,
                normalization_profile=BenchmarkNormalizationConfig(
                    unicode_normalization="NFC",
                ),
            )
            summary = runner.run_experiment(exp_cfg)
            self.assertEqual(summary["status"], "completed")
            self.assertEqual(len(summary["algorithm_results"]), 3)
            self.assertTrue(summary["cross_algorithm_parity"]["parity_verified"])

            # Verify compiler + optimization flags present and hostname omitted
            env_meta = summary["metadata"]["environment"]
            cpp_meta = summary["metadata"]["cpp_engine"]
            self.assertNotIn("hostname", env_meta)
            self.assertTrue(cpp_meta.get("compiler"))
            self.assertTrue(cpp_meta.get("optimization_flags"))

            # Run Phase 09 statistical pipeline on genuine stored benchmark output
            analysis_ws = AnalysisWorkspaceConfig(project_root=root)
            analysis_pipeline = StatisticalAnalysisPipeline(analysis_ws)
            report = analysis_pipeline.run_full_analysis(
                StatisticalAnalysisConfig(
                    analysis_id="smoke_analysis_01",
                    experiment_ids=["smoke_exp_01"],
                    algorithms=["bk_tree", "symspell", "trie_levenshtein"],
                    bootstrap_resamples=100,
                    permutation_resamples=100,
                    random_seed=42,
                    test_mode="both",
                    generate_figures=False,
                )
            )
            self.assertEqual(report["valid_experiments_count"], 1)
            self.assertEqual(len(report["descriptive_statistics"]), 3)
            self.assertEqual(report["hypothesis_tests"][0]["total_pairs_tested"], 3)
            for key in ("performance_summary_csv", "accuracy_summary_csv", "statistical_tests_csv"):
                self.assertIn(key, report["table_artifacts"])
                self.assertTrue((root / report["table_artifacts"][key]).is_file())

    @unittest.skipUnless(
        FASTAPI_STACK_AVAILABLE,
        "FastAPI / Pydantic not installed in this Python runtime.",
    )
    def test_fastapi_routes_security_and_cors(self) -> None:
        from fastapi.testclient import TestClient
        from backend.app.core.config import Settings
        from backend.app.main import create_app

        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(
                dataset_dir=str(Path(tmp) / "dataset"),
                experiments_dir=str(Path(tmp) / "experiments"),
                benchmarks_dir=str(Path(tmp) / "benchmarks"),
                results_dir=str(Path(tmp) / "results"),
                cors_origins="http://localhost:3000",
                max_dataset_upload_bytes=2048,
            )
            app = create_app(settings_override=settings)
            client = TestClient(app)

            health_res = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
            self.assertEqual(health_res.status_code, 200)
            self.assertEqual(
                health_res.headers.get("access-control-allow-origin"),
                "http://localhost:3000",
            )

            evil_cors = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
            self.assertEqual(evil_cors.status_code, 200)
            self.assertIsNone(evil_cors.headers.get("access-control-allow-origin"))

            oversized = client.post(
                "/api/v1/datasets/upload",
                files={"file": ("big.txt", b"a" * 4096, "text/plain")},
                data={"dataset_name": "too_big"},
            )
            self.assertEqual(oversized.status_code, 413)

            trav_res = client.get("/api/v1/benchmarks/..%2F..%2Fsecret")
            self.assertIn(trav_res.status_code, (400, 404))


if __name__ == "__main__":
    unittest.main()
