from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CPP_CLI_BASE = PROJECT_ROOT / "cpp_engine" / "build" / "arabic_spell_bench_cli"

CPP_CLI_BIN = (
    CPP_CLI_BASE.with_suffix(".exe")
    if CPP_CLI_BASE.with_suffix(".exe").is_file()
    else CPP_CLI_BASE
)

try:
    from fastapi.testclient import TestClient
    from backend.app.core.config import Settings, get_settings
    from backend.app.main import create_app

    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False


@unittest.skipUnless(
    FASTAPI_AVAILABLE and CPP_CLI_BIN.is_file(),
    "FastAPI or compiled C++ binary is not available in this Python runtime",
)
class SpellCheckApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tmpdir.name)
        self.settings = Settings(
            dataset_dir=str(self.root / "dataset"),
            cpp_engine_binary=str(CPP_CLI_BIN),
        )
        self.app = create_app()
        self.app.dependency_overrides[get_settings] = lambda: self.settings
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_availability_and_end_to_end_all_three_algorithms(self) -> None:
        avail = self.client.get("/api/v1/spellcheck/availability")
        self.assertEqual(avail.status_code, 200)
        avail_data = avail.json()
        self.assertTrue(avail_data["cpp_engine_binary_present"])
        self.assertTrue(avail_data["algorithms"]["bk_tree"])
        self.assertTrue(avail_data["algorithms"]["symspell"])
        self.assertTrue(avail_data["algorithms"]["trie_levenshtein"])

        csv_content = "word,frequency\nكتاب,420\nكاتب,180\nمكتبة,\n".encode("utf-8")
        upload_resp = self.client.post(
            "/api/v1/datasets/upload",
            files={"file": ("arabic.csv", csv_content, "text/csv")},
            data={"dataset_name": "Arabic Three-Algorithm Corpus"},
        )
        self.assertEqual(upload_resp.status_code, 201)
        dataset_id = upload_resp.json()["manifest"]["dataset_id"]

        for alg in ("bk_tree", "symspell", "trie_levenshtein"):
            spell_resp = self.client.post(
                "/api/v1/spellcheck",
                json={
                    "text": "كتااب مكتبه",
                    "algorithm": alg,
                    "dataset_id": dataset_id,
                    "max_edit_distance": 1,
                    "prefix_length": 6,
                    "distance_metric": "levenshtein",
                    "top_k": 5,
                    "normalization_profile": {
                        "unicode_normalization": "NFC",
                        "normalize_alif": False,
                        "normalize_alif_maqsura": False,
                        "normalize_ta_marbuta": True,
                        "strip_diacritics": False,
                        "strip_tatweel": True,
                        "normalize_whitespace": True,
                    },
                },
            )
            self.assertEqual(spell_resp.status_code, 200, spell_resp.text)
            body = spell_resp.json()
            self.assertEqual(body["algorithm"], alg)
            self.assertEqual(body["query_tokens"], 2)
            self.assertEqual(body["suggestions"][0]["candidates"][0]["term"], "كتاب")
            self.assertEqual(body["suggestions"][0]["candidates"][0]["frequency"], 420)
            self.assertEqual(body["suggestions"][1]["candidates"][0]["term"], "مكتبة")
            self.assertIsNone(body["suggestions"][1]["candidates"][0]["frequency"])
            if alg == "symspell":
                self.assertEqual(body["prefix_length"], 6)
                self.assertGreater(body["index_statistics"]["delete_key_count"], 0)
            elif alg == "trie_levenshtein":
                self.assertEqual(body["index_statistics"]["terminal_node_count"], 3)
                self.assertGreater(body["index_statistics"]["node_count"], 3)
                self.assertGreater(body["suggestions"][0]["states_visited"], 0)
            else:
                self.assertEqual(body["index_statistics"]["node_count"], 3)

        for lev_only_alg in ("symspell", "trie_levenshtein"):
            dl_resp = self.client.post(
                "/api/v1/spellcheck",
                json={
                    "text": "كتاب",
                    "algorithm": lev_only_alg,
                    "dataset_id": dataset_id,
                    "max_edit_distance": 1,
                    "distance_metric": "damerau_levenshtein",
                    "top_k": 5,
                    "normalization_profile": {},
                },
            )
            self.assertEqual(dl_resp.status_code, 422)
            self.assertEqual(dl_resp.json()["error"]["code"], "UNSUPPORTED_METRIC")


if __name__ == "__main__":
    unittest.main()
