
from __future__ import annotations

import codecs
import json
import tempfile
import unittest
from pathlib import Path

from backend.app.services.dataset_pipeline.error_generator import (
    generate_synthetic_errors,
)
from backend.app.services.dataset_pipeline.ingestion import (
    IngestionValidationError,
    confine_path,
    ingest_and_clean_dataset,
    sanitize_filename,
)
from backend.app.services.dataset_pipeline.normalizer import (
    NormalizationOptions,
    normalize_arabic_text,
)
from backend.app.services.dataset_pipeline.splitter import split_dataset_reproducibly
from backend.app.services.dataset_pipeline.statistics import (
    compute_dataset_statistics,
)

# NOTE: All fixtures below are temporary unit-test inputs, not research results.


class ArabicNormalizationTests(unittest.TestCase):
    def test_normalization_preserves_original_and_is_configurable(self) -> None:
        raw_word = "إِدَارَةُـالمَكْتَبَةِ"
        minimal = normalize_arabic_text(
            raw_word,
            NormalizationOptions(
                unicode_normalization="NFC",
                normalize_alif=False,
                normalize_alif_maqsura=False,
                normalize_ta_marbuta=False,
                strip_diacritics=False,
                strip_tatweel=True,
                normalize_whitespace=True,
            ),
        )
        # Diacritics & Hamza preserved when disabled; Tatweel stripped
        self.assertIn("إ", minimal)
        self.assertNotIn("\u0640", minimal)

        full = normalize_arabic_text(
            raw_word,
            NormalizationOptions(
                unicode_normalization="NFC",
                normalize_alif=True,
                normalize_alif_maqsura=True,
                normalize_ta_marbuta=True,
                strip_diacritics=True,
                strip_tatweel=True,
                normalize_whitespace=True,
            ),
        )
        self.assertEqual(full, "ادارهالمكتبه")
        # Original caller string remains untouched
        self.assertEqual(raw_word, "إِدَارَةُـالمَكْتَبَةِ")

    def test_ya_and_alef_maksura_normalization(self) -> None:
        norm = normalize_arabic_text(
            "على مستشفى",
            NormalizationOptions(normalize_alif_maqsura=True),
        )
        self.assertEqual(norm, "علي مستشفي")


class DatasetIngestionAndCleaningTests(unittest.TestCase):
    def test_utf8_and_bom_ingestion_txt(self) -> None:
        payload = codecs.BOM_UTF8 + "كتاب\nمدرسة\nكتاب\n\n12345\n".encode("utf-8")
        res = ingest_and_clean_dataset(
            raw_bytes=payload,
            filename="test_fixture.txt",
            normalization=NormalizationOptions(),
        )
        self.assertTrue(res.report.bom_detected)
        self.assertEqual(res.report.total_records, 5)
        self.assertEqual(res.report.valid_records, 3)
        self.assertEqual(res.unique_words, 2)
        self.assertEqual(res.report.duplicate_records, 1)
        self.assertEqual(res.report.empty_records, 1)
        self.assertEqual(res.report.non_arabic_records, 1)
        self.assertEqual(res.report.invalid_records, 2)
        # Frequency was not present -> must remain None
        self.assertTrue(all(r.frequency is None for r in res.records))

    def test_csv_parsing_and_frequency_validation(self) -> None:
        csv_text = (
            "word,frequency,source\n"
            "العربية,150,test_fixture\n"
            "المعرفة,90,test_fixture\n"
            "كلمة,-5,test_fixture\n"
            "برمجة,not_a_number,test_fixture\n"
            "تطوير,,test_fixture\n"
        )
        res = ingest_and_clean_dataset(
            raw_bytes=csv_text.encode("utf-8"),
            filename="test_fixture.csv",
            normalization=NormalizationOptions(),
        )
        self.assertEqual(res.report.valid_records, 3)
        self.assertEqual(res.report.invalid_frequency_records, 2)
        self.assertEqual(res.records[0].frequency, 150)
        self.assertIsNone(res.records[2].frequency)

    def test_shiberu_tsv_parsing_preserves_rank_and_per_million(self) -> None:
        tsv_text = (
            "rank\tlemma\tper_million\n"
            "1\tال\t171381.124\n"
            "2\tو\t52765.341\n"
        )

        res = ingest_and_clean_dataset(
            raw_bytes=tsv_text.encode("utf-8"),
            filename="ar-frequency-2026.tsv",
            normalization=NormalizationOptions(),
        )

        self.assertEqual(res.report.valid_records, 2)
        self.assertEqual(res.records[0].word, "ال")
        self.assertEqual(res.records[1].word, "و")

        # per_million is a rate, not an absolute frequency count.
        self.assertIsNone(res.records[0].frequency)

        # Original TSV metadata must be preserved without rounding.
        self.assertEqual(res.records[0].metadata["rank"], "1")
        self.assertEqual(
            res.records[0].metadata["per_million"],
            "171381.124",
        )

    def test_json_parsing_and_metadata(self) -> None:
        json_payload = json.dumps(
            [
                {
                    "word": "خوارزمية",
                    "frequency": 42,
                    "source": "fixture",
                    "metadata": {"domain": "cs"},
                },
                {"word": "إملاء"},
            ],
            ensure_ascii=False,
        ).encode("utf-8")
        res = ingest_and_clean_dataset(
            raw_bytes=json_payload,
            filename="test_fixture.json",
            normalization=NormalizationOptions(normalize_alif=True),
        )
        self.assertEqual(res.report.valid_records, 2)
        self.assertEqual(res.records[0].metadata["domain"], "cs")
        self.assertEqual(res.records[1].word, "إملاء")
        self.assertEqual(res.records[1].normalized_word, "املاء")
        self.assertIsNone(res.records[1].frequency)

    def test_invalid_utf8_rejected(self) -> None:
        with self.assertRaises(IngestionValidationError) as ctx:
            ingest_and_clean_dataset(
                raw_bytes=b"\xff\xfe\xfd",
                filename="bad.txt",
                normalization=NormalizationOptions(),
            )
        self.assertEqual(ctx.exception.code, "INVALID_UTF8_ENCODING")

    def test_unsafe_path_and_filename_sanitization(self) -> None:
        self.assertEqual(sanitize_filename("../../etc/passwd.txt"), "passwd.txt")
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            with self.assertRaises(IngestionValidationError):
                confine_path(base, base / ".." / "escape.txt")


