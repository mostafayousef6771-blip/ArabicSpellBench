from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from backend.app.services.dataset_pipeline.ingestion import ParsedDatasetRecord
from backend.app.services.dataset_pipeline.normalizer import contains_arabic_letters


@dataclass(frozen=True)
class FrequencyWordCount:
    word: str
    frequency: int


@dataclass(frozen=True)
class FrequencySummaryData:
    records_with_frequency: int
    total_frequency_sum: int
    min_frequency: int
    max_frequency: int
    mean_frequency: float
    median_frequency: float


@dataclass(frozen=True)
class ComputedDatasetStatistics:
    dataset_id: str
    total_records: int
    unique_words: int
    duplicate_records: int
    arabic_word_count: int
    avg_word_length: float
    min_word_length: int
    max_word_length: int
    invalid_records: int
    has_frequency_data: bool
    frequency_summary: Optional[FrequencySummaryData] = None
    top_words_by_frequency: List[FrequencyWordCount] = field(default_factory=list)
    length_distribution: Dict[str, int] = field(default_factory=dict)


def compute_dataset_statistics(
    dataset_id: str,
    records: List[ParsedDatasetRecord],
    total_records: int,
    duplicate_records: int,
    invalid_records: int,
) -> ComputedDatasetStatistics:
    """
    Compute exact dataset statistics from actual ingested/processed records.
    Never invents frequencies or synthetic distributions when frequency is missing.
    """
    if not records:
        return ComputedDatasetStatistics(
            dataset_id=dataset_id,
            total_records=total_records,
            unique_words=0,
            duplicate_records=duplicate_records,
            arabic_word_count=0,
            avg_word_length=0.0,
            min_word_length=0,
            max_word_length=0,
            invalid_records=invalid_records,
            has_frequency_data=False,
            frequency_summary=None,
            top_words_by_frequency=[],
            length_distribution={},
        )

    words = [rec.word for rec in records]
    unique_words_count = len(set(words))
    arabic_word_count = sum(1 for w in words if contains_arabic_letters(w))
    lengths = [len(w) for w in words]

    length_counts = Counter(lengths)
    length_distribution: Dict[str, int] = {
        str(k): length_counts[k] for k in sorted(length_counts.keys())
    }

    freq_records = [rec for rec in records if rec.frequency is not None]
    has_frequency = len(freq_records) > 0

    freq_summary: Optional[FrequencySummaryData] = None
    top_words: List[FrequencyWordCount] = []

    if has_frequency:
        freqs = [int(rec.frequency) for rec in freq_records if rec.frequency is not None]
        freq_summary = FrequencySummaryData(
            records_with_frequency=len(freqs),
            total_frequency_sum=sum(freqs),
            min_frequency=min(freqs),
            max_frequency=max(freqs),
            mean_frequency=round(statistics.fmean(freqs), 3),
            median_frequency=round(float(statistics.median(freqs)), 3),
        )
        word_freq_acc: Dict[str, int] = {}
        for rec in freq_records:
            if rec.frequency is not None:
                word_freq_acc[rec.word] = max(
                    word_freq_acc.get(rec.word, 0), rec.frequency
                )
        sorted_top = sorted(
            word_freq_acc.items(), key=lambda pair: (-pair[1], pair[0])
        )[:15]
        top_words = [
            FrequencyWordCount(word=w, frequency=f) for w, f in sorted_top
        ]

    return ComputedDatasetStatistics(
        dataset_id=dataset_id,
        total_records=total_records,
        unique_words=unique_words_count,
        duplicate_records=duplicate_records,
        arabic_word_count=arabic_word_count,
        avg_word_length=round(statistics.fmean(lengths), 3),
        min_word_length=min(lengths),
        max_word_length=max(lengths),
        invalid_records=invalid_records,
        has_frequency_data=has_frequency,
        frequency_summary=freq_summary,
        top_words_by_frequency=top_words,
        length_distribution=length_distribution,
    )
