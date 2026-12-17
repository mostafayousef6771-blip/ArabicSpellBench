from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.app.models.schemas import ApiErrorDetail, ApiErrorResponse

logger = logging.getLogger(__name__)


class ArabicSpellBenchError(Exception):
    """Base domain exception for structured API error responses."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


class EngineNotBuiltError(ArabicSpellBenchError):
    def __init__(self, binary_relative_path: str) -> None:
        from pathlib import Path

        p = Path(binary_relative_path)
        safe_display = p.name if p.is_absolute() else binary_relative_path
        super().__init__(
            code="CPP_ENGINE_NOT_BUILT",
            message=(
                f"C++17 benchmark executable not found at '{safe_display}'. "
                "Build cpp_engine with CMake before running experiments."
            ),
            status_code=503,
            details={"binary_path": safe_display},
        )


class NotImplementedInPhaseError(ArabicSpellBenchError):
    def __init__(self, feature_name: str) -> None:
        super().__init__(
            code="NOT_IMPLEMENTED_IN_PHASE_01",
            message=(
                f"'{feature_name}' is intentionally unimplemented in Phase 01 "
                "(foundation architecture)."
            ),
            status_code=501,
            details={"feature": feature_name},
        )


class DatasetNotFoundError(ArabicSpellBenchError):
    def __init__(self, dataset_id: str) -> None:
        super().__init__(
            code="DATASET_NOT_FOUND",
            message=f"Dataset '{dataset_id}' does not exist.",
            status_code=404,
            details={"dataset_id": dataset_id},
        )


class DatasetValidationError(ArabicSpellBenchError):
    def __init__(
        self,
        message: str,
        code: str = "DATASET_VALIDATION_ERROR",
        status_code: int = 422,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status_code,
            details=details,
        )


class PayloadTooLargeError(ArabicSpellBenchError):
    def __init__(self, max_bytes: int, actual_bytes: Optional[int] = None) -> None:
        super().__init__(
            code="PAYLOAD_TOO_LARGE",
            message=(
                f"Uploaded dataset exceeds maximum allowed size of {max_bytes} bytes."
            ),
            status_code=413,
            details={"max_bytes": max_bytes, "actual_bytes": actual_bytes},
        )


class UnsafePathError(ArabicSpellBenchError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            code="UNSAFE_FILE_PATH",
            message=detail,
            status_code=400,
        )


class AlgorithmNotImplementedError(ArabicSpellBenchError):
    def __init__(self, algorithm: str) -> None:
        super().__init__(
            code="ALGORITHM_NOT_IMPLEMENTED",
            message=(
                f"Algorithm '{algorithm}' is not implemented yet in ArabicSpellBench. "
                "Implemented algorithms: 'bk_tree', 'symspell', 'trie_levenshtein'."
            ),
            status_code=501,
            details={"algorithm": algorithm},
        )


class UnsupportedMetricError(ArabicSpellBenchError):
    def __init__(self, algorithm: str, metric: str, reason: str) -> None:
        super().__init__(
            code="UNSUPPORTED_METRIC",
            message=reason,
            status_code=422,
            details={"algorithm": algorithm, "metric": metric},
        )


class EngineExecutionError(ArabicSpellBenchError):
    def __init__(
        self,
        message: str,
        code: str = "CPP_ENGINE_EXECUTION_ERROR",
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=status_code,
            details=details,
        )


def _build_error_payload(
    code: str,
    message: str,
    request_path: str,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    payload = ApiErrorResponse(
        error=ApiErrorDetail(code=code, message=message, details=details),
        request_path=request_path,
        timestamp_utc=datetime.now(timezone.utc),
    )
    return payload.model_dump(mode="json")


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized JSON error handlers to the FastAPI application."""

    @app.exception_handler(ArabicSpellBenchError)
    async def handle_domain_error(
        request: Request, exc: ArabicSpellBenchError
    ) -> JSONResponse:
        logger.warning("Domain error [%s]: %s", exc.code, exc.message)
        return JSONResponse(
            status_code=exc.status_code,
            content=_build_error_payload(
                code=exc.code,
                message=exc.message,
                request_path=request.url.path,
                details=exc.details,
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_build_error_payload(
                code=f"HTTP_{exc.status_code}",
                message=str(exc.detail),
                request_path=request.url.path,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_build_error_payload(
                code="REQUEST_VALIDATION_ERROR",
                message="Request payload failed schema validation.",
                request_path=request.url.path,
                details={"validation_errors": exc.errors()},
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled server exception at %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content=_build_error_payload(
                code="INTERNAL_SERVER_ERROR",
                message="An unexpected internal error occurred.",
                request_path=request.url.path,
            ),
        )