class StatisticsErrorGenAndSplittingTests(unittest.TestCase):
    def _sample_records(self):
        csv_text = (
            "word,frequency\n"
            "كتاب,100\n"
            "مدرسة,80\n"
            "مكتبة,60\n"
            "معجم,40\n"
            "قلم,30\n"
            "حاسوب,20\n"
            "خوارزمية,10\n"
            "تطبيق,5\n"
            "اختبار,3\n"
            "بيانات,2\n"
        )
        return ingest_and_clean_dataset(
            raw_bytes=csv_text.encode("utf-8"),
            filename="fixture.csv",
            normalization=NormalizationOptions(),
        )

    def test_statistics_calculated_accurately(self) -> None:
        ing = self._sample_records()
        stats = compute_dataset_statistics(
            dataset_id="test_ds",
            records=ing.records,
            total_records=ing.report.total_records,
            duplicate_records=ing.report.duplicate_records,
            invalid_records=ing.report.invalid_records,
        )
        self.assertEqual(stats.unique_words, 10)
        self.assertTrue(stats.has_frequency_data)
        self.assertIsNotNone(stats.frequency_summary)
        self.assertEqual(stats.frequency_summary.max_frequency, 100)
        self.assertEqual(stats.frequency_summary.min_frequency, 2)
        self.assertEqual(stats.min_word_length, 3)
        self.assertEqual(stats.max_word_length, 8)

    def test_deterministic_synthetic_error_generation(self) -> None:
        ing = self._sample_records()
        ops = ["insertion", "deletion", "substitution", "transposition"]
        _, run_a = generate_synthetic_errors(
            records=ing.records,
            error_rate=1.0,
            max_errors_per_word=1,
            operations=ops,
            random_seed=42,
        )
        _, run_b = generate_synthetic_errors(
            records=ing.records,
            error_rate=1.0,
            max_errors_per_word=1,
            operations=ops,
            random_seed=42,
        )
        self.assertEqual(len(run_a), 10)
        self.assertEqual(
            [(r.correct_word, r.incorrect_word, r.operations_applied) for r in run_a],
            [(r.correct_word, r.incorrect_word, r.operations_applied) for r in run_b],
        )
        self.assertTrue(
            all(r.data_category == "synthetic_evaluation_data" for r in run_a)
        )
        self.assertTrue(all(r.correct_word != r.incorrect_word for r in run_a))

    def test_reproducible_zero_leakage_dataset_splitting(self) -> None:
        ing = self._sample_records()
        split_a = split_dataset_reproducibly(
            records=ing.records,
            train_ratio=0.7,
            validation_ratio=0.15,
            test_ratio=0.15,
            random_seed=42,
        )
        split_b = split_dataset_reproducibly(
            records=ing.records,
            train_ratio=0.7,
            validation_ratio=0.15,
            test_ratio=0.15,
            random_seed=42,
        )
        self.assertTrue(split_a.duplicate_leakage_verified_zero)
        self.assertEqual(
            [r.word for r in split_a.train], [r.word for r in split_b.train]
        )
        self.assertEqual(
            [r.word for r in split_a.test], [r.word for r in split_b.test]
        )
        self.assertEqual(
            len(split_a.train) + len(split_a.validation) + len(split_a.test),
            10,
        )


try:
    from fastapi.testclient import TestClient
    from backend.app.core.config import Settings
    from backend.app.main import create_app

    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False


