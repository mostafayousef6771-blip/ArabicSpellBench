from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Dict, List

from benchmarks.config import (
    BenchmarkEngineError,
    BenchmarkEngineNotBuiltError,
    BenchmarkMetricError,
    BenchmarkNormalizationConfig,
)


class CppEngineAlgorithmAdapter:
    """Adapter invoking the compiled C++17 engine --benchmark command via subprocess."""

    def __init__(self, settings: Any) -> None:
        self._settings = settings

    @property
    def binary_path(self) -> Path:
        return self._settings.cpp_engine_binary_path

    def is_available(self) -> bool:
        p = self.binary_path
        return p.exists() and p.is_file()

    def probe_version_and_health(self, timeout_seconds: float = 5.0) -> Dict[str, Any]:
        if not self.is_available():
            return {"available": False, "binary_path": self._settings.cpp_engine_binary}
        try:
            res = subprocess.run(
                [str(self.binary_path), "--health"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=timeout_seconds,
                check=False,
            )
            if res.returncode != 0:
                return {"available": False, "stderr": res.stderr.strip()}
            return {"available": True, "health": json.loads(res.stdout)}
        except Exception as exc:
            return {"available": False, "error": str(exc)}

    def run_benchmark(
        self,
        *,
        algorithm: str,
        dictionary_path: Path,
        queries_file: Path,
        max_edit_distance: int,
        distance_metric: str,
        top_k: int,
        warmup_runs: int,
        measured_trials: int,
        normalize_query: bool,
        normalization: BenchmarkNormalizationConfig,
        symspell_prefix_length: int = 7,
        include_predictions: bool = True,
        timeout_seconds: float = 120.0,
    ) -> Dict[str, Any]:
        if not self.is_available():
            raise BenchmarkEngineNotBuiltError(self._settings.cpp_engine_binary)

        cmd: List[str] = [
            str(self.binary_path),
            "--benchmark",
            "--algorithm",
            algorithm,
            "--dictionary",
            str(dictionary_path),
            "--queries-file",
            str(queries_file),
            "--max-distance",
            str(max_edit_distance),
            "--metric",
            distance_metric,
            "--top-k",
            str(top_k),
            "--warmup-runs",
            str(warmup_runs),
            "--measured-trials",
            str(measured_trials),
            "--normalize-query" if normalize_query else "--no-normalize-query",
            "--include-predictions" if include_predictions else "--no-include-predictions",
            "--unicode-norm",
            normalization.unicode_normalization or "none",
            "--normalize-alif" if normalization.normalize_alif else "--no-normalize-alif",
            "--normalize-alif-maqsura"
            if normalization.normalize_alif_maqsura
            else "--no-normalize-alif-maqsura",
            "--normalize-ta-marbuta"
            if normalization.normalize_ta_marbuta
            else "--no-normalize-ta-marbuta",
            "--strip-diacritics" if normalization.strip_diacritics else "--no-strip-diacritics",
            "--strip-tatweel" if normalization.strip_tatweel else "--no-strip-tatweel",
            "--normalize-whitespace"
            if normalization.normalize_whitespace
            else "--no-normalize-whitespace",
        ]

        if algorithm == "symspell":
            cmd.extend(["--prefix-length", str(symspell_prefix_length)])

        try:
            completed = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise BenchmarkEngineError(
                f"C++17 benchmark timed out for '{algorithm}' after {timeout_seconds:.1f}s.",
                code="CPP_BENCHMARK_TIMEOUT",
                status_code=504,
            ) from exc
        except OSError as exc:
            raise BenchmarkEngineError(
                f"Failed to launch C++17 benchmark binary: {exc}",
                code="CPP_ENGINE_INVOKE_ERROR",
                status_code=500,
            ) from exc

        if completed.returncode != 0:
            err_code = "CPP_BENCHMARK_ERROR"
            err_msg = completed.stderr.strip() or f"Exited with code {completed.returncode}"
            try:
                err_obj = json.loads(completed.stderr)
                if isinstance(err_obj, dict):
                    err_code = str(err_obj.get("error", err_code))
                    err_msg = str(err_obj.get("message", err_msg))
            except json.JSONDecodeError:
                pass
            if err_code == "UNSUPPORTED_METRIC":
                raise BenchmarkMetricError(
                    algorithm=algorithm,
                    metric=distance_metric,
                    reason=err_msg,
                )
            raise BenchmarkEngineError(
                err_msg,
                code=err_code,
                status_code=422 if completed.returncode == 1 else 500,
            )

        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise BenchmarkEngineError(
                "C++17 engine benchmark returned malformed JSON.",
                code="CPP_ENGINE_INVALID_OUTPUT",
                status_code=500,
            ) from exc

        if not isinstance(payload, dict) or payload.get("status") != "ok":
            raise BenchmarkEngineError(
                "C++17 engine benchmark returned unexpected status.",
                code="CPP_ENGINE_INVALID_OUTPUT",
                status_code=500,
            )
        return payload
