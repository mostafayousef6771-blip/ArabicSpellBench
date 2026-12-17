# Arabic Orthography & Normalization Policy

Approximate string matching in Arabic requires **codepoint-level** (UTF-32) processing rather than raw UTF-8 byte operations, because Arabic letters occupy multi-byte UTF-8 sequences (`U+0600..U+06FF`).

## Configurable Normalization Rules

`backend/app/services/dataset_pipeline/normalizer.py` implements explicit, opt-in transformations via `ArabicNormalizationProfile` (`NormalizationOptions`):

1. **Unicode Normalization**: `NFC` (default), `NFKC`, `NFD`, `NFKD`, or disabled (`null`).
2. **Alef Variants (`normalize_alif`)**: Maps `أ` (`U+0623`), `إ` (`U+0625`), `آ` (`U+0622`), `ٱ` (`U+0671`) → bare Alif `ا` (`U+0627`). Default: `false` (explicitly configurable).
3. **Alif Maksura / Ya (`normalize_alif_maqsura`)**: Maps `ى` (`U+0649`) → `ي` (`U+064A`). Default: `false`.
4. **Ta Marbuta (`normalize_ta_marbuta`)**: Maps `ة` (`U+0629`) → `ه` (`U+0647`). Default: `false` (controlled experimental ablation variable).
5. **Diacritics Removal (`strip_diacritics`)**: Removes Tashkeel & Quranic marks (`U+0610..U+061A`, `U+064B..U+065F`, `U+0670`, `U+06D6..U+06ED`). Default: `false`.
6. **Tatweel Removal (`strip_tatweel`)**: Strips elongation character `ـ` (`U+0640`). Default: `true`.
7. **Whitespace Normalization (`normalize_whitespace`)**: Collapses repeated whitespace and trims edges. Default: `true`.

## Provenance Guarantee

- Original source files in `dataset/raw/` are never modified.
- Processed JSONL records preserve `word` (original) alongside `normalized_word` separately.
- Every normalization configuration is stored inside the dataset's manifest (`processing_config`) and appended to `processing_history` for exact experimental reproducibility.

## C++17 Core Parity (`cpp_engine/`)

`asb::TextNormalizer` (`cpp_engine/src/text_normalizer.cpp`) shares identical default toggles (`unicode_normalization=NFC`, `strip_tatweel=true`, `normalize_whitespace=true`, other orthographic flags `false`) and exact transformation ordering with `normalizer.py`. Canonical Arabic `NFC`/`NFD` composition and decomposition (`U+0622..U+0626`, tashkeel canonical ordering) match Python directly; non-Arabic `NFKC`/`NFKD` compatibility tables are intentionally excluded from the zero-dependency C++17 core.

