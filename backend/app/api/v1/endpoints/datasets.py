
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import DatasetValidationError, PayloadTooLargeError
from backend.app.models.schemas import (
    ArabicNormalizationProfile,
    DatasetDetailResponse,
    DatasetListResponse,
    DatasetManifest,
    DatasetProcessRequest,
    DatasetSplitRequest,
    DatasetSplitSummary,
    DatasetStatistics,
    SyntheticErrorGenerationRequest,
    SyntheticErrorSummary,
    SyntheticErrorSplitSummary,
)
from backend.app.services.dataset_pipeline.storage import DatasetStorageService

router = APIRouter(prefix="/datasets", tags=["Datasets"])

UPLOAD_CHUNK_BYTES = 64 * 1024


def get_storage(
    settings: Settings = Depends(get_settings),
) -> DatasetStorageService:
    return DatasetStorageService(settings)


@router.post("/upload", response_model=DatasetDetailResponse, status_code=201)
async def upload_dataset(
    file: UploadFile = File(...),
    dataset_name: str = Form(...),
    source_name: Optional[str] = Form(default=None),
    source_url: Optional[str] = Form(default=None),
    license_info: Optional[str] = Form(default=None),
    normalization_json: Optional[str] = Form(default=None),
    settings: Settings = Depends(get_settings),
    storage: DatasetStorageService = Depends(get_storage),
) -> DatasetDetailResponse:
    """Upload, validate, clean, normalize, and persist an Arabic corpus file."""
    if not file.filename:
        raise DatasetValidationError(
            "Uploaded file must include a filename.",
            code="MISSING_FILENAME",
            status_code=400,
        )

    norm_profile: Optional[ArabicNormalizationProfile] = None
    if normalization_json and normalization_json.strip():
        try:
            norm_profile = ArabicNormalizationProfile.model_validate_json(
                normalization_json
            )
        except Exception as exc:
            raise DatasetValidationError(
                f"Invalid normalization_json configuration: {exc}",
                code="INVALID_NORMALIZATION_CONFIG",
                status_code=422,
            ) from exc

    chunks: list[bytes] = []
    total_bytes = 0

    while True:
        chunk = await file.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break

        total_bytes += len(chunk)

        if total_bytes > settings.max_dataset_upload_bytes:
            raise PayloadTooLargeError(
                max_bytes=settings.max_dataset_upload_bytes,
                actual_bytes=total_bytes,
            )

        chunks.append(chunk)

    raw_bytes = b"".join(chunks)

    return storage.upload_dataset(
        raw_bytes=raw_bytes,
        original_filename=file.filename,
        dataset_name=dataset_name,
        source_name=source_name,
        source_url=source_url,
        license_info=license_info,
        normalization_profile=norm_profile,
    )


@router.get("", response_model=DatasetListResponse)
def list_datasets(
    storage: DatasetStorageService = Depends(get_storage),
) -> DatasetListResponse:
    """List all persisted dataset manifests ordered by upload timestamp."""
    manifests = storage.list_datasets()
    return DatasetListResponse(datasets=manifests, count=len(manifests))


@router.get("/{dataset_id}", response_model=DatasetDetailResponse)
def get_dataset_detail(
    dataset_id: str,
    storage: DatasetStorageService = Depends(get_storage),
) -> DatasetDetailResponse:
    """Return manifest, computed statistics, and sample records for a dataset."""
    return storage.get_dataset_detail(dataset_id)


@router.get("/{dataset_id}/statistics", response_model=DatasetStatistics)
def get_dataset_statistics(
    dataset_id: str,
    storage: DatasetStorageService = Depends(get_storage),
) -> DatasetStatistics:
    """Return exact statistics calculated from the processed dataset records."""
    return storage.get_statistics(dataset_id)


@router.post("/{dataset_id}/process", response_model=DatasetDetailResponse)
def process_dataset(
    dataset_id: str,
    request: DatasetProcessRequest,
    storage: DatasetStorageService = Depends(get_storage),
) -> DatasetDetailResponse:
    """Reprocess the immutable raw dataset using updated Arabic normalization rules."""
    return storage.process_dataset(dataset_id, request)


@router.post(
    "/{dataset_id}/generate-errors",
    response_model=SyntheticErrorSummary,
)
def generate_dataset_errors(
    dataset_id: str,
    request: SyntheticErrorGenerationRequest,
    storage: DatasetStorageService = Depends(get_storage),
) -> SyntheticErrorSummary:
    """Generate deterministic synthetic evaluation errors."""
    return storage.generate_errors_for_dataset(dataset_id, request)


@router.post("/{dataset_id}/split", response_model=DatasetSplitSummary)
def split_dataset(
    dataset_id: str,
    request: DatasetSplitRequest,
    storage: DatasetStorageService = Depends(get_storage),
) -> DatasetSplitSummary:
    """Create reproducible zero-leakage train/validation/test splits."""
    return storage.split_dataset(dataset_id, request)


@router.post(
    "/{dataset_id}/split-synthetic-errors",
    response_model=SyntheticErrorSplitSummary,
)
def split_synthetic_errors(
    dataset_id: str,
    storage: DatasetStorageService = Depends(get_storage),
) -> SyntheticErrorSplitSummary:
    """Partition synthetic typo pairs using the original word split assignments."""
    return storage.split_synthetic_errors(dataset_id)


@router.get("/{dataset_id}/manifest", response_model=DatasetManifest)
def get_dataset_manifest(
    dataset_id: str,
    storage: DatasetStorageService = Depends(get_storage),
) -> DatasetManifest:
    """Return the full provenance manifest for a dataset."""
    return storage.get_manifest(dataset_id)


@router.get("/{dataset_id}/download")
def download_dataset_artifact(
    dataset_id: str,
    artifact: str = Query(
        default="processed",
        description=(
            "Artifact to download: raw, processed, manifest, synthetic_errors, "
            "split_train, split_validation, split_test, synthetic_error_train, "
            "synthetic_error_validation, synthetic_error_test"
        ),
    ),
    storage: DatasetStorageService = Depends(get_storage),
) -> FileResponse:
    """Download a persisted dataset file or derived evaluation artifact."""
    file_path, download_filename = storage.resolve_download_artifact(
        dataset_id, artifact
    )

    return FileResponse(
        path=file_path,
        filename=download_filename,
        media_type="application/octet-stream",
    )
