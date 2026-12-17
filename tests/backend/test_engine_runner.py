from __future__ import annotations

import json
import subprocess
import unittest
from unittest.mock import patch

from backend.app.core.config import Settings
from backend.app.core.errors import (
    EngineExecutionError,
    EngineNotBuiltError,
    UnsupportedMetricError,
)
from backend.app.models.schemas import (
    AlgorithmId,
    ArabicNormalizationProfile,
    EditDistanceMetric,
)
from backend.app.services.engine_runner import CppEngineRunner


class EngineRunnerTests(unittest.TestCase):
    def setUp(self):
        self.runner = CppEngineRunner(
            Settings(cpp_engine_binary="fake-engine.exe")
        )
        self.args = dict(
            algorithm=AlgorithmId.BK_TREE,
            dictionary_path=__import__("pathlib").Path("dictionary.jsonl"),
            queries=["كتاب"],
            max_edit_distance=2,
            distance_metric=EditDistanceMetric.LEVENSHTEIN,
            top_k=5,
            normalization_profile=ArabicNormalizationProfile(),
        )

    def test_missing_binary(self):
        with patch.object(self.runner, "is_binary_available", return_value=False):
            with self.assertRaises(EngineNotBuiltError):
                self.runner.run_spell_check(**self.args)

    def test_timeout(self):
        with patch.object(self.runner, "is_binary_available", return_value=True):
            with patch(
                "backend.app.services.engine_runner.subprocess.run",
                side_effect=subprocess.TimeoutExpired("engine", 15),
            ):
                with self.assertRaises(EngineExecutionError) as ctx:
                    self.runner.run_spell_check(**self.args)

        self.assertEqual(ctx.exception.code, "CPP_ENGINE_TIMEOUT")
        self.assertEqual(ctx.exception.status_code, 504)

    def test_invocation_error(self):
        with patch.object(self.runner, "is_binary_available", return_value=True):
            with patch(
                "backend.app.services.engine_runner.subprocess.run",
                side_effect=OSError("simulated error"),
            ):
                with self.assertRaises(EngineExecutionError) as ctx:
                    self.runner.run_spell_check(**self.args)

        self.assertEqual(ctx.exception.code, "CPP_ENGINE_INVOKE_ERROR")

    def test_nonzero_return_code(self):
        result = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="execution failed"
        )
        with patch.object(self.runner, "is_binary_available", return_value=True):
            with patch(
                "backend.app.services.engine_runner.subprocess.run",
                return_value=result,
            ):
                with self.assertRaises(EngineExecutionError) as ctx:
                    self.runner.run_spell_check(**self.args)

        self.assertEqual(ctx.exception.code, "CPP_ENGINE_EXECUTION_ERROR")
        self.assertEqual(ctx.exception.status_code, 422)

    def test_invalid_json(self):
        result = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="not-json", stderr=""
        )
        with patch.object(self.runner, "is_binary_available", return_value=True):
            with patch(
                "backend.app.services.engine_runner.subprocess.run",
                return_value=result,
            ):
                with self.assertRaises(EngineExecutionError) as ctx:
                    self.runner.run_spell_check(**self.args)

        self.assertEqual(ctx.exception.code, "CPP_ENGINE_INVALID_OUTPUT")

    def test_unexpected_response_structure(self):
        result = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=json.dumps({"status": "failed"}), stderr=""
        )
        with patch.object(self.runner, "is_binary_available", return_value=True):
            with patch(
                "backend.app.services.engine_runner.subprocess.run",
                return_value=result,
            ):
                with self.assertRaises(EngineExecutionError) as ctx:
                    self.runner.run_spell_check(**self.args)

        self.assertEqual(ctx.exception.code, "CPP_ENGINE_INVALID_OUTPUT")

    def test_successful_response(self):
        payload = {"status": "ok", "algorithm": "bk_tree"}
        result = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=json.dumps(payload), stderr=""
        )
        with patch.object(self.runner, "is_binary_available", return_value=True):
            with patch(
                "backend.app.services.engine_runner.subprocess.run",
                return_value=result,
            ):
                response = self.runner.run_spell_check(**self.args)

        self.assertEqual(response, payload)

    def test_symspell_rejects_damerau_metric(self):
        args = dict(self.args)
        args["algorithm"] = AlgorithmId.SYMSPELL
        args["distance_metric"] = EditDistanceMetric.DAMERAU_LEVENSHTEIN

        with patch.object(self.runner, "is_binary_available", return_value=True):
            with self.assertRaises(UnsupportedMetricError):
                self.runner.run_spell_check(**args)


if __name__ == "__main__":
    unittest.main()
