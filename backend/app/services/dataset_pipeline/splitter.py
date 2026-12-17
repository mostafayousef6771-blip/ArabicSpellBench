from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List

from backend.app.services.dataset_pipeline.ingestion import (
    IngestionValidationError,
    ParsedDatasetRecord,
)


@dataclass
class SplitOutput:
    train: List[ParsedDatasetRecord]
    validation: List[ParsedDatasetRecord]
    test: List[ParsedDatasetRecord]
    total_unique_records: int
    duplicate_leakage_verified_zero: bool


def split_dataset_reproducibly(
    records: List[ParsedDatasetRecord],
    train_ratio: float,
    validation_ratio: float,
    test_ratio: float,
    random_seed: int,
) -> SplitOutput:
    """
    Split unique corpus records into train / validation / test partitions using a fixed seed.
    Deduplicates by word before partitioning so zero duplicate leakage occurs between splits.
    """
    ratio_sum = train_ratio + validation_ratio + test_ratio
    if not math.isclose(ratio_sum, 1.0, rel_tol=1e-4, abs_tol=1e-4):
        raise IngestionValidationError(
            "INVALID_SPLIT_RATIOS",
            f"Split ratios must sum to 1.0 (got {ratio_sum:.4f}).",
            status_code=422,
        )

    # Deduplicate by word while preserving highest observed frequency and metadata
    unique_map: Dict[str, ParsedDatasetRecord] = {}
    for rec in records:
        existing = unique_map.get(rec.word)
        if existing is None:
            unique_map[rec.word] = ParsedDatasetRecord(
                word=rec.word,
                normalized_word=rec.normalized_word,
                frequency=rec.frequency,
                source=rec.source,
                metadata=dict(rec.metadata),
            )
        elif rec.frequency is not None:
            if existing.frequency is None or rec.frequency > existing.frequency:
                existing.frequency = rec.frequency

    ordered_unique = [unique_map[w] for w in sorted(unique_map.keys())]
    total = len(ordered_unique)

    if total < 3:
        raise IngestionValidationError(
            "INSUFFICIENT_UNIQUE_RECORDS_FOR_SPLIT",
            f"At least 3 unique words are required for splitting (found {total}).",
            status_code=422,
        )

    rng = random.Random(random_seed)
    rng.shuffle(ordered_unique)

    train_end = max(1, int(round(total * train_ratio)))
    val_end = train_end + int(round(total * validation_ratio))

    # Ensure test split always receives at least 1 record when test_ratio > 0
    if val_end >= total:
        val_end = total - 1
    if train_end > val_end:
        train_end = max(1, val_end)

    train_split = ordered_unique[:train_end]
    val_split = ordered_unique[train_end:val_end]
    test_split = ordered_unique[val_end:]

    train_words = {r.word for r in train_split}
    val_words = {r.word for r in val_split}
    test_words = {r.word for r in test_split}

    zero_leakage = (
        train_words.isdisjoint(val_words)
        and train_words.isdisjoint(test_words)
        and val_words.isdisjoint(test_words)
    )

    return SplitOutput(
        train=train_split,
        validation=val_split,
        test=test_split,
        total_unique_records=total,
        duplicate_leakage_verified_zero=zero_leakage,
    )
