from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from backend.app.services.dataset_pipeline.error_generator import (
    generate_synthetic_errors,
)
from backend.app.services.dataset_pipeline.ingestion import ingest_and_clean_dataset
from backend.app.services.dataset_pipeline.normalizer import NormalizationOptions
from backend.app.services.dataset_pipeline.splitter import split_dataset_reproducibly
from benchmarks.config import (
    BenchmarkExperimentConfig,
    BenchmarkNormalizationConfig,
    BenchmarkValidationError,
    BenchmarkWorkspaceConfig,
    QuerySourceMode,
    SizePreset,
)
from benchmarks.runner import BenchmarkRunner

try:
    from fastapi.testclient import TestClient
    from backend.app.main import app

    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False
    TestClient = None
    app = None


SAMPLE_ARABIC_CORPUS = "\n".join(
    [
        "word,frequency",
        "كتاب,520",
        "كتب,410",
        "كاتب,310",
        "مكتبة,280",
        "مدرسة,460",
        "جامعة,390",
        "معلم,250",
        "طالب,340",
        "علم,600",
        "لغة,430",
        "عربية,510",
        "برنامج,295",
        "خوارزمية,190",
        "قاموس,225",
        "بحث,370",
        "دراسة,315",
    ]
)


def _create_isolated_workspace(tmp_dir: Path) -> BenchmarkWorkspaceConfig:
    project_root = Path(__file__).resolve().parents[2]
    binary_path = project_root / "cpp_engine" / "build" / "arabic_spell_bench_cli"
    return BenchmarkWorkspaceConfig(
        project_root=tmp_dir,
        cpp_engine_binary=str(binary_path),
        dataset_dir=str(tmp_dir / "dataset"),
        experiments_dir=str(tmp_dir / "experiments"),
        results_dir=str(tmp_dir / "results"),
    )


class BenchmarkEngineTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.ws = _create_isolated_workspace(self.tmp_path)

        for d in (
            self.ws.dataset_manifests_path,
            self.ws.dataset_processed_path,
            self.ws.dataset_synthetic_errors_path,
            self.ws.dataset_splits_path,
            self.ws.experiments_path / "configs",
            self.ws.results_path / "raw",
            self.ws.results_path / "processed",
        ):
            d.mkdir(parents=True, exist_ok=True)

        self.dataset_id = "sample_ar_corpus_01"
        ingestion = ingest_and_clean_dataset(
            raw_bytes=SAMPLE_ARABIC_CORPUS.encode("utf-8"),
            filename="sample_corpus.csv",
            normalization=NormalizationOptions(),
        )

        processed_rel = f"dataset/processed/{self.dataset_id}.jsonl"
        processed_path = self.tmp_path / processed_rel
        with processed_path.open("w", encoding="utf-8") as handle:
            for rec in ingestion.records:
                handle.write(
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

        manifest = {
            "dataset_id": self.dataset_id,
            "dataset_name": "Sample Arabic Benchmark Corpus",
            "processed_relative_path": processed_rel,
        }
        (self.ws.dataset_manifests_path / f"{self.dataset_id}.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        _, err_records = generate_synthetic_errors(
            records=ingestion.records,
            error_rate=1.0,
            max_errors_per_word=1,
            operations=["insertion", "deletion", "substitution"],
            random_seed=42,
        )
        err_path = self.ws.dataset_synthetic_errors_path / f"{self.dataset_id}_errors.jsonl"
        with err_path.open("w", encoding="utf-8") as handle:
            for item in err_records:
                handle.write(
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

        split_out = split_dataset_reproducibly(
            records=ingestion.records,
            train_ratio=0.70,
            validation_ratio=0.15,
            test_ratio=0.15,
            random_seed=42,
        )
        split_dir = self.ws.dataset_splits_path / self.dataset_id
        split_dir.mkdir(parents=True, exist_ok=True)
        for name, subset in (
            ("train.jsonl", split_out.train),
            ("validation.jsonl", split_out.validation),
            ("test.jsonl", split_out.test),
        ):
            with (split_dir / name).open("w", encoding="utf-8") as handle:
                for rec in subset:
                    handle.write(
                        json.dumps(
                            {
                                "word": rec.word,
                                "normalized_word": rec.normalized_word,
                                "frequency": rec.frequency,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_end_to_end_three_algorithm_levenshtein_benchmark_and_parity(self) -> None:
        runner = BenchmarkRunner(self.ws)
        config = BenchmarkExperimentConfig(
            experiment_id="exp_phase08_parity_01",
            title="Controlled 3-Algorithm Arabic Levenshtein Benchmark",
            dataset_id=self.dataset_id,
            algorithms=["bk_tree", "symspell", "trie_levenshtein"],
            distance_metric="levenshtein",
            max_edit_distance=2,
            top_k=5,
            symspell_prefix_length=7,
            warmup_runs=1,
            measured_trials=3,
            size_preset=SizePreset.FULL,
            query_source=QuerySourceMode.SYNTHETIC_ERRORS,
            query_limit=16,
            random_seed=42,
            normalization_profile=BenchmarkNormalizationConfig(),
            run_bk_tree_damerau_ablation=True,
        )

        summary = runner.run_experiment(config)
        self.assertEqual(summary["status"], "completed")
        self.assertEqual(summary["selected_dictionary_count"], 16)
        self.assertEqual(summary["query_data_category"], "synthetic_evaluation_data")
        self.assertTrue(summary["has_ground_truth"])
        self.assertTrue(summary["fairness"]["is_fair_primary_comparison"])
        self.assertEqual(summary["fairness"]["primary_metric"], "levenshtein")

        # Cross-algorithm parity across BK-Tree, SymSpell, and Trie + Automaton
        parity = summary["cross_algorithm_parity"]
        self.assertIsNotNone(parity)
        self.assertTrue(
            parity["parity_verified"],
            f"Expected exact parity across algorithms, discrepancies: {parity['sample_discrepancies']}",
        )
        self.assertEqual(
            parity["exact_candidate_set_parity_count"], parity["queries_checked"]
        )

        # Verify timing, memory, and accuracy structures for every algorithm
        results = summary["algorithm_results"]
        self.assertEqual(len(results), 3)
        for alg_row in results:
            lat = alg_row["latency_ms"]
            mem = alg_row["memory"]
            acc = alg_row["accuracy"]
            self.assertGreaterEqual(lat["index_build_ms"], 0.0)
            self.assertGreater(lat["mean_query_ms"], 0.0)
            self.assertGreaterEqual(lat["p95_query_ms"], lat["median_query_ms"])
            self.assertGreater(lat["throughput_qps"], 0.0)
            self.assertEqual(len(alg_row["trials"]), 3)

            self.assertGreater(mem["index_heap_bytes"], 0)
            self.assertGreater(mem["peak_rss_bytes"], 0)

            self.assertTrue(acc["ground_truth_available"])
            self.assertGreaterEqual(acc["top_1_accuracy"], 0.0)
            self.assertLessEqual(acc["top_1_accuracy"], 1.0)
            self.assertGreaterEqual(acc["top_k_accuracy"], acc["top_1_accuracy"])
            self.assertGreater(acc["mrr"], 0.0)

        # Verify isolated BK-Tree Damerau-Levenshtein ablation
        ablation = summary["bk_tree_damerau_ablation"]
        self.assertIsNotNone(ablation)
        self.assertEqual(ablation["algorithm"], "bk_tree")
        self.assertEqual(ablation["metric"], "damerau_levenshtein")
        self.assertTrue(ablation["is_ablation_isolated"])
        self.assertFalse(ablation["comparable_to_primary"])

        # Verify serialized artifacts on disk
        raw_path = self.ws.results_path / "raw" / "exp_phase08_parity_01.json"
        summary_path = (
            self.ws.results_path
            / "processed"
            / "exp_phase08_parity_01_summary.json"
        )
        comparison_csv = (
            self.ws.results_path
            / "processed"
            / "exp_phase08_parity_01_comparison.csv"
        )
        trials_csv = (
            self.ws.results_path
            / "processed"
            / "exp_phase08_parity_01_trials.csv"
        )
        config_path = (
            self.ws.experiments_path / "configs" / "exp_phase08_parity_01.json"
        )
        for p in (raw_path, summary_path, comparison_csv, trials_csv, config_path):
            self.assertTrue(p.is_file(), f"Expected artifact missing: {p}")

        raw_data = json.loads(raw_path.read_text(encoding="utf-8"))
        self.assertIn("metadata", raw_data)
        self.assertIn("dataset_provenance", raw_data["metadata"])
        self.assertEqual(
            len(raw_data["algorithm_runs"][0]["timing"]["per_query_mean_ms"]),
            summary["query_count"],
        )

        with comparison_csv.open("r", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        # 3 primary algorithms + 1 isolated BK-Tree DL ablation row = 4
        self.assertEqual(len(rows), 4)

    def test_deterministic_subsetting_and_no_ground_truth_for_test_split(self) -> None:
        runner = BenchmarkRunner(self.ws)
        cfg = BenchmarkExperimentConfig(
            experiment_id="exp_phase08_subset_01",
            title="Deterministic Subset & Unlabeled Test Split Check",
            dataset_id=self.dataset_id,
            algorithms=["bk_tree", "trie_levenshtein"],
            distance_metric="levenshtein",
            max_edit_distance=2,
            warmup_runs=0,
            measured_trials=2,
            size_preset=SizePreset.CUSTOM,
            dictionary_size_cap=8,
            query_source=QuerySourceMode.TEST_SPLIT,
            query_limit=5,
            random_seed=99,
        )
        summary = runner.run_experiment(cfg)
        self.assertEqual(summary["selected_dictionary_count"], 8)
        self.assertFalse(summary["has_ground_truth"])
        for alg_row in summary["algorithm_results"]:
            # Never fabricate accuracy when ground-truth labels are absent
            self.assertFalse(alg_row["accuracy"]["ground_truth_available"])
            self.assertIsNone(alg_row["accuracy"]["top_1_accuracy"])
            self.assertIsNone(alg_row["accuracy"]["mrr"])

    def test_scientific_fairness_and_security_guards(self) -> None:
        runner = BenchmarkRunner(self.ws)

        # Unfair multi-algorithm Damerau-Levenshtein comparison rejected
        unfair_cfg = BenchmarkExperimentConfig(
            experiment_id="exp_unfair_dl",
            title="Unfair Cross-Metric Attempt",
            dataset_id=self.dataset_id,
            algorithms=["bk_tree", "symspell", "trie_levenshtein"],
            distance_metric="damerau_levenshtein",
        )
        with self.assertRaises(BenchmarkValidationError) as ctx:
            runner.run_experiment(unfair_cfg)
        self.assertEqual(ctx.exception.code, "UNFAIR_METRIC_COMPARISON")

        # Path traversal experiment ID rejected
        bad_id_cfg = BenchmarkExperimentConfig(
            experiment_id="../escape_attempt",
            title="Invalid ID",
            dataset_id=self.dataset_id,
        )
        with self.assertRaises(BenchmarkValidationError) as id_ctx:
            runner.run_experiment(bad_id_cfg)
        self.assertEqual(id_ctx.exception.code, "INVALID_EXPERIMENT_ID")

    @unittest.skipUnless(FASTAPI_AVAILABLE, "fastapi is not installed in container")
    def test_fastapi_benchmark_endpoints(self) -> None:
        from backend.app.core.config import Settings, get_settings

        api_settings = Settings(
            cpp_engine_binary=self.ws.cpp_engine_binary,
            dataset_dir=str(self.ws.dataset_path),
            experiments_dir=str(self.ws.experiments_path),
            results_dir=str(self.ws.results_path),
        )
        app.dependency_overrides[get_settings] = lambda: api_settings
        try:
            client = TestClient(app)
            list_res = client.get("/api/v1/benchmarks")
            self.assertEqual(list_res.status_code, 200)
            self.assertEqual(list_res.json()["count"], 0)

            run_res = client.post(
                "/api/v1/benchmarks/run",
                json={
                    "experiment_id": "exp_api_integration_01",
                    "title": "API Integration Benchmark",
                    "dataset_id": self.dataset_id,
                    "algorithms": ["bk_tree", "symspell", "trie_levenshtein"],
                    "distance_metric": "levenshtein",
                    "max_edit_distance": 2,
                    "warmup_runs": 1,
                    "measured_trials": 2,
                    "query_limit": 10,
                },
            )
            self.assertEqual(run_res.status_code, 200, run_res.text)
            body = run_res.json()
            self.assertTrue(body["cross_algorithm_parity"]["parity_verified"])

            dl_csv = client.get(
                "/api/v1/benchmarks/exp_api_integration_01/download?format=csv"
            )
            self.assertEqual(dl_csv.status_code, 200)
            self.assertIn("bk_tree", dl_csv.text)
        finally:
            app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
