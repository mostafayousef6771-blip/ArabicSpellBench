from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

from backend.app.core.config import Settings
from backend.app.core.errors import (
    AlgorithmNotImplementedError,
    EngineExecutionError,
    EngineNotBuiltError,
    UnsupportedMetricError,
)
from backend.app.models.schemas import (
    AlgorithmId,
    ArabicNormalizationProfile,
    EditDistanceMetric,
)


@dataclass(frozen=True)
class EngineHealthResult:
    available: bool
    binary_relative_path: str
    raw_info: Dict[str, Any] | None = None


class CppEngineRunner:
    """Subprocess interface separating Python FastAPI from the C++17 engine binary."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def binary_path(self) -> Path:
        return self._settings.cpp_engine_binary_path

    def is_binary_available(self) -> bool:
        path = self.binary_path
        return path.exists() and path.is_file()

    def probe_health(self, timeout_seconds: float = 5.0) -> EngineHealthResult:
        if not self.is_binary_available():
            return EngineHealthResult(
                available=False,
                binary_relative_path=self._settings.cpp_engine_binary,
                raw_info=None,
            )

        try:
            completed = subprocess.run(
                [str(self.binary_path), "--health"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=timeout_seconds,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            return EngineHealthResult(
                available=False,
                binary_relative_path=self._settings.cpp_engine_binary,
                raw_info={"error": str(exc)},
            )

        if completed.returncode != 0:
            return EngineHealthResult(
                available=False,
                binary_relative_path=self._settings.cpp_engine_binary,
                raw_info={"stderr": completed.stderr.strip()},
            )

        try:
            parsed = json.loads(completed.stdout)
        except json.JSONDecodeError:
            parsed = {"stdout": completed.stdout.strip()}

        return EngineHealthResult(
            available=True,
            binary_relative_path=self._settings.cpp_engine_binary,
            raw_info=parsed,
        )

    def check_algorithm_availability(self) -> Dict[str, bool]:
        defaults = {
            AlgorithmId.BK_TREE.value: False,
            AlgorithmId.SYMSPELL.value: False,
            AlgorithmId.TRIE_LEVENSHTEIN.value: False,
        }
        health = self.probe_health()
        if not health.available or not isinstance(health.raw_info, dict):
            return defaults

        algs = health.raw_info.get("algorithms")
        if not isinstance(algs, dict):
            return defaults

        return {
            key: bool(algs.get(key, False))
            for key in defaults
        }

    def run_spell_check(
        self,
        *,
        algorithm: AlgorithmId,
        dictionary_path: Path,
        queries: List[str],
        max_edit_distance: int,
        distance_metric: EditDistanceMetric,
        top_k: int,
        normalization_profile: ArabicNormalizationProfile,
        prefix_length: int = 7,
        timeout_seconds: float = 15.0,
    ) -> Dict[str, Any]:
        if not self.is_binary_available():
            raise EngineNotBuiltError(self._settings.cpp_engine_binary)

        if algorithm not in (
            AlgorithmId.BK_TREE,
            AlgorithmId.SYMSPELL,
            AlgorithmId.TRIE_LEVENSHTEIN,
        ):
            raise AlgorithmNotImplementedError(algorithm.value)

        if (
            algorithm == AlgorithmId.SYMSPELL
            and distance_metric != EditDistanceMetric.LEVENSHTEIN
        ):
            raise UnsupportedMetricError(
                algorithm=algorithm.value,
                metric=distance_metric.value,
                reason=(
                    "SymSpell supports only 'levenshtein' distance; "
                    "'damerau_levenshtein' is rejected because symmetric-delete candidate "
                    "generation does not guarantee completeness for unrestricted transpositions."
                ),
            )

        if (
            algorithm == AlgorithmId.TRIE_LEVENSHTEIN
            and distance_metric != EditDistanceMetric.LEVENSHTEIN
        ):
            raise UnsupportedMetricError(
                algorithm=algorithm.value,
                metric=distance_metric.value,
                reason=(
                    "Trie + Levenshtein Automaton supports only 'levenshtein' distance; "
                    "'damerau_levenshtein' is rejected because standard Levenshtein automaton "
                    "transitions do not model transpositions."
                ),
            )

        cmd: List[str] = [
            str(self.binary_path),
            "--run",
            "--algorithm",
            algorithm.value,
            "--dictionary",
            str(dictionary_path),
            "--max-distance",
            str(max_edit_distance),
            "--metric",
            distance_metric.value,
            "--top-k",
            str(top_k),
            "--normalize-query",
            "--unicode-norm",
            normalization_profile.unicode_normalization or "none",
            "--normalize-alif"
            if normalization_profile.normalize_alif
            else "--no-normalize-alif",
            "--normalize-alif-maqsura"
            if normalization_profile.normalize_alif_maqsura
            else "--no-normalize-alif-maqsura",
            "--normalize-ta-marbuta"
            if normalization_profile.normalize_ta_marbuta
            else "--no-normalize-ta-marbuta",
            "--strip-diacritics"
            if normalization_profile.strip_diacritics
            else "--no-strip-diacritics",
            "--strip-tatweel"
            if normalization_profile.strip_tatweel
            else "--no-strip-tatweel",
            "--normalize-whitespace"
            if normalization_profile.normalize_whitespace
            else "--no-normalize-whitespace",
        ]

        if algorithm == AlgorithmId.SYMSPELL:
            cmd.extend(["--prefix-length", str(prefix_length)])

        for token in queries:
            cmd.extend(["--query", token])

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
            raise EngineExecutionError(
                f"C++17 engine timed out after {timeout_seconds:.1f}s.",
                code="CPP_ENGINE_TIMEOUT",
                status_code=504,
            ) from exc
        except OSError as exc:
            raise EngineExecutionError(
                f"Failed to invoke C++17 engine binary: {exc}",
                code="CPP_ENGINE_INVOKE_ERROR",
                status_code=500,
            ) from exc

        if completed.returncode != 0:
            err_msg = completed.stderr.strip() or f"C++ engine exited with code {completed.returncode}"
            err_code = "CPP_ENGINE_EXECUTION_ERROR"
            try:
                err_json = json.loads(completed.stderr)
                if isinstance(err_json, dict):
                    err_code = str(err_json.get("error", err_code))
                    err_msg = str(err_json.get("message", err_msg))
            except json.JSONDecodeError:
                pass

            if completed.returncode == 2 or err_code == "ALGORITHM_NOT_IMPLEMENTED":
                raise AlgorithmNotImplementedError(algorithm.value)
            if err_code == "UNSUPPORTED_METRIC":
                raise UnsupportedMetricError(
                    algorithm=algorithm.value,
                    metric=distance_metric.value,
                    reason=err_msg,
                )
            raise EngineExecutionError(
                err_msg,
                code=err_code,
                status_code=422 if completed.returncode == 1 else 500,
            )

        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise EngineExecutionError(
                "C++17 engine returned invalid JSON output.",
                code="CPP_ENGINE_INVALID_OUTPUT",
                status_code=500,
            ) from exc

        if not isinstance(payload, dict) or payload.get("status") != "ok":
            raise EngineExecutionError(
                "C++17 engine returned an unexpected response structure.",
                code="CPP_ENGINE_INVALID_OUTPUT",
                status_code=500,
            )

        return payload
