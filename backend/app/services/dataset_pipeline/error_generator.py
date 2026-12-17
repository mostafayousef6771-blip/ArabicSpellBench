from __future__ import annotations

import random
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from backend.app.services.dataset_pipeline.ingestion import ParsedDatasetRecord

# Standard Arabic alphabet characters used for deterministic synthetic perturbations
ARABIC_ALPHABET = list("ابتثجحخدذرزسشصضطظعغفقكلمنهويءأإآىة")
VALID_ERROR_OPERATIONS = ("insertion", "deletion", "substitution", "transposition")


@dataclass(frozen=True)
class GeneratedSyntheticError:
    data_category: str
    correct_word: str
    incorrect_word: str
    operations_applied: List[str]
    edit_count: int
    random_seed: int


def _apply_single_operation(
    chars: List[str],
    op: str,
    rng: random.Random,
) -> Tuple[List[str], Optional[str]]:
    """Apply one edit operation to a character list using deterministic RNG."""
    if not chars:
        return chars, None

    if op == "insertion":
        pos = rng.randint(0, len(chars))
        ins_char = rng.choice(ARABIC_ALPHABET)
        mutated = chars[:pos] + [ins_char] + chars[pos:]
        return mutated, "insertion"

    if op == "deletion":
        if len(chars) <= 2:
            return _apply_single_operation(chars, "substitution", rng)
        pos = rng.randrange(len(chars))
        mutated = chars[:pos] + chars[pos + 1 :]
        return mutated, "deletion"

    if op == "substitution":
        pos = rng.randrange(len(chars))
        current = chars[pos]
        alternatives = [c for c in ARABIC_ALPHABET if c != current]
        replacement = rng.choice(alternatives)
        mutated = list(chars)
        mutated[pos] = replacement
        return mutated, "substitution"

    if op == "transposition":
        if len(chars) < 2:
            return _apply_single_operation(chars, "substitution", rng)
        distinct_positions = [
            i for i in range(len(chars) - 1) if chars[i] != chars[i + 1]
        ]
        if not distinct_positions:
            return _apply_single_operation(chars, "substitution", rng)
        pos = rng.choice(distinct_positions)
        mutated = list(chars)
        mutated[pos], mutated[pos + 1] = mutated[pos + 1], mutated[pos]
        return mutated, "transposition"

    return chars, None


def generate_synthetic_errors(
    records: List[ParsedDatasetRecord],
    error_rate: float,
    max_errors_per_word: int,
    operations: Sequence[str],
    random_seed: int,
    sample_limit: Optional[int] = None,
) -> Tuple[int, List[GeneratedSyntheticError]]:
    """
    Deterministically generate synthetic evaluation spelling errors from unique corpus words.
    Never modifies the original corpus records; labels every record as synthetic_evaluation_data.
    """
    rng = random.Random(random_seed)
    normalized_ops = [
        op.value if hasattr(op, "value") else str(op) for op in operations
    ]

    unique_words = sorted({rec.word for rec in records if len(rec.word) >= 2})
    if sample_limit is not None and sample_limit < len(unique_words):
        candidates = rng.sample(unique_words, sample_limit)
    else:
        candidates = unique_words

    generated: List[GeneratedSyntheticError] = []

    for word in candidates:
        if rng.random() > error_rate:
            continue

        num_edits = rng.randint(1, max_errors_per_word)
        chars = list(word)
        applied_ops: List[str] = []

        for _ in range(num_edits):
            chosen_op = rng.choice(normalized_ops)
            chars, actual_op = _apply_single_operation(chars, chosen_op, rng)
            if actual_op is not None:
                applied_ops.append(actual_op)

        incorrect_word = "".join(chars)
        if incorrect_word == word or not incorrect_word:
            chars, actual_op = _apply_single_operation(
                list(word), "substitution", rng
            )
            incorrect_word = "".join(chars)
            if actual_op is not None:
                applied_ops = [actual_op]

        if incorrect_word and incorrect_word != word:
            generated.append(
                GeneratedSyntheticError(
                    data_category="synthetic_evaluation_data",
                    correct_word=word,
                    incorrect_word=incorrect_word,
                    operations_applied=applied_ops,
                    edit_count=len(applied_ops),
                    random_seed=random_seed,
                )
            )

    return len(candidates), generated