@unittest.skipUnless(
    FASTAPI_AVAILABLE, "FastAPI is not installed in this Python runtime"
)
class DatasetApiEndpointsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.settings = Settings(
            dataset_dir=str(Path(self.tmpdir.name) / "dataset"),
            max_dataset_upload_bytes=1024 * 1024,
        )
        self.app = create_app(self.settings)
        from backend.app.core.config import get_settings

        self.app.dependency_overrides[get_settings] = lambda: self.settings
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_full_upload_process_errors_split_manifest_download_flow(self) -> None:
        csv_bytes = (
            "word,frequency\n"
            "كتاب,50\n"
            "مدرسة,40\n"
            "مكتبة,30\n"
            "حاسوب,20\n"
            "معجم,10\n"
        ).encode("utf-8")
        upload_res = self.client.post(
            "/api/v1/datasets/upload",
            files={"file": ("fixture.csv", csv_bytes, "text/csv")},
            data={"dataset_name": "Unit Test Arabic Fixture"},
        )
        self.assertEqual(upload_res.status_code, 201)
        payload = upload_res.json()
        dataset_id = payload["manifest"]["dataset_id"]
        self.assertEqual(payload["manifest"]["unique_words"], 5)

        list_res = self.client.get("/api/v1/datasets")
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.json()["count"], 1)

        stats_res = self.client.get(f"/api/v1/datasets/{dataset_id}/statistics")
        self.assertEqual(stats_res.status_code, 200)
        self.assertTrue(stats_res.json()["has_frequency_data"])

        proc_res = self.client.post(
            f"/api/v1/datasets/{dataset_id}/process",
            json={
                "normalization_profile": {"normalize_ta_marbuta": True},
                "deduplicate_by_normalized": False,
            },
        )
        self.assertEqual(proc_res.status_code, 200)

        err_res = self.client.post(
            f"/api/v1/datasets/{dataset_id}/generate-errors",
            json={"error_rate": 1.0, "max_errors_per_word": 1, "random_seed": 7},
        )
        self.assertEqual(err_res.status_code, 200)
        self.assertEqual(err_res.json()["total_pairs_generated"], 5)

        split_res = self.client.post(
            f"/api/v1/datasets/{dataset_id}/split",
            json={
                "train_ratio": 0.6,
                "validation_ratio": 0.2,
                "test_ratio": 0.2,
                "random_seed": 7,
            },
        )
        self.assertEqual(split_res.status_code, 200)
        self.assertTrue(split_res.json()["duplicate_leakage_verified_zero"])

        manifest_res = self.client.get(f"/api/v1/datasets/{dataset_id}/manifest")
        self.assertEqual(manifest_res.status_code, 200)

        dl_res = self.client.get(
            f"/api/v1/datasets/{dataset_id}/download?artifact=processed"
        )
        self.assertEqual(dl_res.status_code, 200)

    def test_custom_dataset_dir_storage_and_traversal_confinement(self) -> None:
        from backend.app.models.schemas import DatasetProcessRequest
        from backend.app.services.dataset_pipeline.storage import DatasetStorageService

        with tempfile.TemporaryDirectory() as custom_tmp:
            custom_dir = Path(custom_tmp) / "custom_corpus_dir"
            settings = Settings(
                dataset_dir=str(custom_dir),
                max_dataset_upload_bytes=1024 * 1024,
            )
            service = DatasetStorageService(settings)

            tsv_bytes = (
                "rank\tlemma\tper_million\n"
                "1\tال\t171381.124\n"
                "2\tو\t52765.341\n"
            ).encode("utf-8")
            uploaded = service.upload_dataset(
                raw_bytes=tsv_bytes,
                original_filename="shiberu_fixture.tsv",
                dataset_name="Custom Dir Fixture",
            )
            dataset_id = uploaded.manifest.dataset_id

            detail = service.get_dataset_detail(dataset_id)
            self.assertEqual(detail.manifest.valid_records, 2)
            self.assertIsNone(detail.sample_records[0].frequency)
            self.assertEqual(detail.sample_records[0].metadata["rank"], "1")
            self.assertEqual(
                detail.sample_records[0].metadata["per_million"], "171381.124"
            )

            stats = service.get_statistics(dataset_id)
            self.assertFalse(stats.has_frequency_data)

            reprocessed = service.process_dataset(dataset_id, DatasetProcessRequest())
            self.assertEqual(reprocessed.manifest.valid_records, 2)

            raw_artifact, _ = service.resolve_download_artifact(dataset_id, "raw")
            proc_artifact, _ = service.resolve_download_artifact(dataset_id, "processed")
            self.assertTrue(raw_artifact.resolve().is_relative_to(custom_dir.resolve()))
            self.assertTrue(proc_artifact.resolve().is_relative_to(custom_dir.resolve()))

            # Tampered manifest paths escaping dataset_dir must still be rejected
            manifest_path = settings.dataset_manifests_path / f"{dataset_id}.json"
            manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_data["processed_relative_path"] = "../../outside.jsonl"
            manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

            with self.assertRaises(IngestionValidationError) as ctx:
                service.get_statistics(dataset_id)
            self.assertEqual(ctx.exception.code, "UNSAFE_FILE_PATH")


if __name__ == "__main__":
    unittest.main()
