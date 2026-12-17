from __future__ import annotations

import json
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class WorkspaceStructureTests(unittest.TestCase):
    """Verify foundational architecture layout and config schemas without external deps."""

    def test_required_top_level_directories_exist(self) -> None:
        required_dirs = [
            "frontend",
            "backend",
            "cpp_engine",
            "algorithms",
            "dataset",
            "experiments",
            "benchmarks",
            "statistical_analysis",
            "results",
            "tests",
            "documentation",
            "scripts",
        ]
        for directory in required_dirs:
            path = PROJECT_ROOT / directory
            self.assertTrue(path.is_dir(), f"Missing required directory: {directory}")

    def test_baseline_experiment_template_valid_json(self) -> None:
        template_path = (
            PROJECT_ROOT / "experiments" / "configs" / "baseline_experiment.example.json"
        )
        self.assertTrue(template_path.is_file())
        data = json.loads(template_path.read_text(encoding="utf-8"))
        self.assertEqual(
            data["algorithms"], ["bk_tree", "symspell", "trie_levenshtein"]
        )
        self.assertEqual(data["distance_metric"], "levenshtein")

    def test_corpus_schema_valid_json(self) -> None:
        schema_path = PROJECT_ROOT / "dataset" / "schemas" / "corpus_schema.json"
        self.assertTrue(schema_path.is_file())
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["encoding"]["const"], "utf-8")


try:
    from fastapi.testclient import TestClient
    from backend.app.main import create_app

    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False


@unittest.skipUnless(FASTAPI_AVAILABLE, "FastAPI is not installed in this Python runtime")
class FastApiHealthEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app())

    def test_health_endpoint_returns_ok(self) -> None:
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["service"], "ArabicSpellBench API")

    def test_architecture_endpoint_lists_three_algorithms(self) -> None:
        response = self.client.get("/api/v1/system/architecture")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        ids = [alg["id"] for alg in payload["algorithms"]]
        self.assertEqual(ids, ["bk_tree", "symspell", "trie_levenshtein"])


if __name__ == "__main__":
    unittest.main()
