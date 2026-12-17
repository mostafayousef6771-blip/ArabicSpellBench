# Dataset Module

This directory manages authentic Arabic dictionaries, frequency corpora, manifests, derived evaluation errors, and reproducible train/validation/test splits.

## Storage Layout

- `raw/`: Immutable original uploaded files (`<dataset_id>__<safe_filename>`). Never mutated after ingestion.
- `processed/`: Cleaned UTF-8 JSONL datasets storing both `word` (original) and `normalized_word` alongside optional `frequency`, `source`, and `metadata`.
- `manifests/`: JSON provenance manifests (`<dataset_id>.json`) storing SHA-256 original file hashes, license/source metadata (only when explicitly supplied), processing reports, and operation histories.
- `synthetic_errors/`: Deterministically generated synthetic test perturbations (`<dataset_id>_errors.jsonl`), explicitly labeled `synthetic_evaluation_data` and strictly separated from the original corpus.
- `splits/`: Reproducible zero-leakage partitions (`<dataset_id>/{train,validation,test}.jsonl`).
- `schemas/`: Formal JSON Schema definitions (`corpus_schema.json`).

## Supported Formats

- `.txt`: One word per line or `word\tfrequency`
- `.csv` / `.tsv`: Header-aware (`word`, optional `frequency`, optional `source`, extra metadata columns)
- `.json` / `.jsonl`: Array or line-delimited records (`word` / `term`, optional `frequency`, `source`, `metadata`)

All ingested datasets must be valid UTF-8 (UTF-8 BOM is detected and stripped cleanly). No synthetic or fabricated datasets are bundled.
