from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def resolve_project_root() -> Path:
    """Resolve repository root relative to this module without hardcoded paths."""
    return Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Structured backend configuration loaded from environment and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ArabicSpellBench API"
    app_version: str = "0.1.0"
    environment: str = Field(default="development")
    log_level: str = Field(default="INFO")

    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000)
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000"
    )

    # Relative workspace paths resolved against project root
    cpp_engine_build_dir: str = Field(default="cpp_engine/build")
    cpp_engine_binary: str = Field(default="cpp_engine/build/arabic_spell_bench_cli")
    dataset_dir: str = Field(default="dataset")
    max_dataset_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1024)
    experiments_dir: str = Field(default="experiments")
    benchmarks_dir: str = Field(default="benchmarks")
    results_dir: str = Field(default="results")

    @property
    def project_root(self) -> Path:
        return resolve_project_root()

    @property
    def cors_origin_list(self) -> List[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    def resolve_path(self, relative_or_env_path: str) -> Path:
        candidate = Path(relative_or_env_path)
        if candidate.is_absolute():
            return candidate
        return (self.project_root / candidate).resolve()

    @property
    def cpp_engine_binary_path(self) -> Path:
        base = self.resolve_path(self.cpp_engine_binary)
        if base.exists():
            return base
        if not base.suffix:
            exe_candidate = base.with_suffix(".exe")
            if exe_candidate.exists():
                return exe_candidate
        return base

    @property
    def dataset_path(self) -> Path:
        return self.resolve_path(self.dataset_dir)

    @property
    def dataset_raw_path(self) -> Path:
        return self.dataset_path / "raw"

    @property
    def dataset_processed_path(self) -> Path:
        return self.dataset_path / "processed"

    @property
    def dataset_manifests_path(self) -> Path:
        return self.dataset_path / "manifests"

    @property
    def dataset_synthetic_errors_path(self) -> Path:
        return self.dataset_path / "synthetic_errors"

    @property
    def dataset_splits_path(self) -> Path:
        return self.dataset_path / "splits"

    def ensure_dataset_directories(self) -> None:
        for path in (
            self.dataset_raw_path,
            self.dataset_processed_path,
            self.dataset_manifests_path,
            self.dataset_synthetic_errors_path,
            self.dataset_splits_path,
        ):
            path.mkdir(parents=True, exist_ok=True)

    @property
    def experiments_path(self) -> Path:
        return self.resolve_path(self.experiments_dir)

    @property
    def benchmarks_path(self) -> Path:
        return self.resolve_path(self.benchmarks_dir)

    @property
    def results_path(self) -> Path:
        return self.resolve_path(self.results_dir)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
