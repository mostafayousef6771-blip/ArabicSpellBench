from __future__ import annotations

import codecs
import csv
import hashlib
import io
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.app.services.dataset_pipeline.normalizer import (
    NormalizationOptions,
    contains_arabic_letters,
    normalize_arabic_text,
)

ALLOWED_EXTENSIONS = {".txt", ".csv", ".tsv", ".json", ".jsonl"}
DATASET_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}$")
SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


class IngestionValidationError(Exception):
    """Raised when uploaded file format, encoding, or structure fails validation."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass
class ParsedDatasetRecord:
    word: str
    normalized_word: str
    frequency: Optional[int]
    source: Optional[str]
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class InvalidRecordDetail:
    line_number: int
    raw_preview: str
    reason: str


@dataclass
class IngestionReport:
    total_records: int
    valid_records: int
    invalid_records: int
    duplicate_records: int
    empty_records: int
    non_arabic_records: int
    invalid_frequency_records: int
    bom_detected: bool
    integrity_passed: bool
    warnings: List[str]
    invalid_samples: List[InvalidRecordDetail]


@dataclass
class IngestionResult:
    records: List[ParsedDatasetRecord]
    unique_words: int
    original_file_hash: str
    original_size_bytes: int
    report: IngestionReport


def sanitize_filename(filename: str) -> str:
    """Strip directory segments and unsafe characters from uploaded filenames."""
    base = Path(filename.replace("\\", "/")).name.strip()
    if not base:
        raise IngestionValidationError(
            "INVALID_FILENAME",
            "Uploaded filename cannot be empty.",
            status_code=400,
        )
    cleaned = SAFE_FILENAME_RE.sub("_", base)
    if cleaned.startswith("."):
        cleaned = f"file{cleaned}"
    return cleaned


def validate_dataset_id(dataset_id: str) -> str:
    if not DATASET_ID_RE.match(dataset_id):
        raise IngestionValidationError(
            "INVALID_DATASET_ID",
            "Dataset ID must be 3-64 alphanumeric, underscore, or hyphen characters.",
            status_code=400,
        )
    return dataset_id


def confine_path(base_dir: Path, target_path: Path) -> Path:
    """Verify resolved target_path stays strictly inside base_dir."""
    resolved_base = base_dir.resolve()
    resolved_target = target_path.resolve()
    base_prefix = str(resolved_base) + os.sep
    if resolved_target != resolved_base and not str(resolved_target).startswith(
        base_prefix
    ):
        raise IngestionValidationError(
            "UNSAFE_FILE_PATH",
            "Resolved path escapes designated dataset directory.",
            status_code=400,
        )
    return resolved_target


def validate_file_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise IngestionValidationError(
            "UNSUPPORTED_FILE_FORMAT",
            f"Unsupported extension '{ext or '(none)'}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.",
            status_code=400,
        )
    return ext


def decode_utf8_bytes(raw_bytes: bytes) -> Tuple[str, bool]:
    """Decode strict UTF-8 bytes, detecting and stripping UTF-8 BOM if present."""
    if not raw_bytes:
        raise IngestionValidationError(
            "EMPTY_FILE", "Uploaded dataset file is empty.", status_code=422
        )
    if b"\x00" in raw_bytes:
        raise IngestionValidationError(
            "BINARY_FILE_REJECTED",
            "Uploaded file contains null bytes and is not a valid UTF-8 text dataset.",
            status_code=422,
        )

    bom_detected = raw_bytes.startswith(codecs.BOM_UTF8)
    try:
        decoded = raw_bytes.decode("utf-8-sig" if bom_detected else "utf-8")
    except UnicodeDecodeError as exc:
        raise IngestionValidationError(
            "INVALID_UTF8_ENCODING",
            f"File is not valid UTF-8 at byte offset {exc.start}: {exc.reason}.",
            status_code=422,
        ) from exc

    return decoded, bom_detected


def _parse_optional_frequency(raw_val: Any) -> Tuple[Optional[int], Optional[str]]:
    """Parse optional integer frequency; never invent frequency when absent."""
    if raw_val is None:
        return None, None
    if isinstance(raw_val, bool):
        return None, "Frequency cannot be boolean"
    if isinstance(raw_val, int):
        if raw_val < 0:
            return None, "Frequency must be non-negative"
        return raw_val, None
    if isinstance(raw_val, float):
        if raw_val.is_integer() and raw_val >= 0:
            return int(raw_val), None
        return None, "Frequency must be a non-negative integer"

    text = str(raw_val).strip()
    if text == "":
        return None, None
    try:
        parsed = int(text)
    except ValueError:
        return None, f"Invalid frequency value '{text}'"
    if parsed < 0:
        return None, f"Negative frequency '{parsed}' is not allowed"
    return parsed, None


def _extract_raw_rows(
    text: str, ext: str
) -> List[Tuple[int, str, Optional[str], Any, Optional[str], Dict[str, Any]]]:
    """
    Parse raw format rows into tuples:
    (line_number, raw_preview, word, raw_frequency, source, metadata).
    """
    rows: List[Tuple[int, str, Optional[str], Any, Optional[str], Dict[str, Any]]] = []

    if ext == ".txt":
        for idx, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                rows.append((idx, line[:120], "", None, None, {}))
                continue
            parts = stripped.split("\t")
            if len(parts) == 2 and parts[1].strip().lstrip("-").isdigit():
                rows.append((idx, line[:120], parts[0], parts[1], None, {}))
            else:
                rows.append((idx, line[:120], stripped, None, None, {}))
        return rows

    if ext in (".csv", ".tsv"):
        delimiter = "\t" if ext == ".tsv" else ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        all_rows = list(reader)
        if not all_rows:
            return rows

        header_candidates = [col.strip().lower() for col in all_rows[0]]
        word_aliases = {"word", "term", "token", "text", "arabic_word", "lemma"}
        freq_aliases = {"frequency", "freq", "count"}
        source_aliases = {"source", "origin"}

        has_header = any(col in word_aliases for col in header_candidates)
        if has_header:
            word_idx = next(
                (i for i, col in enumerate(header_candidates) if col in word_aliases),
                0,
            )
            freq_idx = next(
                (i for i, col in enumerate(header_candidates) if col in freq_aliases),
                None,
            )
            src_idx = next(
                (i for i, col in enumerate(header_candidates) if col in source_aliases),
                None,
            )
            start_line = 2
            data_rows = all_rows[1:]
        else:
            word_idx = 0
            freq_idx = 1 if len(all_rows[0]) > 1 else None
            src_idx = 2 if len(all_rows[0]) > 2 else None
            start_line = 1
            data_rows = all_rows

        for idx, row in enumerate(data_rows, start=start_line):
            raw_preview = delimiter.join(row)[:120]
            if not row or all(cell.strip() == "" for cell in row):
                rows.append((idx, raw_preview, "", None, None, {}))
                continue
            word_val = row[word_idx] if word_idx < len(row) else ""
            freq_val = (
                row[freq_idx]
                if freq_idx is not None and freq_idx < len(row)
                else None
            )
            src_val = (
                row[src_idx].strip() or None
                if src_idx is not None and src_idx < len(row)
                else None
            )
            extra_meta: Dict[str, Any] = {}
            if has_header:
                for col_i, col_name in enumerate(header_candidates):
                    if col_i not in {word_idx, freq_idx, src_idx} and col_i < len(row):
                        if row[col_i].strip() != "":
                            extra_meta[col_name] = row[col_i].strip()
            rows.append((idx, raw_preview, word_val, freq_val, src_val, extra_meta))
        return rows

    if ext == ".json":
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise IngestionValidationError(
                "MALFORMED_JSON",
                f"Malformed JSON document at line {exc.lineno}, column {exc.colno}: {exc.msg}.",
                status_code=422,
            ) from exc

        if isinstance(payload, dict) and "records" in payload:
            payload = payload["records"]
        if not isinstance(payload, list):
            raise IngestionValidationError(
                "INVALID_JSON_STRUCTURE",
                "JSON dataset must be an array of records/strings or an object containing a 'records' array.",
                status_code=422,
            )
        for idx, item in enumerate(payload, start=1):
            rows.append(_extract_mapping_or_string_row(idx, item))
        return rows

    # .jsonl
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            rows.append((idx, "", "", None, None, {}))
            continue
        try:
            item = json.loads(stripped)
        except json.JSONDecodeError as exc:
            rows.append(
                (
                    idx,
                    stripped[:120],
                    None,
                    None,
                    None,
                    {"__parse_error__": f"Malformed JSONL line: {exc.msg}"},
                )
            )
            continue
        rows.append(_extract_mapping_or_string_row(idx, item))
    return rows


def _extract_mapping_or_string_row(
    idx: int, item: Any
) -> Tuple[int, str, Optional[str], Any, Optional[str], Dict[str, Any]]:
    raw_preview = str(item)[:120]
    if isinstance(item, str):
        return (idx, raw_preview, item, None, None, {})
    if not isinstance(item, dict):
        return (
            idx,
            raw_preview,
            None,
            None,
            None,
            {"__parse_error__": f"Expected object or string, got {type(item).__name__}"},
        )
    word_val = (
        item.get("word")
        if "word" in item
        else item.get("term", item.get("token", ""))
    )
    if word_val is not None and not isinstance(word_val, str):
        return (
            idx,
            raw_preview,
            None,
            None,
            None,
            {"__parse_error__": "'word' field must be a string"},
        )
    freq_val = item.get("frequency", item.get("freq"))
    src_val = item.get("source")
    meta_val = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    return (
        idx,
        raw_preview,
        word_val or "",
        freq_val,
        str(src_val).strip() if src_val is not None and str(src_val).strip() else None,
        meta_val,
    )


def ingest_and_clean_dataset(
    raw_bytes: bytes,
    filename: str,
    normalization: NormalizationOptions,
    deduplicate_by_normalized: bool = False,
) -> IngestionResult:
    """
    Validate, parse, clean, and normalize raw dataset bytes without altering the original source.
    Never discards invalid records silently; records every validation issue in IngestionReport.
    """
    ext = validate_file_extension(filename)
    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    decoded_text, bom_detected = decode_utf8_bytes(raw_bytes)
    extracted = _extract_raw_rows(decoded_text, ext)

    if not extracted:
        raise IngestionValidationError(
            "NO_RECORDS_FOUND",
            "Uploaded dataset contains zero records.",
            status_code=422,
        )

    valid_records: List[ParsedDatasetRecord] = []
    invalid_samples: List[InvalidRecordDetail] = []
    seen_words: set[str] = set()
    seen_normalized: set[str] = set()

    empty_count = 0
    non_arabic_count = 0
    invalid_freq_count = 0
    duplicate_count = 0
    invalid_count = 0

    for line_no, raw_preview, word_opt, freq_raw, source_val, meta in extracted:
        if "__parse_error__" in meta:
            invalid_count += 1
            if len(invalid_samples) < 50:
                invalid_samples.append(
                    InvalidRecordDetail(
                        line_number=line_no,
                        raw_preview=raw_preview,
                        reason=str(meta["__parse_error__"]),
                    )
                )
            continue

        cleaned_original = (word_opt or "").strip()
        if normalization.normalize_whitespace:
            cleaned_original = re.sub(r"\s+", " ", cleaned_original).strip()

        if not cleaned_original:
            empty_count += 1
            invalid_count += 1
            if len(invalid_samples) < 50:
                invalid_samples.append(
                    InvalidRecordDetail(
                        line_number=line_no,
                        raw_preview=raw_preview,
                        reason="Empty word record",
                    )
                )
            continue

        if not contains_arabic_letters(cleaned_original):
            non_arabic_count += 1
            invalid_count += 1
            if len(invalid_samples) < 50:
                invalid_samples.append(
                    InvalidRecordDetail(
                        line_number=line_no,
                        raw_preview=raw_preview,
                        reason="Contains no valid Arabic letter codepoints",
                    )
                )
            continue

        freq_val, freq_err = _parse_optional_frequency(freq_raw)
        if freq_err is not None:
            invalid_freq_count += 1
            invalid_count += 1
            if len(invalid_samples) < 50:
                invalid_samples.append(
                    InvalidRecordDetail(
                        line_number=line_no,
                        raw_preview=raw_preview,
                        reason=freq_err,
                    )
                )
            continue

        normalized_word = normalize_arabic_text(cleaned_original, normalization)
        if not normalized_word:
            invalid_count += 1
            if len(invalid_samples) < 50:
                invalid_samples.append(
                    InvalidRecordDetail(
                        line_number=line_no,
                        raw_preview=raw_preview,
                        reason="Word became empty after applying normalization rules",
                    )
                )
            continue

        is_dup = (
            normalized_word in seen_normalized
            if deduplicate_by_normalized
            else cleaned_original in seen_words
        )
        if is_dup:
            duplicate_count += 1
        seen_words.add(cleaned_original)
        seen_normalized.add(normalized_word)

        if deduplicate_by_normalized and is_dup:
            continue

        valid_records.append(
            ParsedDatasetRecord(
                word=cleaned_original,
                normalized_word=normalized_word,
                frequency=freq_val,
                source=source_val,
                metadata=meta,
            )
        )

    if not valid_records:
        raise IngestionValidationError(
            "NO_VALID_ARABIC_RECORDS",
            f"No valid Arabic word records found across {len(extracted)} rows (invalid: {invalid_count}).",
            status_code=422,
        )

    warnings: List[str] = []
    if bom_detected:
        warnings.append("UTF-8 BOM detected and stripped cleanly during ingestion.")
    if duplicate_count > 0:
        warnings.append(
            f"Detected {duplicate_count} duplicate word entries."
        )
    if invalid_count > 0:
        warnings.append(
            f"Flagged {invalid_count} invalid records (never silently discarded; see invalid_samples)."
        )

    report = IngestionReport(
        total_records=len(extracted),
        valid_records=len(valid_records),
        invalid_records=invalid_count,
        duplicate_records=duplicate_count,
        empty_records=empty_count,
        non_arabic_records=non_arabic_count,
        invalid_frequency_records=invalid_freq_count,
        bom_detected=bom_detected,
        integrity_passed=len(valid_records) > 0,
        warnings=warnings,
        invalid_samples=invalid_samples,
    )

    return IngestionResult(
        records=valid_records,
        unique_words=len({rec.word for rec in valid_records}),
        original_file_hash=file_hash,
        original_size_bytes=len(raw_bytes),
        report=report,
    )
